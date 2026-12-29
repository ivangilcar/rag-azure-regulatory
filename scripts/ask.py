"""Ask the FINMA RAG assistant: retrieve -> build prompt -> generate -> check citations.

Usage:
  python scripts/ask.py "What must a bank do before outsourcing a significant function?"
  python scripts/ask.py "..." --mode vector --top 8
"""
import argparse
import os
import re
import time

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()

# Approximate prices in USD per 1M tokens (gpt-4.1-mini / text-embedding-3-small).
# Check the Azure pricing page for your region and deployment type.
PRICE_IN, PRICE_OUT, PRICE_EMBED = 0.40, 1.60, 0.02

credential = DefaultAzureCredential()
openai_client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    azure_ad_token_provider=get_bearer_token_provider(
        credential, "https://cognitiveservices.azure.com/.default"
    ),
    api_version="2024-10-21",
)
search_client = SearchClient(
    os.environ["AZURE_SEARCH_ENDPOINT"], os.environ["AZURE_SEARCH_INDEX"], credential
)

SYSTEM_PROMPT = """You are an assistant that answers questions about FINMA circulars \
(Swiss Financial Market Supervisory Authority).

Rules:
- Answer ONLY with information from the sources provided. Never use prior knowledge.
- After EVERY statement, add its citation by copying the "Cite as" tag of the source used,
  for example [2018/3, p. 5].
- Citation format is strict: one source per bracket, one page per bracket.
  Never write "Source 1", never use page ranges, never write "pp.".
  If a statement uses two sources, write two brackets: [2018/3, p. 5] [2018/3, p. 6].
- If the sources do not contain the answer, say that you could not find it in the indexed
  FINMA circulars. Do not guess.
- Some sources are in German. Translate their content faithfully; never invent requirements.
- Answer in the language of the question. Be concise and precise. Prefer short numbered points. Do not add a closing summary sentence.
- This is not legal advice."""

CITATION = re.compile(r"\[(\d{4}/\d+),\s*p\.\s*(\d+)\]")
BAD_CITATION = re.compile(r"\[\s*Sources?\s*\d|pp\.|\[\d{4}/\d+,\s*p\.\s*\d+\s*[-–,]\s*\d", re.I)


def retrieve(question: str, mode: str, top: int):
    """Retrieve the top chunks with keyword (BM25), vector or hybrid search."""
    t0 = time.time()
    vector_queries, embed_tokens = None, 0
    if mode in ("hybrid", "vector"):
        resp = openai_client.embeddings.create(
            model=os.environ["EMBEDDING_DEPLOYMENT"], input=question
        )
        embed_tokens = resp.usage.total_tokens
        vector_queries = [VectorizedQuery(
            vector=resp.data[0].embedding, k_nearest_neighbors=top, fields="content_vector"
        )]
    results = search_client.search(
        search_text=None if mode == "vector" else question,
        vector_queries=vector_queries,
        top=top,
        select=["circular", "title", "page", "language", "content"],
    )
    return list(results), embed_tokens, time.time() - t0


def build_context(chunks: list) -> str:
    """Give every chunk a ready-to-copy citation tag plus its metadata."""
    return "\n\n".join(
        f"--- Cite as: [{c['circular']}, p. {c['page']}]\n"
        f"Circular {c['circular']} – {c['title']} | page {c['page']} | language: {c['language']}\n"
        f"{c['content']}"
        for c in chunks
    )


def generate(question: str, context: str):
    """Ask the chat model to answer only from the context, with citations."""
    t0 = time.time()
    resp = openai_client.chat.completions.create(
        model=os.environ["CHAT_DEPLOYMENT"],
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Sources:\n\n{context}\n\nQuestion: {question}"},
        ],
    )
    return resp.choices[0].message.content, resp.usage, time.time() - t0


def check_citations(answer: str, chunks: list):
    """Valid citations must point to retrieved chunks; flag wrong citation formats."""
    retrieved = {(c["circular"], int(c["page"])) for c in chunks}
    cited = {(circ, int(page)) for circ, page in CITATION.findall(answer)}
    return cited, cited - retrieved, bool(BAD_CITATION.search(answer))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask the FINMA RAG assistant")
    parser.add_argument("question")
    parser.add_argument("--mode", choices=["hybrid", "vector", "keyword"], default="hybrid")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args()

    chunks, embed_tokens, t_ret = retrieve(args.question, args.mode, args.top)
    answer, usage, t_gen = generate(args.question, build_context(chunks))
    cited, invalid, bad_format = check_citations(answer, chunks)

    print(f"\nQuestion: {args.question}\n")
    print(answer)

    print("\nRetrieved sources:")
    for i, c in enumerate(chunks, start=1):
        mark = "  <- cited" if (c["circular"], int(c["page"])) in cited else ""
        print(f"  [{i}] {c['circular']:8} p.{c['page']:<3} {c['language']}  {(c['title'] or '')[:55]}{mark}")

    print()
    if invalid:
        print(f"WARNING: citations not in the retrieved sources: {sorted(invalid)}")
    if bad_format:
        print("WARNING: wrong citation format (Source N, page ranges or 'pp.')")
    if not cited:
        print("No valid citations: either nothing was found, or the citation format was not followed.")
    elif not invalid and not bad_format:
        print(f"Citation check: OK ({len(cited)} citations, all from retrieved sources)")

    cost = (usage.prompt_tokens * PRICE_IN + usage.completion_tokens * PRICE_OUT
            + embed_tokens * PRICE_EMBED) / 1e6
    print(f"Mode: {args.mode} | top {args.top} | retrieval {t_ret:.2f}s | generation {t_gen:.2f}s")
    print(f"Tokens: {usage.prompt_tokens} in / {usage.completion_tokens} out | est. cost ${cost:.5f}")

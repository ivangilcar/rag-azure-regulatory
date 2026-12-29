"""Build the Azure AI Search index from FINMA circulars (push-based indexing).

Pipeline: create index -> read PDFs page by page -> chunk -> embed -> upload -> test queries.
Run:  python scripts/build_index.py          (batch 1)
      INDEX_BATCH=2 python scripts/build_index.py   (adds batch 2 to the same index)
"""
import csv
import os
import re
import time
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery
from dotenv import load_dotenv
from openai import AzureOpenAI
from pypdf import PdfReader

load_dotenv()

# ---------- Configuration ----------
RAW_DIR = Path("data/raw")
SOURCES = Path("data/sources.csv")
BATCH = os.getenv("INDEX_BATCH", "1")   # corpus batch to index
CHUNK_SIZE = 1500                        # characters per chunk (~350 tokens)
CHUNK_OVERLAP = 200                      # characters shared between consecutive chunks
EMBED_DIMS = 1536                        # text-embedding-3-small
EMBED_BATCH = 16                         # chunks per embeddings call
UPLOAD_BATCH = 100                       # documents per upload call

INDEX_NAME = os.environ["AZURE_SEARCH_INDEX"]
SEARCH_ENDPOINT = os.environ["AZURE_SEARCH_ENDPOINT"]
EMBEDDING_DEPLOYMENT = os.environ["EMBEDDING_DEPLOYMENT"]

credential = DefaultAzureCredential()
openai_client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    azure_ad_token_provider=get_bearer_token_provider(
        credential, "https://cognitiveservices.azure.com/.default"
    ),
    api_version="2024-10-21",
    max_retries=8,  # back off automatically on rate limits (429)
)
index_client = SearchIndexClient(SEARCH_ENDPOINT, credential)
search_client = SearchClient(SEARCH_ENDPOINT, INDEX_NAME, credential)

# Header/footer lines repeated on every FINMA page: noise for retrieval
NOISE = re.compile(r"Laupenstrasse|Tel\.|Phone|Fax|www\.finma\.ch", re.I)


def create_index() -> None:
    """Create (or update) the index schema: text + vector + metadata for citations and filters."""
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="content", type=SearchFieldDataType.String),
        SearchField(
            name="content_vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=EMBED_DIMS,
            vector_search_profile_name="hnsw-profile",
        ),
        SimpleField(name="circular", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SimpleField(name="file", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="page", type=SearchFieldDataType.Int32, filterable=True, sortable=True),
        SimpleField(name="language", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="sector", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="url", type=SearchFieldDataType.String),
    ]
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name="hnsw-profile", algorithm_configuration_name="hnsw")],
    )
    index = SearchIndex(name=INDEX_NAME, fields=fields, vector_search=vector_search)
    index_client.create_or_update_index(index)
    print(f"Index '{INDEX_NAME}' ready")


def chunk_text(text: str) -> list[str]:
    """Fixed-size chunks with overlap, cutting at a sentence or line break when possible."""
    chunks, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            cut = max(text.rfind(". ", start, end), text.rfind("\n", start, end))
            if cut > start + CHUNK_SIZE // 2:
                end = cut + 1
        chunks.append(text[start:end].strip())
        if end == len(text):
            break
        start = end - CHUNK_OVERLAP
    return [c for c in chunks if len(c) > 50]


def load_documents() -> list[dict]:
    """Read each PDF page by page so every chunk keeps its page number for citations."""
    with SOURCES.open(newline="", encoding="utf-8") as f:
        sources = [row for row in csv.DictReader(f) if row["batch"] == BATCH]
    print(f"Batch {BATCH}: {len(sources)} documents")

    docs = []
    for src in sources:
        reader = PdfReader(RAW_DIR / src["file"])
        stem = Path(src["file"]).stem
        n_chunks = 0
        for page_no, page in enumerate(reader.pages, start=1):
            raw = page.extract_text() or ""
            lines = [l for l in raw.splitlines() if l.strip() and not NOISE.search(l)]
            text = re.sub(r"[ \t]+", " ", "\n".join(lines))
            for i, chunk in enumerate(chunk_text(text)):
                docs.append({
                    "id": f"{stem}-p{page_no}-c{i}",
                    "content": chunk,
                    "circular": src["circular"],
                    "title": src["title"],
                    "file": src["file"],
                    "page": page_no,
                    "language": src["language"],
                    "sector": src["sector"],
                    "url": src["url"],
                })
                n_chunks += 1
        print(f"  {src['circular']:8} {src['language']}  {len(reader.pages):>3} pages -> {n_chunks:>3} chunks")
    print(f"Total chunks: {len(docs)}")
    return docs


def embed(docs: list[dict]) -> None:
    """Add a content_vector to every chunk, sending several chunks per API call."""
    for i in range(0, len(docs), EMBED_BATCH):
        batch = docs[i:i + EMBED_BATCH]
        resp = openai_client.embeddings.create(
            model=EMBEDDING_DEPLOYMENT, input=[d["content"] for d in batch]
        )
        for d, e in zip(batch, resp.data):
            d["content_vector"] = e.embedding
        print(f"\r  Embedded {min(i + EMBED_BATCH, len(docs))}/{len(docs)}", end="", flush=True)
    print()


def upload(docs: list[dict]) -> None:
    """Upload in batches. Same id = overwrite, so re-running the script is safe."""
    failed = []
    for i in range(0, len(docs), UPLOAD_BATCH):
        results = search_client.upload_documents(documents=docs[i:i + UPLOAD_BATCH])
        failed += [r.key for r in results if not r.succeeded]
    print(f"  Uploaded {len(docs) - len(failed)} documents, failed: {len(failed)}")


def show_stats() -> None:
    """Show index size and service quotas, to know whether batch 2 still fits in the Free tier."""
    stats = index_client.get_index_statistics(INDEX_NAME)
    print(f"\nIndex statistics: {stats}")
    counters = index_client.get_service_statistics().get("counters", {})
    for name, value in counters.items():
        if "size" in name:
            print(f"  {name}: {value}")


def test_query(question: str) -> None:
    """Hybrid search: keyword (BM25) + vector, merged by Azure AI Search."""
    vector = openai_client.embeddings.create(model=EMBEDDING_DEPLOYMENT, input=question).data[0].embedding
    results = search_client.search(
        search_text=question,
        vector_queries=[VectorizedQuery(vector=vector, k_nearest_neighbors=5, fields="content_vector")],
        top=5,
        select=["circular", "page", "language", "content"],
    )
    print(f"\nQuery: {question}")
    for r in results:
        snippet = r["content"][:80].replace("\n", " ")
        print(f"  {r['@search.score']:.4f}  {r['circular']:8} p.{r['page']:<3} {r['language']}  {snippet}")


if __name__ == "__main__":
    t0 = time.time()
    create_index()
    docs = load_documents()
    embed(docs)
    upload(docs)
    time.sleep(5)  # give the index a moment before querying
    test_query("What are the requirements for outsourcing critical functions?")
    test_query("How should banks manage their liquidity risk?")  # cross-lingual: answer is in a German circular
    show_stats()
    print(f"\nDone in {time.time() - t0:.0f}s")

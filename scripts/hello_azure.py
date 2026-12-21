"""Day 1 smoke test: call the chat and embedding deployments with keyless auth."""
import os

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()

token_provider = get_bearer_token_provider(
    DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
)

client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    azure_ad_token_provider=token_provider,
    api_version="2024-10-21",
)

# 1) Chat model
resp = client.chat.completions.create(
    model=os.environ["CHAT_DEPLOYMENT"],
    messages=[{"role": "user", "content": "Explain RAG in one sentence."}],
)
print("Chat:", resp.choices[0].message.content)
print("Tokens used:", resp.usage.total_tokens)

# 2) Embedding model
emb = client.embeddings.create(
    model=os.environ["EMBEDDING_DEPLOYMENT"],
    input="FINMA circular on operational risks",
)
print("Embedding dimensions:", len(emb.data[0].embedding))

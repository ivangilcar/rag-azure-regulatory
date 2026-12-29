"""Show index size and Free-tier usage."""
import os

from azure.identity import DefaultAzureCredential
from azure.search.documents.indexes import SearchIndexClient
from dotenv import load_dotenv

load_dotenv()
client = SearchIndexClient(os.environ["AZURE_SEARCH_ENDPOINT"], DefaultAzureCredential())
stats = client.get_index_statistics(os.environ["AZURE_SEARCH_INDEX"])

print(f"Documents (chunks): {stats['document_count']}")
print(f"Storage used:       {stats['storage_size'] / 1024 / 1024:.1f} MB of 50 MB")
print(f"Vector index size:  {stats['vector_index_size'] / 1024 / 1024:.1f} MB")

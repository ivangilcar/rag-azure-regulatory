# Project notes

## Azure setup
- Subscription: Azure subscription 1 (Pay-As-You-Go)
- Region: Sweden Central (Switzerland North has no GPT models with Standard deployment)
- Resource group: rg-rag-dev
- Foundry resource: foundry-rag-ivan (kind: AIServices, SKU: S0)
- Foundry project: rag-project
- Resource endpoint: https://foundry-rag-ivan.cognitiveservices.azure.com/
- Project endpoint: https://foundry-rag-ivan.services.ai.azure.com/api/projects/rag-project

## Model deployments
- Chat: gpt-4.1-mini (deployment name: chat) (Global Standard, pay per token)
- Embeddings: text-embedding-3-small (deployment name: embedding)

## Access control (scope: foundry-rag-ivan)
- Foundry User → Playground and agents in the Foundry portal
- Cognitive Services OpenAI User → keyless model calls from code (Entra ID)
- No API keys used: authentication via DefaultAzureCredential

## Cost control
- Monthly budget: 20 CHF with alerts at 25%, 50%, 80% and 100%
- Azure AI Search on the Free tier only (no Basic or higher)
- All resources in one resource group so they can be deleted at once

## Day 2 – Search, storage and corpus
- Azure AI Search: search-rag-ivan (Free tier, Sweden Central), keyless auth enabled (aadOrApiKey)
- Storage account: stragivan16 (Standard_LRS, public blob access disabled), container: documents
- Roles: Search Service Contributor, Search Index Data Contributor, Storage Blob Data Contributor
- Corpus: 37 public FINMA circulars uploaded to Blob Storage, tracked in data/sources.csv
  - Batch 1 (15 docs, ~235 pages): banking + AML/conduct, 9 English / 6 German
  - Batch 2 (9 docs): remaining banking + conduct circulars
  - Excluded (13 docs): insurance and pension circulars
- PDFs are not committed to Git (data/raw/ is ignored)

## Architecture decision: push-based indexing
- Chunking and embeddings are done in Python and pushed to the index,
  instead of an AI Search indexer with integrated vectorization.
- Why: full control over chunking and metadata (circular, page, language),
  easy to experiment and evaluate, no dependency on features limited in the Free tier.
- Multilingual corpus (EN + DE): evaluate cross-lingual retrieval
  (English question -> German source).
- Table-heavy circulars (2020/1 accounting, 2008/14 reporting) left out of batch 1.
- Index size (batch 1): 514 chunks, 10.3 MB of 50 MB Free-tier storage (21%), vector index 9.1 MB
  -> ~20 KB per chunk, ~90% of it is the 1536-dim vector
  -> Batch 2 (~145 pages, ~320 chunks) fits: estimated total ~17 MB
- scripts/index_stats.py: quick check of index size and Free-tier usage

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

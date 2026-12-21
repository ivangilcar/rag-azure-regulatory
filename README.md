# RAG Assistant on Azure – Regulatory Documents

> 🚧 **Work in progress** – built in public, December 2026 – January 2027.

A production-grade Retrieval-Augmented Generation (RAG) assistant that answers questions
about public regulatory documents (e.g. FINMA circulars) with **source citations**,
**measurable quality** and **automated deployment** on Microsoft Azure.

## Goals

- Grounded answers with citations to document and page
- Hybrid (vector + keyword) retrieval with Azure AI Search
- Tracing, datasets and evaluations with LangFuse
- Evaluation as a quality gate in CI/CD before every release
- Keyless authentication (Entra ID / Managed Identity), Infrastructure as Code

## Architecture (planned)

| Component | Service |
|---|---|
| Models (chat + embeddings) | Azure OpenAI in Microsoft Foundry |
| Search index | Azure AI Search |
| Document storage | Azure Blob Storage |
| Orchestration | LangChain |
| API | FastAPI on Azure Container Apps |
| Observability & evaluation | LangFuse |
| CI/CD & IaC | GitHub Actions + Terraform |
| Secrets | Azure Key Vault + Managed Identity |

## Roadmap

- [ ] **Week 1 – Basic RAG:** Azure setup, model deployments, document indexing, first Q&A with citations
- [ ] **Week 2 – Measurable quality:** LangFuse tracing, evaluation dataset, chunking / retrieval experiments
- [ ] **Week 3 – Production & LLMOps:** FastAPI service, Container Apps deployment, Terraform, CI/CD with evaluation gate

## Data

Only publicly available documents are used. No private or company data.

## License

MIT
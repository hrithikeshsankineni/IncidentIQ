# IncidentIQ

Production-grade AI incident investigation agent.

## Stack
Python 3.11 · FastAPI · PostgreSQL + pgvector · Redis · Celery · LangGraph · OpenAI · Streamlit

## Quickstart
```bash
cp .env.example .env      # fill in OPENAI_API_KEY + SECRET_KEY
make install              # deps + pre-commit hooks
make dev                  # start infra + API with hot reload
make test                 # run test suite
make eval                 # run agent evaluation pipeline
```

## Architecture
See [docs/architecture.md](docs/architecture.md) *(coming soon)*.

# AlquimIA

Agente pessoal de produtividade: chat web instalável (PWA) em português, com agente LangGraph (Gemini + busca Tavily), histórico persistido em Supabase Postgres e streaming SSE.

## Estrutura

```
.
├── backend/    # FastAPI (Python) para Vercel
├── frontend/   # Vite + React (PWA) para Vercel
└── docs/       # Documentação e medições
```

## Backend

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Frontend

```bash
cd frontend
npm install
npm run build
```

## Configuração

Copie os arquivos `.env.example` de `backend/` e `frontend/` para `.env` e preencha os valores.
Nunca comite segredos no repositório.

# AutoLegacy — Demo RAG

A basic local RAG pipeline for synthetic automotive knowledge:

**JSON records → Ollama embeddings → cosine similarity retrieval → Ollama answer with sources**

The backend uses `qwen3.5:9b` for answers and `bge-m3:latest` for embeddings. New interviews enter a local review queue before search uses them. The bundled records are synthetic demonstration examples.

## Run the complete app on macOS

Install Python 3, Node.js/npm, and Ollama, then run one command from this repository:

```sh
bash run-app.sh
```

The launcher creates the backend environment, installs missing dependencies, downloads missing configured Ollama models, and starts Ollama (if needed), FastAPI, and Vite. Open <http://127.0.0.1:5173>. Keep the terminal open; press Ctrl+C to stop the processes started by the launcher. First-time setup may take several minutes.

The commands below are available if you prefer running the services separately.

In an activated Python environment:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m app.cli
```

Type questions in the terminal; type `exit` to stop. Ollama must be running with both configured models installed.

The integrated React frontend lives in `frontend/`. Run the backend HTTP server in one terminal and Vite in another:

```sh
# Terminal 1, from the repository root
cd backend
source .venv/bin/activate
python -m uvicorn app.main:app --reload --port 8000
```

```sh
# Terminal 2, from the repository root
cd frontend
npm ci
npm run dev
```

Open the Vite URL (normally http://localhost:5173). Search uses approved JSON knowledge; missing information opens a gap report. The Expert Interview page accepts text or audio, extracts a draft, and submits it for local review. Knowledge Gaps shows expert clarification questions and reporter replies. Install the backend requirements for local Whisper audio support.

See [backend instructions](backend/README.md), [frontend instructions](frontend/README.md), and [the shared HTTP API contract](API_CONTRACT.md).
# Temporary query history

Search requests through the app are appended locally to `backend/data/query_history.jsonl` after the backend processes them. Each line records the question, optional clarification reply, answer, cited source IDs, and any error type. The file is ignored by Git and can be removed when no longer needed. Restart the backend after changing this logging code.


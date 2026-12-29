# Basic demo RAG

This project answers questions from a prepared, extracted JSON knowledge base. All bundled knowledge is synthetic demonstration data.

## Run in the terminal

From your current activated virtual environment:

```powershell
cd C:\Users\suhai\Desktop\AutoLegacy\backend
python -m app.cli
```

Enter a question such as `Why might an engine overheat?`. Type `exit` to quit. The CLI directly runs the RAG pipeline; no browser or HTTP server is required. The first question builds the embedding cache automatically. If an HTTP server is already running, you can stop it with Ctrl+C before using the CLI.

One question at a time:

```powershell
python -m app.cli ask "Why might an engine overheat?"
```

To explicitly rebuild embeddings:

```powershell
python -m app.cli index
```

## First-time setup on another machine

Install Python 3.10+ and Ollama, then:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
ollama pull qwen3.5:9b
ollama pull bge-m3:latest
.\.venv\Scripts\python.exe -m app.cli
```

Ollama and both models are already installed on this workstation. No OpenAI key is used.

## Structure

```text
backend/
  app/
    config.py       # Paths and Ollama model names
    schemas.py      # Knowledge, question and answer shapes
    ollama.py       # Local embeddings and generation
    rag.py          # JSON loading, embedding cache and cosine retrieval
    cli.py          # Interactive terminal chat
    main.py         # Optional FastAPI wrapper
  data/
    knowledge_base.json  # The only knowledge source; edit this file
    embeddings.json      # Generated cache, ignored by Git
  tests/test_rag.py
  .env.example
  requirements.txt
```

## How it works

1. Read `data/knowledge_base.json` and validate records and unique IDs.
2. Embed each structured JSON record with local `bge-m3` and cache vectors in `data/embeddings.json`.
3. Embed the question and calculate cosine distances against the cached vectors.
4. Retrieve up to three relevant JSON records (maximum distance 0.65 by default).
5. Give only those records to `qwen3.5:9b`; return an answer and source records.

The JSON file is authoritative. Changing approved records or the embedding model automatically rebuilds the cache on the next question. A corrupt cache is also rebuilt. No Chroma or database service is needed for this small dataset. Pending and rejected records do not enter search. An unrelated question returns an insufficient-information response when no records meet the threshold. Citation IDs are checked against retrieved records.

Edit the JSON directly to replace or add examples. Each record needs unique `id` and nonempty `problem`; the other supported fields are shown in the bundled file. Keep records and retrieved context concise for the local model's 8192-token context window. Small models may produce imperfect summaries; this is a demonstration, not vehicle repair guidance.

`data/knowledge_base.json` is the only RAG knowledge source for both website and terminal queries, and interview capture saves into that same file. The older `demo_knowledge.json` is retained as a historical import file and is not used for retrieval, indexing, or test expectations. The embedding cache rebuilds automatically when the active knowledge file changes.

`.env` controls paths, models, and the distance threshold. Paths are relative to `backend/`. Old `chroma_db/` and `data/knowledge.json` files, if present, are no longer used and have been left intact.

## Optional HTTP server

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```powershell
$result = Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType 'application/json' `
  -Body '{"question":"Why might an engine overheat?"}'
$result.answer
```

See [API_CONTRACT.md](../API_CONTRACT.md). Chat, synthetic expert profiles, persistent gap reports, text/audio extraction, and local knowledge approval are available.

## Capture and audio setup

Run `python -m pip install -r requirements.txt` after updating, then restart the backend. The requirements pin PyAV below version 19 because version 19 breaks the decoder used by the installed faster-whisper release. Audio uses local faster-whisper, CPU int8, and the `tiny` model by default; first use downloads model files into ignored `.models/`. `WHISPER_MODEL` and `WHISPER_CACHE_PATH` are configurable. Record/upload up to five minutes or 25 MB. Temporary audio is deleted after processing; original text/transcriptions are preserved inside the saved knowledge record. See [AUDIO_PIPELINE.md](../AUDIO_PIPELINE.md) for the processing steps and chunking decisions.

The interview page extracts a draft without writing it, allows editing, then saves it with `review_status: pending`. A local reviewer can inspect the transcript and approve or reject it; only approved records are indexed. Gap reports in ignored `feedback.json` support expert clarification questions, reporter replies, notes, and resolution linked to approved knowledge. This local demo has no accounts or notifications. Use one backend process per data directory.

## Retrieval evaluation

From `backend/` with the Python environment activated and Ollama running:

```sh
python -m evaluate
```

The 50 labelled questions are in `evaluation/cases.json`. An `expected_source_ids` list names records that should be retrieved; an empty list means the system should return no source. The command reports known-case recall@3, correct abstentions, and exact source-set matches. It calls BGE-M3 for embeddings and uses the same retrieval path as `/api/chat`, but does not call the chat model or judge answer wording. The questions are based on synthetic demo records; independently review more varied cases before claiming general automotive accuracy.

Compare `python -m evaluate --method dense` with `python -m evaluate --method hybrid`. Hybrid combines dense embedding rank with a local BM25 lexical rank using reciprocal rank fusion. The current 11-record demo produces identical rankings and scores with both methods, so `dense` remains the default. Set `RETRIEVAL_METHOD=hybrid` in `backend/.env` to try hybrid in the app after restarting it. Re-evaluate the choice after importing more records.

LLM query expansion is an optional experiment based on the supplied query expansion notebook. Compare these two commands from `backend/`:

```sh
python -m evaluate --method dense --expansion off
python -m evaluate --method dense --expansion llm
```

The `llm` mode asks the configured chat model to generate one expanded search query containing equivalent wording. Retrieval embeds both the original and expanded query, while the original question alone determines whether a record is eligible. The prompt forbids guessed diagnoses, but generated text still needs manual review for added assumptions. This mode costs one chat call and one additional BGE-M3 embedding per question. It is off by default. To try it in the app after evaluation, set `QUERY_EXPANSION=llm` in `backend/.env` and restart the app. You can combine it with hybrid using `--method hybrid --expansion llm`. Query decomposition from the other notebook is a separate technique for multi-part questions and is not part of this experiment.

To run the same cases through the complete answer path, use `python -m evaluate --answers`. This calls the configured chat model and writes `evaluation/results/answer-review.json`. The `source_decision_correct` field checks whether a relevant source was cited or an unsupported question was declined. The `factual_review` field starts as `pending`: read the generated answer against its cited record before marking it correct or incorrect. The generated report is ignored by Git.

Use `python -m evaluate --answers --check-claims` to ask the model for exact source quotes behind each answer sentence. Python verifies that the proposed quotes appear in the cited record, and the report marks missing or mismatched evidence for manual review. This flag is advisory: the model can reject supported sentences or pair a quote with an unsupported inference. It is not used to suppress live answers.

Add `--case corolla-fan` to run a single labelled question while learning or debugging. The answer report is replaced with the selected run.

## Tests

```powershell
python -m pytest -q
```

Tests use fake Ollama responses and temporary JSON/cache files. They cover topic rejection, canonical no-information answers, feedback persistence, extraction/review/save/retrieval, cache refresh, expert profiles, atomic writes and audio validation. Whisper decoding is stubbed in unit tests; real audio requires installing the updated requirements and downloading the speech model. The ASGI TestClient needs the operating system's local socket support.

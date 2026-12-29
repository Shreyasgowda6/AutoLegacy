# AutoLegacy Demo RAG API — v0.4

Base URL: `http://localhost:8000`. Search uses only approved records in the JSON knowledge base. Unknown request fields are rejected. This local demo has no user accounts or API key.

## POST /api/chat

Request:

```json
{"question": "Why might an engine overheat?", "top_k": 3}
```

`question` is required and nonempty (maximum 20,000 characters). `top_k` is optional, defaults to 3, and supports 1–10. A follow-up request may also include `clarification_question` and `clarification_answer` (each at most 2,000 characters); the original question stays unchanged.

Response **200**:

```json
{
  "answer": "No information available.",
  "sources": [],
  "insufficient_evidence": true,
  "clarification_question": null
}
```

When one missing detail may help, `clarification_question` contains a single question. The frontend asks it once, sends the reply alongside the original question, and then shows either a cited answer or the normal knowledge-gap option. A response may contain a provisional cited answer and a clarification question when the recorded case lacks a confirmed cause and solution. Clarification never makes a possible cause confirmed.

When relevant evidence exists, `answer` summarizes the retrieved records and `sources` contains the cited JSON records plus numeric cosine `distance` (lower is closer). Each source includes `id`, `problem`, `symptoms`, `operating_conditions`, `possible_causes`, `diagnostic_steps`, `observed_test_results`, `confirmed_cause`, `solution`, `expert_insight`, `common_mistakes`, `safety_precautions` and `source_type: "synthetic"`. `diagnostic_steps` describes checks to consider; `observed_test_results` records outcomes explicitly observed in the case. Answers cite `[record-id]`. All records are demonstration examples.

Records can also include nullable `expert_name`, `experience_years`, `domain`, `category`, `vehicle_make`, `vehicle_model`, `engine_type` and `original_transcript`. These details are preserved for retrieval and answer generation.

The embedding cache is created automatically on the first question and rebuilt when approved knowledge or the embedding model changes. Citations are checked against retrieved records. The separate evaluation command can flag sentences for manual evidence review; this is not a guarantee of factual correctness.

PowerShell:

```powershell
$result = Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType 'application/json' `
  -Body '{"question":"Why might an engine overheat?"}'
$result.answer
$result.sources | Select-Object id, problem, distance
```

## GET /api/knowledge

No body. **200**: array of approved records from `backend/data/knowledge_base.json`, with defaults filled for omitted optional fields.

```powershell
Invoke-RestMethod http://localhost:8000/api/knowledge
```

`GET /api/knowledge/search?q=headlight` returns up to 20 matching approved-record summaries (`id`, `problem`, `vehicle_make`, `vehicle_model`). A blank query returns an empty list. `GET /api/knowledge/{record_id}` returns one approved-record summary or 404. These endpoints support the Knowledge Gaps record picker without listing every record or exposing interview transcripts.

## GET /api/health

No body. **200**:

```json
{"status":"ok","chat_model":"qwen3.5:9b","embedding_model":"bge-m3:latest","retrieval_method":"dense","query_expansion":"off"}
```

This confirms the HTTP process and configured model names, not Ollama connectivity.

```powershell
Invoke-RestMethod http://localhost:8000/api/health
```

## Errors

- **422**: invalid request; FastAPI `detail` array describes field errors.
- **503**: Ollama is unavailable, a model is missing, or its output is invalid; `detail` is an actionable string.
- **500**: JSON knowledge or cache cannot be read/indexed; `detail` is a generic string and server logs provide details.

## GET /api/experts

Returns profiles from `data/experts.json`, including the ten bundled synthetic profiles and any locally added experts. Each has `id`, `name`, `specialty`, `experience_years`, `bio`, `synthetic`, and optional `photo`.

## POST /api/experts

Creates a local expert profile with `name`, `specialty`, `experience_years`, `bio`, and optional `photo` as a JPEG, PNG, or WebP data URL under 500 KB. Returns **201** with a generated ID and `synthetic: false`. This local demo has no accounts, so added profiles are not authenticated.

## POST /api/feedback

Body: `{"kind":"gap","question":"buy new tyre","topic":"Knowledge gap","details":"Please add tyre selection knowledge","email":""}`. `kind` supports `gap` and `expert`; `topic` and `details` are required. Returns **201** `{"id":"uuid","status":"saved"}` after atomic persistence in ignored `data/feedback.json`.

`GET /api/feedback` lists reports, including status, expert questions, reporter replies and linked knowledge. `POST /api/feedback/{gap_id}/actions` accepts `{"action":"ask_clarification","text":"When does it happen?"}`, `reply`, `add_expert_note`, or `{"action":"resolve","linked_knowledge_id":"approved-record-id"}`. Resolving requires an approved knowledge record. This local workflow has no accounts or notifications.

## POST /api/interview/extract

Body: `{"expert_id":"expert-01","transcript":"Expert interview text"}` (nonempty, at most 20,000 characters). Returns a full Knowledge object with `review_status: "draft"` without saving. Only explicitly supplied facts are extracted; missing fields stay null/empty. **404** unknown expert, **422** no useful automotive problem.

## POST /api/knowledge

Body: `{"expert_id":"expert-01","transcript":"Original text","knowledge":{...}}`. The submitted `knowledge` object includes `problem`, `vehicle_make`, `vehicle_model`, `engine_type`, `symptoms`, `operating_conditions`, `possible_causes`, `diagnostic_steps`, `observed_test_results`, `confirmed_cause`, `solution`, `expert_insight`, `common_mistakes`, `safety_precautions`. `observed_test_results` defaults to an empty list for older clients. Returns **201** with backend-generated ID and `review_status: "pending"`. The record is not searchable until approved. Captured records remain labelled synthetic for this demonstration.

`GET /api/knowledge/pending` lists pending records. `POST /api/knowledge/{record_id}/review` accepts `{"decision":"approved","reviewer":"Reviewer name"}` or `rejected`. Approved records enter search on the next query. The reviewer name is an audit label, not authentication.

## POST /api/transcribe

Multipart `file`. WAV, MP3, M4A, WebM, Ogg and MP4 supported; maximum 25 MB and five minutes. Returns `{"text":"Interview transcription"}`. Uses faster-whisper locally on CPU; first use downloads the configured model. Temporary audio is deleted after processing. **413** size/duration, **415** unsupported format, **422** invalid/empty/no-speech audio, **503** missing dependency/model failure.

The frontend opens a prefilled feedback form when `insufficient_evidence` is true. Unsupported topics and incidental mentions in unrelated records return exactly `No information available.` with no sources. Records also include `expert_id` for contributor lookup.

Run one backend process per data directory; writes use an in-process lock. This remains a local demo without authentication or notifications.

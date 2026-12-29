# AutoLegacy frontend

Imported from [Shreyasgowda6/AutoLegacy, frontend branch](https://github.com/Shreyasgowda6/AutoLegacy/tree/frontend), source commit `e5e3de2`. The Garage Handbook layout and logo are retained. Search, gap reports, expert interview capture, and the local review queue are connected to the backend. Search results show cited records rather than placeholder documents.

The original Garage Handbook style and related documents remain. The expert section now lists ten synthetic profiles and each can be selected for an interview. Feedback reports are saved through the backend; a no-information answer automatically opens the gap report. The sticky header and Explore navigation let you return to the page top.

## Expert Interview

Choose Expert Interview in the header or Interview this expert in the directory. Select an expert, paste text or record/upload audio, extract structured knowledge, edit it, and choose Submit for review. The local review queue shows the complete fields and original transcript. Approve a pending record before search includes it. The reviewer name is an audit label, not authentication.

## Knowledge Gaps

The search page can ask one targeted clarification when a personal question lacks the vehicle or a retrieved case has incomplete evidence. The reply is sent with the original question; an unsupported follow-up ends with the normal knowledge-gap option. Interview extraction also lists missing vehicle, test, cause, or repair details and lets the interviewer add a real expert reply to the transcript before extracting again.

The Knowledge Gaps page lists feedback reports. An expert can ask for clarification, the reporter can reply, and the expert can add a note. To resolve a report, search for an approved knowledge record and link it. If no record matches, the Other path opens interview capture; the new record must be reviewed before it can be linked. The picker searches across vehicles and problems rather than listing every record. This local demo has no accounts or notifications, so the reporter must return to the page to see a question.

Recording requires browser and macOS microphone permission. If an embedded preview cannot request the microphone, open `http://127.0.0.1:5173/#interview` in Chrome or Safari. The UI now shows a permission-waiting state and specific denial/device errors. Install the updated backend requirements and restart the backend before using local transcription; the first use downloads a small Whisper model. Text capture does not need Whisper. Audio is temporarily processed on the backend and then deleted. See [AUDIO_PIPELINE.md](../AUDIO_PIPELINE.md) for the full flow.

## Run locally

Keep Ollama running. In terminal 1:

```powershell
cd C:\Users\suhai\Desktop\AutoLegacy\backend
python -m uvicorn app.main:app --reload --port 8000
```

In terminal 2:

```powershell
cd C:\Users\suhai\Desktop\AutoLegacy\frontend
npm.cmd ci
npm.cmd run dev
```

Open the URL printed by Vite (normally <http://localhost:5173>). Type a question and press Enter; the original mobile layout also exposes the search button. Initial model loading may take longer. Both the terminal CLI and frontend use the same JSON knowledge base and RAG backend.

Vite proxies `/api` to `http://127.0.0.1:8000`, so no frontend configuration is needed for local development. To use another backend, copy `.env.example` to `.env` and set `VITE_API_BASE_URL` to its origin, then restart Vite. The backend must allow that frontend origin through CORS when using a direct cross-origin URL.

## Verify/build

```powershell
npx.cmd tsc --noEmit
npm.cmd run build
```

The production files are written to `dist/`. Production hosting must forward `/api` to FastAPI or build with `VITE_API_BASE_URL` set to the backend origin; the Vite dev proxy is only for local development. This task does not deploy the site.

API shapes are defined in [API_CONTRACT.md](../API_CONTRACT.md). There is one demo knowledge base. Missing information returns the canonical no-information message and opens feedback; failed requests preserve the question for retry. Generated answers appear in the original answer card and contributors are resolved through the expert directory. Captured interviews remain synthetic demonstration records.

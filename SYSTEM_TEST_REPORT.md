# AutoLegacy 1.0 system check — 29 December 2026

## Result

The local 1.0 workflows passed the checks below. This is a demo readiness result for synthetic records, not a claim of general automotive diagnostic accuracy or production security.

| Check | Result | What it covers |
| --- | --- | --- |
| Backend automated suite | 55 passed | RAG, citations, capture, review, gaps, expert profiles, audio validation, storage |
| Frontend build and TypeScript | Passed | Compiles the current UI without type errors |
| Labeled BGE-M3 retrieval | 33/33 known cases, 17/17 abstentions, 50/50 exact source sets | Source choice on the bundled 50 synthetic questions |
| Live API answer check | Passed | Ford Focus answer cited the correct record; Corolla price question declined |
| Live transcription | Passed | A generated speech WAV transcribed correctly with faster-whisper |
| Browser walkthrough | Passed | Ask navigation, loading state, cited answer, expert directory, interview entry, gap page; no console errors |
| Isolated full lifecycle | Passed | Draft extraction, pending submission, approval, search visibility, gap clarification and linked resolution using temporary JSON files |

## Issues corrected during the check

- The gap page briefly showed “No reports yet” while loading. It now shows “Loading reports…”.
- The extraction API labeled an unsaved draft as approved. It now returns `review_status: "draft"`; submitted records remain pending until review.

## Repeat the core checks

From the project root:

```bash
cd backend
.venv/bin/python -m pytest -q
.venv/bin/python -m evaluate
```

In a second terminal:

```bash
cd frontend
npm run build
npx tsc --noEmit
```

`pytest` checks behavior with isolated data and fake model replies. `evaluate` uses the real BGE-M3 embedding model against labeled source IDs; it does not grade Qwen's answer wording. The frontend commands check that the site can be built and that TypeScript accepts the code.

## Limits before 2.0

- The 50 retrieval questions are based on the small synthetic demo corpus. Keep this score as the 1.0 baseline; create separate, labeled cases for each new dataset.
- The live answer check covered two questions and one extracted interview. More answers need manual review against their cited records before claiming factual correctness.
- The audio check used clear generated speech, not noisy workshop audio or long recordings.
- The local demo has no authenticated reviewer roles. Do not deploy the approval workflow publicly in this form.

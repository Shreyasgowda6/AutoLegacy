# AutoLegacy audio interview pipeline

## What happens today

1. On **Expert Interview**, the browser asks for microphone access. A standard browser on `http://127.0.0.1:5173` is recommended. Recording is a browser feature; an embedded preview can block microphone access. Uploading an existing audio file is the fallback.
2. `MediaRecorder` emits small browser blobs while recording. The UI collects them into one file when recording stops. These blobs are a recording mechanism, not knowledge chunks.
3. The UI previews the file. **Transcribe recording** uploads it as multipart form data to `POST /api/transcribe`. The limit is five minutes and 25 MB. WAV, MP3, M4A, WebM, Ogg and MP4 are accepted.
4. The backend writes a temporary file. PyAV decodes the audio and resamples it to 16 kHz. `faster-whisper` runs the configured Whisper model locally on CPU with int8 computation. Voice activity detection (`vad_filter=True`) helps skip silence. The temporary file is deleted after processing.
5. The returned transcript appears in an editable text area. A human should correct names, vehicle models, numbers, negations, and technical terms before extracting knowledge.
6. **Extract knowledge** sends the corrected transcript to the chat model. It proposes structured fields: problem, vehicle, symptoms, conditions, possible causes, checks to consider, observed results, confirmed cause, solution, and practical notes. A conservative evidence filter removes details that lack enough matching words in the transcript. The user reviews and edits the draft.
7. **Submit for review** saves the full transcript and structured record as pending. Approval makes the record eligible for the BGE-M3 search index. The audio itself is not embedded or searched in 1.0; search uses approved text records.

## Which chunks are needed?

- **During recording:** `MediaRecorder.start(1000)` asks the browser to emit data roughly once a second. The UI combines these blobs before upload. This does not split the meaning of an interview.
- **For speech recognition:** A five-minute file can be sent to `faster-whisper` as one upload. Its decoder and voice activity filter handle the speech processing. Manually cutting every 30 seconds now would add boundary errors and stitching work without a demonstrated benefit.
- **For knowledge extraction:** The current five-minute transcript usually fits the model context. Keep the interview together so the model can connect a symptom, the test performed, the observed result, and the confirmed repair. If interviews become much longer, split at speaker turns or topic boundaries, extract facts per section with timestamps, then merge and review them. Do not treat a suggested test as a completed test.
- **For retrieval:** The current unit is one reviewed knowledge record. After adding larger datasets, a single long record may need smaller, coherent search passages. Keep the parent record ID and section provenance so an answer can cite the right source. Evaluate this with retrieval cases before changing the index.

## Improving transcription quality

- Start with a clear microphone and a quiet room. Verify the selected input device and the audio preview.
- The default `WHISPER_MODEL=tiny` is fast but can mishear automotive terms. A larger local model can improve accuracy at the cost of download size, memory, and processing time. Change `WHISPER_MODEL` in `backend/.env` only after comparing transcripts on a small set of real examples.
- Measure transcription errors on vehicle names, component names, numbers, and negations. These errors matter more than overall word accuracy for a repair record.
- Keep human correction and approval. Speech recognition and the extraction model can both produce plausible but wrong details.

## Verify the fix locally

From the project root, restart `bash run-app.sh` after dependency changes. The script checks the PyAV version and installs the pinned compatible version if necessary. In the app, record a short interview, stop, listen to the preview, transcribe, correct the text, extract, review, and submit. If microphone access is denied in an embedded preview, open `http://127.0.0.1:5173/#interview` in Chrome or Safari and grant the browser and macOS microphone permission.

To test the backend independently of the microphone, upload a short WAV file:

```sh
curl -F 'file=@/absolute/path/to/short-recording.wav' http://127.0.0.1:8000/api/transcribe
```

The endpoint should return JSON containing `text`. A 503 indicates a missing model or dependency; a 422 indicates an invalid or undecodable file or speech that could not be detected. Backend logs contain decoder errors.

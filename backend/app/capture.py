from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path
from threading import Lock
from uuid import uuid4
import base64
import binascii
import tempfile
import logging

from fastapi import HTTPException

from app.schemas import Expert, Knowledge, GapRecord, GapMessage
from app.storage import read_json, write_json
from app.rag import topic_terms


class Capture:
    def __init__(self, engine):
        self.engine = engine

    def experts(self):
        return [Expert.model_validate(row) for row in read_json(self.engine.settings.experts_path)]

    def create_expert(self, request):
        photo = request.photo
        if photo:
            try:
                header, encoded = photo.split(',', 1)
                if header not in {'data:image/jpeg;base64', 'data:image/png;base64', 'data:image/webp;base64'}:
                    raise ValueError('Unsupported image type')
                if len(encoded) > 700_000:
                    raise ValueError('Image too large')
                image = base64.b64decode(encoded, validate=True)
                valid = (header == 'data:image/jpeg;base64' and image.startswith(b'\xff\xd8\xff')) or (header == 'data:image/png;base64' and image.startswith(b'\x89PNG\r\n\x1a\n')) or (header == 'data:image/webp;base64' and image.startswith(b'RIFF') and image[8:12] == b'WEBP')
                if not valid or len(image) > 512_000:
                    raise ValueError('Invalid or oversized image')
            except (ValueError, binascii.Error):
                raise HTTPException(422, 'Use a JPEG, PNG, or WebP photo under 500 KB')
        expert = Expert(id=str(uuid4()), name=request.name.strip(), specialty=request.specialty.strip(),
                        experience_years=request.experience_years, bio=request.bio.strip(), synthetic=False, photo=photo)
        with self.engine.lock:
            records = read_json(self.engine.settings.experts_path)
            records.append(expert.model_dump())
            write_json(self.engine.settings.experts_path, records)
        return expert

    def expert(self, expert_id):
        for expert in self.experts():
            if expert.id == expert_id:
                return expert
        raise HTTPException(404, 'Expert not found')

    def draft(self, request):
        expert = self.expert(request.expert_id)
        extracted = self.engine.ollama.extract(request.transcript)
        # Small local models can add plausible facts. Conservatively remove details
        # whose substantive terms are not supported by the actual interview text.
        evidence = topic_terms(request.transcript)
        def supported(text):
            words = topic_terms(text)
            return bool(words) and len(words & evidence) / len(words) >= 0.7
        fields = extracted.model_dump()
        if not supported(extracted.problem):
            fields['problem'] = 'Not specified'
        for key, value in fields.items():
            if isinstance(value, list):
                fields[key] = [item for item in value if supported(item)]
            elif key != 'problem' and isinstance(value, str) and not supported(value):
                fields[key] = None
        extracted = type(extracted).model_validate(fields)
        if extracted.problem.strip().lower() == 'not specified':
            raise HTTPException(422, 'Describe an automotive problem and what the expert observed before extracting knowledge.')
        return Knowledge(id=str(uuid4()), expert_id=expert.id, expert_name=expert.name,
                         experience_years=expert.experience_years, original_transcript=request.transcript,
                         domain='Automotive', category=expert.specialty, review_status='draft',
                         **extracted.model_dump())

    def save(self, request):
        expert = self.expert(request.expert_id)
        if request.knowledge.problem.strip().lower() == 'not specified':
            raise HTTPException(422, 'A meaningful automotive problem is required')
        record = Knowledge(id=str(uuid4()), expert_id=expert.id, expert_name=expert.name,
                           experience_years=expert.experience_years, original_transcript=request.transcript,
                           domain='Automotive', category=expert.specialty, review_status='pending',
                           **request.knowledge.model_dump())
        with self.engine.lock:
            records = self.engine.records(include_pending=True)
            records.append(record)
            write_json(self.engine.settings.knowledge_path, [r.model_dump() for r in records])
        return record

    def pending(self):
        return [record for record in self.engine.records(include_pending=True) if record.review_status == 'pending']

    def review(self, record_id, request):
        with self.engine.lock:
            records = self.engine.records(include_pending=True)
            for index, record in enumerate(records):
                if record.id == record_id:
                    if record.review_status != 'pending':
                        raise HTTPException(409, 'Only pending knowledge can be reviewed')
                    updated = record.model_copy(update={
                        'review_status': request.decision,
                        'reviewed_by': request.reviewer,
                        'reviewed_at': datetime.now(timezone.utc).isoformat(),
                    })
                    records[index] = updated
                    write_json(self.engine.settings.knowledge_path, [r.model_dump() for r in records])
                    return updated
        raise HTTPException(404, 'Knowledge record not found')

    def feedback(self, request):
        receipt = GapRecord(id=str(uuid4()), **request.model_dump(), created_at=datetime.now(timezone.utc).isoformat())
        with self.engine.lock:
            records = read_json(self.engine.settings.feedback_path)
            records.append(receipt.model_dump())
            write_json(self.engine.settings.feedback_path, records)
        return {'id': receipt.id, 'status': 'saved'}

    def gaps(self):
        return [GapRecord.model_validate(row) for row in read_json(self.engine.settings.feedback_path)]

    def gap_action(self, gap_id, request):
        with self.engine.lock:
            records = self.gaps()
            for index, record in enumerate(records):
                if record.id != gap_id:
                    continue
                if record.status == 'resolved':
                    raise HTTPException(409, 'Resolved gaps cannot be changed')
                now = datetime.now(timezone.utc).isoformat()
                if request.action == 'ask_clarification':
                    if record.status not in {'open', 'awaiting_review'} or not request.text.strip():
                        raise HTTPException(422, 'An open gap and a clarification question are required')
                    record.messages.append(GapMessage(role='expert', text=request.text.strip(), created_at=now))
                    record.status = 'awaiting_clarification'
                elif request.action == 'reply':
                    if record.status != 'awaiting_clarification' or not request.text.strip():
                        raise HTTPException(422, 'A reply to a pending clarification question is required')
                    record.messages.append(GapMessage(role='reporter', text=request.text.strip(), created_at=now))
                    record.status = 'open'
                elif request.action == 'add_expert_note':
                    if record.status != 'open' or not request.text.strip():
                        raise HTTPException(422, 'An open gap and an expert note are required')
                    record.messages.append(GapMessage(role='expert', text=request.text.strip(), created_at=now))
                    record.status = 'awaiting_review'
                else:
                    if record.status not in {'open', 'awaiting_review'} or not request.linked_knowledge_id:
                        raise HTTPException(422, 'Link approved knowledge before resolving the gap')
                    approved = {item.id for item in self.engine.records()}
                    if request.linked_knowledge_id not in approved:
                        raise HTTPException(422, 'Linked knowledge must exist and be approved')
                    record.linked_knowledge_id = request.linked_knowledge_id
                    record.status = 'resolved'
                records[index] = record
                write_json(self.engine.settings.feedback_path, [item.model_dump() for item in records])
                return record
        raise HTTPException(404, 'Gap report not found')


class Transcriber:
    def __init__(self, settings):
        self.settings = settings
        self.lock = Lock()

    @cached_property
    def model(self):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise HTTPException(503, 'Audio transcription needs faster-whisper. Run: python -m pip install -r requirements.txt') from exc
        try:
            return WhisperModel(self.settings.whisper_model, device='cpu', compute_type='int8',
                                cpu_threads=4, download_root=str(self.settings.whisper_cache))
        except Exception as exc:
            raise HTTPException(503, 'Could not load the local Whisper model. The first run requires a model download.') from exc

    def transcribe(self, file):
        try:
            suffix = Path(file.filename or '').suffix.lower()
            if suffix not in {'.wav', '.mp3', '.m4a', '.webm', '.ogg', '.mp4'}:
                raise HTTPException(415, 'Use WAV, MP3, M4A, WebM or Ogg audio')
            content = file.file.read(25_000_001)
            if not content:
                raise HTTPException(422, 'The audio file is empty')
            if len(content) > 25_000_000:
                raise HTTPException(413, 'Audio must be smaller than 25 MB')
            # Close the temporary file before Whisper opens it (required on Windows).
            with tempfile.TemporaryDirectory(prefix='autolegacy-audio-') as directory:
                path = Path(directory) / ('recording' + suffix)
                path.write_bytes(content)
                with self.lock:
                    model = self.model
                    try:
                        from faster_whisper.audio import decode_audio
                        audio = decode_audio(str(path), sampling_rate=16000)
                        if len(audio) > 16000 * 300:
                            raise HTTPException(413, 'Recordings are limited to five minutes')
                        segments, _ = model.transcribe(audio, beam_size=1, vad_filter=True)
                        text = ' '.join(segment.text.strip() for segment in segments).strip()
                    except HTTPException:
                        raise
                    except Exception as exc:
                        if isinstance(exc, TypeError) and 'metadata_errors' in str(exc):
                            raise HTTPException(503, 'Audio decoder version is incompatible. From backend/, run: python -m pip install -r requirements.txt, then restart the app.') from exc
                        logging.getLogger(__name__).exception('Audio decoding or transcription failed')
                        raise HTTPException(422, 'Could not decode or transcribe the audio. Try a clearer recording or enter text.') from exc
                if not text:
                    raise HTTPException(422, 'No speech detected. Try a clearer recording or enter text.')
                return {'text': text}
        finally:
            file.file.close()

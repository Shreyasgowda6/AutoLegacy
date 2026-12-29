import logging
import json
from datetime import datetime, timezone
from threading import Lock

from fastapi import FastAPI, UploadFile, File, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import load_settings
from app.ollama import OllamaError
from app.rag import RAG
from app.capture import Capture, Transcriber
from app.schemas import ChatRequest, ChatResponse, Knowledge, KnowledgeOption, Expert, ExpertCreate, FeedbackInput, FeedbackReceipt, GapRecord, GapAction, InterviewInput, SaveKnowledge, KnowledgeReview


def create_app(settings=None, rag=None):
    settings = settings or load_settings()
    engine = rag or RAG(settings)
    capture = Capture(engine)
    audio = Transcriber(settings)
    query_log_lock = Lock()
    app = FastAPI(title='AutoLegacy Demo RAG', version='0.3.0', description='Capture expert knowledge and retrieve grounded answers from JSON.')
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])

    @app.exception_handler(OllamaError)
    async def ollama_error(request, exc):
        return JSONResponse(status_code=503, content={'detail': str(exc)})

    @app.exception_handler(Exception)
    async def backend_error(request, exc):
        logging.getLogger(__name__).exception('RAG request failed')
        return JSONResponse(status_code=500, content={'detail': 'Could not read or index the JSON knowledge base. Check backend logs.'})

    @app.get('/api/health')
    def health():
        return {'status': 'ok', 'chat_model': settings.chat_model, 'embedding_model': settings.embedding_model,
                'retrieval_method': settings.retrieval_method, 'query_expansion': settings.query_expansion}

    @app.get('/api/knowledge', response_model=list[Knowledge])
    def knowledge():
        return engine.records()

    @app.get('/api/knowledge/search', response_model=list[KnowledgeOption])
    def search_knowledge(q: str = Query(default='', max_length=100)):
        terms = q.casefold().split()
        if not terms:
            return []
        matches = []
        for record in engine.records():
            label = ' '.join(filter(None, [record.vehicle_make, record.vehicle_model, record.problem]))
            if all(term in label.casefold() for term in terms):
                matches.append((not label.casefold().startswith(q.casefold()), label.casefold(), record.id, record))
        return [KnowledgeOption(id=record.id, problem=record.problem, vehicle_make=record.vehicle_make,
                                vehicle_model=record.vehicle_model) for _, _, _, record in sorted(matches)[:20]]

    @app.post('/api/chat', response_model=ChatResponse)
    def chat(request: ChatRequest):
        entry = {'timestamp': datetime.now(timezone.utc).isoformat(),
                 'question': request.question,
                 'clarification_question': request.clarification_question,
                 'clarification_answer': request.clarification_answer}
        try:
            result = engine.ask(request)
            entry.update({'answer': result.answer, 'insufficient_evidence': result.insufficient_evidence,
                          'next_clarification_question': result.clarification_question,
                          'source_ids': [source.id for source in result.sources]})
            return result
        except Exception as exc:
            entry['error'] = type(exc).__name__
            raise
        finally:
            try:
                with query_log_lock:
                    settings.query_log_path.parent.mkdir(parents=True, exist_ok=True)
                    with settings.query_log_path.open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(entry, ensure_ascii=False) + '\n')
            except OSError:
                logging.getLogger(__name__).exception('Could not save local query history')

    @app.get('/api/experts', response_model=list[Expert])
    def experts():
        return capture.experts()

    @app.post('/api/experts', response_model=Expert, status_code=201)
    def create_expert(request: ExpertCreate):
        return capture.create_expert(request)

    @app.post('/api/feedback', response_model=FeedbackReceipt, status_code=201)
    def feedback(request: FeedbackInput):
        return capture.feedback(request)

    @app.get('/api/feedback', response_model=list[GapRecord])
    def gaps():
        return capture.gaps()

    @app.post('/api/feedback/{gap_id}/actions', response_model=GapRecord)
    def gap_action(gap_id: str, request: GapAction):
        return capture.gap_action(gap_id, request)

    @app.post('/api/interview/extract', response_model=Knowledge)
    def extract(request: InterviewInput):
        return capture.draft(request)

    @app.post('/api/knowledge', response_model=Knowledge, status_code=201)
    def save(request: SaveKnowledge):
        return capture.save(request)

    @app.get('/api/knowledge/pending', response_model=list[Knowledge])
    def pending_knowledge():
        return capture.pending()

    @app.get('/api/knowledge/{record_id}', response_model=KnowledgeOption)
    def knowledge_option(record_id: str):
        for record in engine.records():
            if record.id == record_id:
                return KnowledgeOption(id=record.id, problem=record.problem, vehicle_make=record.vehicle_make,
                                       vehicle_model=record.vehicle_model)
        raise HTTPException(404, 'Approved knowledge record not found')

    @app.post('/api/knowledge/{record_id}/review', response_model=Knowledge)
    def review_knowledge(record_id: str, request: KnowledgeReview):
        return capture.review(record_id, request)

    @app.post('/api/transcribe')
    def transcribe(file: UploadFile = File(...)):
        return audio.transcribe(file)

    return app


app = create_app()

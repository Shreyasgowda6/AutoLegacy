import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.ollama import Ollama, OllamaError
from app.rag import RAG, cosine_distance, matches_topic, quote_in_source, bm25_scores, VEHICLE_CLARIFICATION
from app.schemas import ChatRequest, GroundedAnswer, Knowledge, Source


class FakeOllama:
    def __init__(self):
        self.embedded = []
        self.answered = []
        self.citation = None
        self.clarification = None
        self.clarification_calls = []

    def embed(self, text):
        self.embedded.append(text)
        return [1.0, 0.0] if 'overheat' in text.lower() else [0.0, 1.0]

    def answer(self, payload):
        data = json.loads(payload)
        self.answered.append(data)
        source_id = self.citation or data['records'][0]['id']
        return GroundedAnswer(answer=f'Possible coolant loss [{source_id}]', source_ids=[source_id], insufficient_evidence=False)

    def expand_query(self, question):
        return question + ' high engine temperature'

    def clarify(self, payload):
        self.clarification_calls.append(json.loads(payload))
        return self.clarification


def test_vehicle_name_alone_does_not_match_an_unrelated_fault():
    record = Knowledge(id='clio-battery', problem='Renault Clio battery flat after parking',
                       vehicle_make='Renault', vehicle_model='Clio')
    assert not matches_topic('What caused Renault Clio vibration at idle while in gear?', record)


def test_single_shared_word_does_not_match_a_different_long_question():
    record = Knowledge(id='clio-battery', problem='Renault Clio battery flat after parking',
                       vehicle_make='Renault', vehicle_model='Clio')
    assert not matches_topic('How do I repair a Tesla high-voltage battery?', record)


def test_opposite_operating_condition_is_not_a_supported_case():
    record = Knowledge(id='corolla', problem='Overheating in slow traffic',
                       vehicle_make='Toyota', vehicle_model='Corolla',
                       operating_conditions=['Normal temperature at motorway speed'])
    assert not matches_topic('My Toyota Corolla overheats only at motorway speed, not in traffic', record)


def test_claim_quote_must_appear_in_a_source_field():
    source = Source(id='one', problem='Cooling fan fault', observed_test_results=['Fan motor made a grinding sound'], distance=0.1)
    assert quote_in_source('made a grinding sound', source)
    assert not quote_in_source('made a clicking sound', source)


def test_lexical_rank_rewards_fault_terms_instead_of_vehicle_name():
    records = [
        Knowledge(id='brake', problem='Brake vibration while slowing down', vehicle_make='Renault', vehicle_model='Clio'),
        Knowledge(id='battery', problem='Battery drain overnight', vehicle_make='Renault', vehicle_model='Clio'),
    ]
    scores = bm25_scores('Why does my Renault Clio vibrate while braking?', records)
    assert scores['brake'] > scores['battery']


@pytest.fixture
def rag(tmp_path):
    settings = Settings(knowledge_path=tmp_path / 'knowledge.json', index_path=tmp_path / 'embeddings.json', feedback_path=tmp_path / 'feedback.json')
    settings.knowledge_path.write_text(json.dumps([
        {'id': 'overheating', 'problem': 'Engine overheating', 'possible_causes': ['Coolant loss']},
        {'id': 'starting', 'problem': 'Intermittent starting issue'},
    ]))
    return RAG(settings, FakeOllama())


def test_full_json_rag_pipeline(rag):
    response = rag.ask(ChatRequest(question='Why is it overheating?'))
    assert not response.insufficient_evidence
    assert [s.id for s in response.sources] == ['overheating']
    assert response.sources[0].possible_causes == ['Coolant loss']
    assert response.sources[0].source_type == 'synthetic'
    assert len(rag.ollama.embedded) == 3
    assert len(rag.ollama.answered[0]['records']) == 1
    assert 'demo_mode' not in response.model_dump()


def test_partial_case_can_ask_one_follow_up(rag):
    rag.ollama.clarification = 'Which test result did you observe?'
    first = rag.ask(ChatRequest(question='Why is it overheating?'))
    assert first.clarification_question == 'Which test result did you observe?'
    second = rag.ask(ChatRequest(question='Why is it overheating?',
                                 clarification_question=first.clarification_question,
                                 clarification_answer='The coolant level was low'))
    assert second.clarification_question is None
    assert len(rag.ollama.clarification_calls) == 1
    assert 'The coolant level was low' in rag.ollama.answered[-1]['question']


def test_no_source_can_ask_one_follow_up_then_abstain(rag):
    rag.ollama.clarification = 'Which vehicle is involved?'
    first = rag.ask(ChatRequest(question='My car overheats at motorway speed, not in traffic'))
    assert first.insufficient_evidence and first.clarification_question == 'Which vehicle is involved?'
    second = rag.ask(ChatRequest(question='My car overheats at motorway speed, not in traffic',
                                 clarification_question=first.clarification_question,
                                 clarification_answer='Toyota Corolla'))
    assert second.clarification_question is None
    assert len(rag.ollama.clarification_calls) == 1


def test_price_question_without_price_record_does_not_ask_for_more_detail(rag):
    rag.ollama.clarification = 'null'
    response = rag.ask(ChatRequest(question='What cost Ford Focus?'))
    assert response.insufficient_evidence
    assert response.clarification_question is None
    assert rag.ollama.clarification_calls == []


def test_literal_null_follow_up_is_discarded(rag):
    rag.ollama.clarification = 'null'
    response = rag.ask(ChatRequest(question='My car overheats at motorway speed, not in traffic'))
    assert response.clarification_question is None


def test_personal_question_requires_vehicle_before_using_a_specific_case(rag):
    rag.settings.knowledge_path.write_text(json.dumps([
        {'id': 'clio', 'problem': 'Vibration at idle', 'vehicle_make': 'Renault', 'vehicle_model': 'Clio',
         'confirmed_cause': 'Collapsed mount', 'solution': 'Replace mount'},
    ]))
    first = rag.ask(ChatRequest(question='My car has vibration at idle'))
    assert first.clarification_question == VEHICLE_CLARIFICATION
    assert first.sources == [] and rag.ollama.answered == []
    unknown = rag.ask(ChatRequest(question='My car has vibration at idle',
                                  clarification_question=VEHICLE_CLARIFICATION,
                                  clarification_answer='Suzuki Swift'))
    assert unknown.insufficient_evidence and unknown.sources == []
    matching = rag.ask(ChatRequest(question='My car has vibration at idle',
                                   clarification_question=VEHICLE_CLARIFICATION,
                                   clarification_answer='Renault Clio'))
    assert [source.id for source in matching.sources] == ['clio']


def test_llm_expansion_uses_original_and_generated_queries(rag):
    rag.settings.query_expansion = 'llm'
    rag.retrieve(ChatRequest(question='Why is it overheating?'))
    assert rag.ollama.embedded[-2:] == [
        'Why is it overheating?', 'Why is it overheating? high engine temperature',
    ]


def test_index_cache_reused_across_instances(rag):
    rag.index()
    other = RAG(rag.settings, FakeOllama())
    other.index()
    assert other.ollama.embedded == []


def test_json_edits_and_model_change_rebuild_cache(rag):
    rag.index()
    rag.settings.knowledge_path.write_text(json.dumps([{'id': 'new', 'problem': 'New overheating knowledge'}]))
    records, vectors = rag.index()
    assert records[0].id == 'new'
    assert len(vectors) == 1
    rag.settings.embedding_model = 'another-model'
    before = len(rag.ollama.embedded)
    rag.index()
    assert len(rag.ollama.embedded) == before + 1


def test_deleted_records_cannot_be_retrieved(rag):
    rag.index()
    rag.settings.knowledge_path.write_text('[]')
    response = rag.ask(ChatRequest(question='overheating'))
    assert response.insufficient_evidence and response.sources == []
    assert rag.ollama.answered == []


def test_no_relevant_match_does_not_generate(rag):
    rag.settings.knowledge_path.write_text(json.dumps([{'id': 'one', 'problem': 'Overheating'}]))
    response = rag.ask(ChatRequest(question='unrelated starting issue'))
    assert response.insufficient_evidence
    assert rag.ollama.answered == []


def test_fabricated_citations_are_rejected(rag):
    rag.ollama.citation = 'invented'
    response = rag.ask(ChatRequest(question='overheating'))
    assert response.insufficient_evidence and response.sources == []


def test_corrupt_cache_is_rebuilt(rag):
    rag.settings.index_path.write_text('not json')
    assert len(rag.index()[0]) == 2
    cached = json.loads(rag.settings.index_path.read_text())
    cached['embeddings'] = [[0, 0], [0, 0]]
    rag.settings.index_path.write_text(json.dumps(cached))
    assert rag.index()[1] == [[1.0, 0.0], [0.0, 1.0]]


def test_bad_knowledge_is_not_silently_ignored(rag):
    rag.settings.knowledge_path.write_text('[{"id":"duplicate","problem":"A"},{"id":"duplicate","problem":"B"}]')
    with pytest.raises(ValueError, match='unique'):
        rag.index()
    rag.settings.knowledge_path.write_text('invalid JSON')
    with pytest.raises(ValueError):
        rag.index()


def test_api_without_mode_or_approval(rag):
    with TestClient(create_app(rag.settings, rag)) as client:
        assert client.get('/api/health').status_code == 200
        assert len(client.get('/api/knowledge').json()) == 2
        response = client.post('/api/chat', json={'question': 'overheating'})
        assert response.status_code == 200
        assert response.json()['sources'][0]['id'] == 'overheating'
        log_entry = json.loads(rag.settings.query_log_path.read_text().splitlines()[0])
        assert log_entry['question'] == 'overheating'
        assert log_entry['source_ids'] == ['overheating']
        assert log_entry['answer'] == response.json()['answer']
        follow_up = client.post('/api/chat', json={'question': 'overheating',
            'clarification_question': 'What did you observe?', 'clarification_answer': 'Coolant level was low'})
        assert follow_up.status_code == 200
        follow_up_log = json.loads(rag.settings.query_log_path.read_text().splitlines()[1])
        assert follow_up_log['clarification_answer'] == 'Coolant level was low'
        assert client.post('/api/chat', json={'question': 'overheating', 'demo_mode': True}).status_code == 422
        assert client.post('/api/chat', json={'question': ' '}).status_code == 422
        assert client.post('/api/chat', json={'question': 'test', 'top_k': 0}).status_code == 422
        assert client.post('/api/knowledge/one/approve').status_code == 404
        assert '/api/feedback/{gap_id}/actions' in client.get('/openapi.json').json()['paths']


def test_cosine_distance():
    assert cosine_distance([1, 0], [1, 0]) == 0
    assert cosine_distance([1, 0], [0, 1]) == 1
    with pytest.raises(ValueError):
        cosine_distance([0, 0], [1, 0])
    with pytest.raises(ValueError):
        cosine_distance([1], [1, 0])


def test_ollama_payloads_and_validation(monkeypatch):
    ai = Ollama(Settings())
    calls = []
    def request(path, payload):
        calls.append((path, payload))
        if path == 'embed':
            return {'embeddings': [[1.0, 0.5]]}
        return {'message': {'content': json.dumps({'answer': 'Known fact', 'source_ids': ['one'], 'insufficient_evidence': False})}}
    monkeypatch.setattr(ai, 'request', request)
    assert ai.embed('text') == [1.0, 0.5]
    assert ai.answer('{}').source_ids == ['one']
    assert calls[1][1]['think'] is False
    assert calls[1][1]['format']['additionalProperties'] is False
    monkeypatch.setattr(ai, 'request', lambda *args: {'embeddings': [[]]})
    with pytest.raises(OllamaError):
        ai.embed('text')


def test_missing_model_error_is_actionable(monkeypatch):
    request = httpx.Request('POST', 'http://localhost:11434/api/embed')
    def fail(*args, **kwargs):
        response = httpx.Response(404, request=request)
        raise httpx.HTTPStatusError('missing model', request=request, response=response)
    monkeypatch.setattr(httpx.Client, 'post', fail)
    with pytest.raises(OllamaError, match='Model not installed'):
        Ollama(Settings()).embed('text')


def test_only_configured_knowledge_file_is_used(rag):
    old_demo_file = rag.settings.knowledge_path.parent / 'demo_knowledge.json'
    old_demo_file.write_text(json.dumps([{'id': 'demo-only', 'problem': 'Buying a new tyre'}]))
    assert {record.id for record in rag.records()} == {'overheating', 'starting'}
    response = rag.ask(ChatRequest(question='I want to buy a new tyre'))
    assert response.insufficient_evidence and response.sources == []
    assert rag.ollama.embedded == []


def test_grounded_answer_survives_contradictory_model_flag(rag, monkeypatch):
    monkeypatch.setattr(rag.ollama, 'answer', lambda payload: GroundedAnswer(
        answer='Engine overheating has possible coolant loss. Check the coolant loss [overheating].',
        source_ids=['overheating'], insufficient_evidence=True))
    result = rag.ask(ChatRequest(question='Why is the engine overheating?'))
    assert not result.insufficient_evidence
    assert result.sources[0].id == 'overheating'


def test_real_missing_evidence_is_still_rejected(rag, monkeypatch):
    monkeypatch.setattr(rag.ollama, 'answer', lambda payload: GroundedAnswer(
        answer='There is insufficient information about coolant loss [overheating].',
        source_ids=['overheating'], insufficient_evidence=True))
    result = rag.ask(ChatRequest(question='Why is the engine overheating?'))
    assert result.insufficient_evidence and not result.sources


def test_explicit_vehicle_limits_model_context(rag):
    rag.settings.knowledge_path.write_text(json.dumps([
        {'id': 'toyota', 'problem': 'Engine overheating', 'vehicle_make': 'Toyota', 'vehicle_model': 'Corolla'},
        {'id': 'hyundai', 'problem': 'Engine overheating', 'vehicle_make': 'Hyundai', 'vehicle_model': 'i30'},
    ]))
    result = rag.ask(ChatRequest(question='Why does the Toyota Corolla overheat?'))
    assert [r['id'] for r in rag.ollama.answered[0]['records']] == ['toyota']
    assert result.sources[0].id == 'toyota'


def test_filtering_happens_before_top_k(rag):
    rag.settings.knowledge_path.write_text(json.dumps([
        {'id': 'irrelevant', 'problem': 'Engine vibration'},
        {'id': 'relevant', 'problem': 'Intermittent starting issue'},
    ]))
    response = rag.ask(ChatRequest(question='Intermittent starting problem', top_k=1))
    assert response.sources[0].id == 'relevant'


def test_citation_label_does_not_discard_valid_answer(rag, monkeypatch):
    monkeypatch.setattr(rag.ollama, 'answer', lambda payload: GroundedAnswer(
        answer='Possible coolant loss [record-id: overheating].', source_ids=['overheating'], insufficient_evidence=False))
    result = rag.ask(ChatRequest(question='Why is it overheating?'))
    assert not result.insufficient_evidence
    assert '[overheating]' in result.answer


def test_unknown_inline_reference_is_still_rejected(rag, monkeypatch):
    monkeypatch.setattr(rag.ollama, 'answer', lambda payload: GroundedAnswer(
        answer='Possible coolant loss [record-id: invented].', source_ids=['overheating'], insufficient_evidence=False))
    result = rag.ask(ChatRequest(question='Why is it overheating?'))
    assert result.insufficient_evidence

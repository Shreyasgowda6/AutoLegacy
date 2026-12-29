import hashlib
import json
import math
import os
import re
import tempfile
import logging
from collections import Counter
from threading import RLock

from app.ollama import Ollama, OllamaError
from app.schemas import ChatResponse, Knowledge, Source

INSUFFICIENT = 'No information available.'
VEHICLE_CLARIFICATION = "What is your vehicle's make and model?"

STOP_WORDS = set('a an the i my me we our you your it its is are was were be been do does did can could would should will may might have has had to of for in on at and or with from about as when why what how which please want need new get engine car vehicle information knowledge issue problem help tell explain investigate diagnose repair repairs near warning'.split())
ALIASES = {
    'overheating': 'heat', 'overheat': 'heat', 'overheats': 'heat', 'temperature': 'heat', 'hot': 'heat',
    'starting': 'start', 'starts': 'start', 'crank': 'start', 'cranking': 'start',
    'knocking': 'noise', 'knock': 'noise', 'rattle': 'noise', 'rattling': 'noise',
    'vibrating': 'vibration', 'shaking': 'vibration', 'vibrates': 'vibration',
    'leaking': 'leak', 'leakage': 'leak', 'leaks': 'leak', 'idling': 'idle',
    'tyres': 'tyre', 'tires': 'tyre', 'tire': 'tyre', 'smoking': 'smoke',
    'stalls': 'shutdown', 'stalling': 'shutdown', 'stall': 'shutdown',
    'cuts': 'shutdown', 'cut': 'shutdown', 'shuts': 'shutdown', 'shut': 'shutdown',
}

def topic_terms(text):
    return {ALIASES.get(word, word) for word in re.findall(r'[a-z0-9]+', text.lower()) if word not in STOP_WORDS}


def search_tokens(text):
    return [ALIASES.get(word, word) for word in re.findall(r'[a-z0-9]+', text.lower()) if word not in STOP_WORDS]


def search_text(record):
    return ' '.join([record.problem, record.vehicle_make or '', record.vehicle_model or '',
                     *record.symptoms, *record.operating_conditions, *record.possible_causes,
                     *record.diagnostic_steps, *record.observed_test_results,
                     record.confirmed_cause or '', record.solution or '', record.expert_insight or ''])


def bm25_scores(question, records):
    """Small-corpus lexical score over structured fields, without another service."""
    documents = [search_tokens(search_text(record)) for record in records]
    if not documents:
        return {}
    terms = set(search_tokens(question))
    frequencies = Counter(term for document in documents for term in set(document))
    average_length = sum(map(len, documents)) / len(documents)
    scores = {}
    for record, document in zip(records, documents):
        counts = Counter(document)
        length_factor = 1.2 * (0.25 + 0.75 * len(document) / average_length)
        scores[record.id] = sum(
            math.log1p((len(documents) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
            * counts[term] * 2.2 / (counts[term] + length_factor)
            for term in terms if counts[term]
        )
    return scores


def hybrid_rank(queries, matches, records):
    """Combine dense and BM25 ranks with reciprocal rank fusion."""
    lexical_runs = [bm25_scores(query, records) for query in queries]
    lexical = {record.id: max(run[record.id] for run in lexical_runs) for record in records}
    dense_order = sorted(matches, key=lambda item: item[0])
    lexical_order = sorted((item for item in matches if lexical[item[1].id] > 0),
                           key=lambda item: (-lexical[item[1].id], item[0]))
    fused = Counter()
    for order in (dense_order, lexical_order):
        for rank, (_, record) in enumerate(order, 1):
            fused[record.id] += 1 / (60 + rank)
    return sorted(matches, key=lambda item: (-fused[item[1].id], item[0]))


def matches_topic(question, record):
    # Incidental mentions in a diagnosis or transcript do not establish topic coverage.
    query = question.lower()
    # Records of repairs cannot answer requests for local services or insurance coverage.
    if re.search(r'\b(workshops?|garages?|mechanics?|insurance|insurer|polic(?:y|ies))\b|\bnear me\b', query):
        return False
    if (re.search(r'\b(overheat\w*|hot)\b', query)
            and re.search(r'\b(motorway|highway)\b', query)
            and not re.search(r'\b(?:not|never|doesn.t|isn.t)\s+(?:overheat\w*|hot)\b', query)
            and any(re.search(r'\bnormal\b.*\b(motorway|highway)\b', condition.lower())
                    for condition in record.operating_conditions)):
        return False
    focus = ' '.join([record.problem, *record.symptoms, *record.operating_conditions,
                      *record.diagnostic_steps, *record.observed_test_results,
                      *(record.possible_causes), record.confirmed_cause or '', record.solution or ''])
    # A possible cause is not evidence that a specific symptom was observed.
    observed_focus = ' '.join([record.problem, *record.symptoms, *record.operating_conditions,
                               *record.observed_test_results])
    symptom_colors = {'white', 'blue', 'black', 'grey', 'gray'}
    requested_colors = topic_terms(question) & symptom_colors
    asks_about_alternatives = bool(re.search(r'\b(possible|considered|alternative|mentioned)\b', query))
    if requested_colors and not asks_about_alternatives and not requested_colors <= topic_terms(observed_focus):
        return False
    if 'continuous' in topic_terms(question) and re.search(r'\b(?:only|just)\b.*\b(?:start-up|startup|starting)\b', observed_focus, re.I):
        return False
    vehicle_terms = topic_terms(' '.join(part for part in [record.vehicle_make, record.vehicle_model] if part))
    query_terms = topic_terms(question) - vehicle_terms
    overlap = query_terms & (topic_terms(focus) - vehicle_terms)
    if len(overlap) < (2 if len(query_terms) >= 4 else 1):
        return False
    if re.search(r'\b(buy|purchase|prices?|costs?|shopping)\b|\bhow much\b', question.lower()):
        return bool(re.search(r'\b(buy|purchase|price|cost|shopping)\b', focus.lower()))
    return True


def vehicle_matches(question, records):
    """Honor vehicle names in a question before ranking the eligible records."""
    query = question.lower()
    def mentioned(value):
        return bool(value and re.search(r'(?<!\w)' + re.escape(value.lower()) + r'(?!\w)', query))
    def model(record):
        return (record.vehicle_model or '').split('(')[0].strip().lower()
    makes = {(r.vehicle_make or '').lower() for r in records if mentioned(r.vehicle_make)}
    models = {model(r) for r in records if mentioned(model(r))}
    # A named vehicle absent from the knowledge base must not match another make's record.
    named_after_article = re.findall(r'\b(?:a|an|the|my)\s+([A-Z][a-z][A-Za-z0-9-]*)\b', question)
    known_names = {(r.vehicle_make or '').lower() for r in records} | {model(r) for r in records}
    if any(name.lower() not in known_names for name in named_after_article):
        return []
    return [r for r in records if (not makes or (r.vehicle_make or '').lower() in makes)
            and (not models or model(r) in models)]


def supported_positive_answer(answer, sources):
    """Resolve a small model's contradictory flag only for source-grounded text."""
    plain = re.sub(r'\[[^\[\]]+\]', '', answer).strip()
    if re.search(r'no information|insufficient|not enough|does not (?:contain|provide)|cannot (?:answer|determine)|not available', plain, re.I):
        return False
    terms = topic_terms(plain)
    evidence = topic_terms(' '.join(source.model_dump_json(exclude={'id', 'original_transcript'}) for source in sources))
    return len(terms & evidence) >= 3 and len(terms & evidence) / max(1, len(terms)) >= 0.65


def quote_in_source(quote, source):
    fields = source.model_dump(exclude={'original_transcript', 'distance'})
    match = re.match(r'^([a-z_]+):\s*(.+)$', quote.strip(), re.S)
    if match:
        field, value = match.groups()
        if field not in fields:
            return False
        try:
            parsed = json.loads(value) if value.startswith(('[', '"')) else value
        except ValueError:
            return False
        fragments = parsed if isinstance(parsed, list) else [parsed]
        values = fields[field] if isinstance(fields[field], list) else [fields[field]]
    else:
        fragments = [quote]
        values = [part for value in fields.values() for part in (value if isinstance(value, list) else [value])]
    return bool(fragments) and all(
        isinstance(fragment, str) and len(fragment.split()) >= 2
        and any(isinstance(value, str) and fragment.casefold() in value.casefold() for value in values)
        for fragment in fragments
    )


def cosine_distance(left, right):
    if len(left) != len(right):
        raise ValueError('Embedding dimensions differ. Rebuild the index.')
    denominator = math.sqrt(sum(x * x for x in left)) * math.sqrt(sum(x * x for x in right))
    if denominator == 0:
        raise ValueError('Embedding vector cannot be zero')
    return max(0.0, min(2.0, 1 - sum(x * y for x, y in zip(left, right)) / denominator))


def question_with_clarification(request):
    if not request.clarification_answer or not request.clarification_answer.strip():
        return request.question
    follow_up = request.clarification_question or 'Additional detail'
    return f'{request.question}\n{follow_up}: {request.clarification_answer.strip()}'


def mentions_recorded_vehicle(question, records):
    values = {value for record in records for value in (record.vehicle_make, record.vehicle_model) if value}
    return any(re.search(r'(?<!\w)' + re.escape(value.lower()) + r'(?!\w)', question.lower()) for value in values)


class RAG:
    """JSON -> cached embeddings -> cosine retrieval -> grounded Ollama answer."""

    def __init__(self, settings, ollama=None):
        self.settings = settings
        self.ollama = ollama or Ollama(settings)
        self.lock = RLock()

    def records(self, include_pending=False):
        records = [Knowledge.model_validate(row) for row in json.loads(self.settings.knowledge_path.read_text(encoding='utf-8'))]
        if len({r.id for r in records}) != len(records):
            raise ValueError('Knowledge record IDs must be unique')
        return records if include_pending else [r for r in records if r.review_status == 'approved']

    def index(self, force=False):
        with self.lock:
            records = self.records()
            documents = [r.model_dump_json() for r in records]
            signature = hashlib.sha256(json.dumps([self.settings.embedding_model, documents]).encode()).hexdigest()
            if not force and self.settings.index_path.exists():
                try:
                    cached = json.loads(self.settings.index_path.read_text(encoding='utf-8'))
                    vectors = cached['embeddings']
                    if (cached['signature'] == signature and len(vectors) == len(records)
                            and all(isinstance(v, list) and v and all(isinstance(x, (int, float)) and math.isfinite(x) for x in v) and any(v) for v in vectors)
                            and len({len(v) for v in vectors}) <= 1):
                        return records, vectors
                except (ValueError, KeyError, TypeError):
                    pass  # A corrupt cache is rebuilt from the authoritative JSON.
            vectors = [self.ollama.embed(text) for text in documents]
            path = self.settings.index_path
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
                    temporary = stream.name
                    json.dump({'signature': signature, 'embeddings': vectors}, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
            finally:
                if temporary and os.path.exists(temporary):
                    os.unlink(temporary)
            return records, vectors

    def retrieve(self, request, method=None, expansion=None):
        question = question_with_clarification(request)
        candidates = vehicle_matches(question, self.records())
        if request.clarification_question == VEHICLE_CLARIFICATION and request.clarification_answer:
            vehicle_reply = request.clarification_answer.lower()
            candidates = [record for record in candidates if any(
                value and re.search(r'(?<!\w)' + re.escape(value.lower()) + r'(?!\w)', vehicle_reply)
                for value in (record.vehicle_make, record.vehicle_model)
            )]
        mode = expansion or self.settings.query_expansion
        if mode not in {'off', 'llm'}:
            raise ValueError('Unknown query expansion mode')
        queries = [question]
        if mode == 'llm':
            expanded = self.ollama.expand_query(question).strip()
            if expanded and expanded.casefold() != question.casefold():
                queries.append(expanded)
        # A generated phrase may introduce a new topic; only the original question grants eligibility.
        eligible = {record.id for record in candidates if matches_topic(question, record)}
        if not eligible:
            return []
        records, vectors = self.index()
        if not records:
            return []
        query_vectors = [self.ollama.embed(query) for query in queries]
        matches = [(min(cosine_distance(query, vector) for query in query_vectors), record) for record, vector in zip(records, vectors)
                   if record.id in eligible]
        matches = [item for item in matches if item[0] <= self.settings.max_distance]
        chosen = method or self.settings.retrieval_method
        if chosen == 'hybrid':
            matches = hybrid_rank(queries, matches, records)
        elif chosen == 'dense':
            matches.sort(key=lambda item: item[0])
        else:
            raise ValueError('Unknown retrieval method')
        return [Source(**record.model_dump(), distance=distance) for distance, record in matches[:request.top_k]]

    def ask(self, request):
        question = question_with_clarification(request)
        sources = self.retrieve(request)
        if (sources and not request.clarification_answer and re.search(r'\b(my|mine)\b', request.question, re.I)
                and any(source.vehicle_make or source.vehicle_model for source in sources)
                and not mentions_recorded_vehicle(request.question, sources)):
            return ChatResponse(answer=INSUFFICIENT, sources=[], insufficient_evidence=True,
                                clarification_question=VEHICLE_CLARIFICATION)
        if not sources:
            return ChatResponse(answer=INSUFFICIENT, sources=[], insufficient_evidence=True,
                                clarification_question=self.suggest_clarification(request))
        result = self.ollama.answer(json.dumps({'question': question, 'records': [s.model_dump(exclude={
            'original_transcript', 'expert_id', 'expert_name', 'experience_years', 'domain', 'category', 'distance',
        }) for s in sources]}))
        allowed = {s.id for s in sources}
        def citation_id(value):
            # Local models sometimes format a valid ID as "record-id: UUID".
            return re.sub(r'^(?:record[-_ ]?id|source|id)\s*:\s*', '', value.strip(), flags=re.I).strip()
        cited = {citation_id(value) for value in result.source_ids}
        answer = re.sub(r'\[([^\[\]]+)\]', lambda match: '[' + citation_id(match.group(1)) + ']', result.answer)
        inline = set(re.findall(r'\[([^\[\]]+)\]', answer))
        if not cited or not cited <= allowed or not inline <= cited:
            return ChatResponse(answer=INSUFFICIENT, sources=[], insufficient_evidence=True)
        cited_sources = [source for source in sources if source.id in cited]
        if result.insufficient_evidence:
            if not supported_positive_answer(answer, cited_sources):
                return ChatResponse(answer=INSUFFICIENT, sources=[], insufficient_evidence=True,
                                    clarification_question=self.suggest_clarification(request, sources))
            logging.getLogger(__name__).warning('Corrected contradictory insufficient-evidence flag for cited records: %s', sorted(cited))
        text = answer
        if not inline:
            text += '\n\nSources: ' + ' '.join(f'[{s.id}]' for s in sources if s.id in cited)
        partial = all(not source.confirmed_cause and not source.solution for source in cited_sources)
        clarification = self.suggest_clarification(request, cited_sources) if partial else None
        return ChatResponse(answer=text, sources=cited_sources, insufficient_evidence=False,
                            clarification_question=clarification)

    def suggest_clarification(self, request, sources=None):
        # One follow-up at most. A second unsupported search becomes a normal gap.
        if request.clarification_answer and request.clarification_answer.strip():
            return None
        # A workshop case without prices cannot answer a purchase or repair-cost question.
        if re.search(r'\b(buy|purchase|prices?|costs?|shopping)\b|\bhow much\b', request.question, re.I):
            return None
        if sources is None:
            records = self.records()
            scores = bm25_scores(request.question, records)
            candidates = sorted((record for record in records if scores.get(record.id, 0) > 0),
                                key=lambda record: -scores[record.id])[:8]
        else:
            candidates = sources
        if not candidates:
            return None
        summaries = [{'vehicle_make': item.vehicle_make, 'vehicle_model': item.vehicle_model,
                      'problem': item.problem, 'symptoms': item.symptoms,
                      'operating_conditions': item.operating_conditions,
                      'confirmed_cause': item.confirmed_cause, 'solution': item.solution}
                     for item in candidates]
        try:
            follow_up = self.ollama.clarify(json.dumps({'question': request.question, 'approved_cases': summaries}))
            if follow_up and follow_up.strip().casefold() in {'null', 'none', 'n/a'}:
                return None
            if follow_up and re.search(r'\bmake\b', follow_up, re.I) and re.search(r'\bmodel\b', follow_up, re.I):
                return VEHICLE_CLARIFICATION
            return follow_up
        except OllamaError:
            logging.getLogger(__name__).exception('Could not generate an optional clarification')
            return None

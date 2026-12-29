"""Run the labelled retrieval baseline: python -m evaluate."""

import argparse
import json
import re
from pathlib import Path

from app.config import load_settings
from app.rag import RAG, quote_in_source
from app.schemas import ChatRequest


CASES_PATH = Path(__file__).parent / 'evaluation' / 'cases.json'
REVIEW_PATH = Path(__file__).parent / 'evaluation' / 'results' / 'answer-review.json'


def main():
    parser = argparse.ArgumentParser(description='Evaluate AutoLegacy against labelled demo questions.')
    parser.add_argument('--answers', action='store_true', help='also call the chat model and save answers for review')
    parser.add_argument('--check-claims', action='store_true', help='ask the model for exact evidence quotes in the answer report')
    parser.add_argument('--case', action='append', help='run only the named case ID; may be supplied more than once')
    parser.add_argument('--method', choices=['dense', 'hybrid'], help='override retrieval method for this run')
    parser.add_argument('--expansion', choices=['off', 'llm'], help='override query expansion for this run')
    args = parser.parse_args()
    if args.check_claims and not args.answers:
        parser.error('--check-claims requires --answers')
    cases = json.loads(CASES_PATH.read_text(encoding='utf-8'))
    if args.case:
        cases = [case for case in cases if case['id'] in args.case]
        if len(cases) != len(set(args.case)):
            parser.error('One or more --case IDs were not found or were repeated')
    engine = RAG(load_settings())
    if args.method:
        engine.settings.retrieval_method = args.method
    if args.expansion:
        engine.settings.query_expansion = args.expansion
    known_ids = {record.id for record in engine.records()}
    case_ids = [case['id'] for case in cases]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError('Evaluation case IDs must be unique')
    for case in cases:
        if not set(case['expected_source_ids']) <= known_ids:
            raise ValueError(f"Unknown expected source in case {case['id']}")

    positive = negative = hits = abstentions = exact = 0
    answer_reviews = []
    print(f'Evaluating {len(cases)} cases with {engine.settings.embedding_model}, {engine.settings.retrieval_method} search, expansion={engine.settings.query_expansion} (top 3, threshold {engine.settings.max_distance})')
    for case in cases:
        expected = set(case['expected_source_ids'])
        found = {source.id for source in engine.retrieve(ChatRequest(question=case['question']))}
        exact += found == expected
        if expected:
            positive += 1
            passed = bool(expected & found)
            hits += passed
        else:
            negative += 1
            passed = not found
            abstentions += passed
        print(f"{'PASS' if passed else 'FAIL'} {case['id']}: expected={sorted(expected)} found={sorted(found)}")
        if args.answers:
            response = engine.ask(ChatRequest(question=case['question']))
            cited = {source.id for source in response.sources}
            answer_reviews.append({
                'id': case['id'], 'question': case['question'],
                'expected_source_ids': sorted(expected), 'retrieved_source_ids': sorted(found),
                'answer': response.answer, 'cited_source_ids': sorted(cited),
                'insufficient_evidence': response.insufficient_evidence,
                'source_decision_correct': bool(cited & expected) if expected else response.insufficient_evidence,
                'factual_review': 'pending',
            })
            if args.check_claims and response.sources:
                sentences = [sentence.strip() for sentence in re.split(r'(?<=[.!?])\s+', re.sub(r'\[[^\[\]]+\]', '', response.answer).strip()) if sentence.strip() and not sentence.startswith('Sources:')]
                evidence = engine.ollama.verify_claims(json.dumps({
                    'question': case['question'], 'sentences': sentences,
                    'records': [source.model_dump(exclude={'original_transcript', 'distance'}) for source in response.sources],
                })).evidence
                sources = {source.id: source for source in response.sources}
                quote_checks = [item.supported and item.source_id in sources and bool(item.quotes)
                                and all(quote_in_source(quote, sources[item.source_id]) for quote in item.quotes)
                                for item in evidence]
                answer_reviews[-1]['claim_check'] = {
                    'status': 'quotes_found' if len(evidence) == len(sentences) and all(quote_checks) else 'needs_manual_review',
                    'sentences': sentences, 'evidence': [item.model_dump() for item in evidence],
                }

    print(f'\nKnown-case recall@3: {hits}/{positive}')
    print(f'Correct abstentions: {abstentions}/{negative}')
    print(f'Exact source sets: {exact}/{len(cases)}')
    print('These scores check sources, not the wording or technical correctness of generated answers.')
    if args.answers:
        REVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
        REVIEW_PATH.write_text(json.dumps(answer_reviews, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'Answer review saved to {REVIEW_PATH}. Check each answer against the cited record before judging factual correctness.')
        if args.check_claims:
            print('Claim checks are advisory. A quote match does not prove a sentence is true, and a flag may be a false alarm.')


if __name__ == '__main__':
    main()

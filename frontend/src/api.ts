export type Knowledge = {
  id: string;
  problem: string;
  expert_id?: string | null;
  expert_name?: string | null;
  experience_years?: number | null;
  vehicle_make: string | null;
  vehicle_model: string | null;
  engine_type: string | null;
  original_transcript?: string | null;
  symptoms: string[];
  operating_conditions: string[];
  possible_causes: string[];
  diagnostic_steps: string[];
  observed_test_results: string[];
  confirmed_cause: string | null;
  solution: string | null;
  expert_insight: string | null;
  common_mistakes: string[];
  safety_precautions: string[];
  source_type: 'synthetic';
  review_status: 'draft' | 'approved' | 'pending' | 'rejected';
  reviewed_by: string | null;
  reviewed_at: string | null;
};

export type Source = Knowledge & { distance: number };
export type KnowledgeOption = Pick<Knowledge, 'id' | 'problem' | 'vehicle_make' | 'vehicle_model'>;
export type ChatResponse = { answer: string; sources: Source[]; insufficient_evidence: boolean; clarification_question: string | null };
export type Health = { status: string; chat_model: string; embedding_model: string; retrieval_method: 'dense' | 'hybrid'; query_expansion: 'off' | 'constrained' };
export type Expert = { id: string; name: string; specialty: string; experience_years: number; bio: string; synthetic: boolean; photo: string | null };
export type ExpertCreate = Pick<Expert, 'name' | 'specialty' | 'experience_years' | 'bio' | 'photo'>;
export type KnowledgeDraft = Pick<Knowledge, 'problem' | 'vehicle_make' | 'vehicle_model' | 'engine_type' | 'symptoms' | 'operating_conditions' | 'possible_causes' | 'diagnostic_steps' | 'observed_test_results' | 'confirmed_cause' | 'solution' | 'expert_insight' | 'common_mistakes' | 'safety_precautions'>;
export type FeedbackInput = { kind: 'gap' | 'expert'; question: string; topic: string; details: string; email: string };
export type GapRecord = FeedbackInput & {
  id: string; created_at: string; status: 'open' | 'awaiting_clarification' | 'awaiting_review' | 'resolved';
  messages: { role: 'expert' | 'reporter'; text: string; created_at: string }[];
  linked_knowledge_id: string | null;
};
export type GapAction = { action: 'ask_clarification' | 'reply' | 'add_expert_note' | 'resolve'; text?: string; linked_knowledge_id?: string };

const baseUrl = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 240_000);
  try {
    const response = await fetch(`${baseUrl}${path}`, { ...options, signal: controller.signal });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      const detail = body?.detail;
      throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail)
        ? detail.map((item: { msg: string }) => item.msg).join('; ')
        : `Backend request failed (${response.status}). Check the FastAPI server on port 8000.`);
    }
    if (body === null) throw new Error('The backend returned an unexpected response. Check the API URL.');
    return body as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error('The model took too long to respond. Check Ollama and try again.');
    }
    if (error instanceof TypeError) {
      throw new Error('Cannot reach the backend. Start the FastAPI server on port 8000 and try again.');
    }
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}

export const api = {
  health: () => request<Health>('/api/health'),
  knowledge: () => request<Knowledge[]>('/api/knowledge'),
  searchKnowledge: (query: string) => request<KnowledgeOption[]>(`/api/knowledge/search?q=${encodeURIComponent(query)}`),
  knowledgeOption: (id: string) => request<KnowledgeOption>(`/api/knowledge/${encodeURIComponent(id)}`),
  experts: () => request<Expert[]>('/api/experts'),
  createExpert: (data: ExpertCreate) => request<Expert>('/api/experts', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  feedback: (data: FeedbackInput) => request<{ id: string; status: 'saved' }>('/api/feedback', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  gaps: () => request<GapRecord[]>('/api/feedback'),
  gapAction: (id: string, data: GapAction) => request<GapRecord>(`/api/feedback/${encodeURIComponent(id)}/actions`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  extract: (expert_id: string, transcript: string) => request<Knowledge>('/api/interview/extract', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expert_id, transcript }),
  }),
  save: (expert_id: string, transcript: string, knowledge: KnowledgeDraft) => request<Knowledge>('/api/knowledge', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expert_id, transcript, knowledge }),
  }),
  pendingKnowledge: () => request<Knowledge[]>('/api/knowledge/pending'),
  reviewKnowledge: (id: string, decision: 'approved' | 'rejected', reviewer: string) => request<Knowledge>(`/api/knowledge/${encodeURIComponent(id)}/review`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, reviewer }),
  }),
  transcribe: (file: File) => {
    const data = new FormData(); data.append('file', file);
    return request<{ text: string }>('/api/transcribe', { method: 'POST', body: data });
  },
  ask: (question: string, clarification?: { question: string; answer: string }) => request<ChatResponse>('/api/chat', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      question, clarification_question: clarification?.question, clarification_answer: clarification?.answer,
    }),
  }),
};

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Knowledge(Model):
    id: Text
    problem: Text
    expert_name: str | None = None
    expert_id: str | None = None
    experience_years: int | None = Field(default=None, ge=0)
    domain: str | None = None
    category: str | None = None
    vehicle_make: str | None = None
    vehicle_model: str | None = None
    engine_type: str | None = None
    original_transcript: str | None = None
    symptoms: list[str] = Field(default_factory=list)
    operating_conditions: list[str] = Field(default_factory=list)
    possible_causes: list[str] = Field(default_factory=list)
    diagnostic_steps: list[str] = Field(default_factory=list)
    observed_test_results: list[str] = Field(default_factory=list)
    confirmed_cause: str | None = None
    solution: str | None = None
    expert_insight: str | None = None
    common_mistakes: list[str] = Field(default_factory=list)
    safety_precautions: list[str] = Field(default_factory=list)
    source_type: Literal['synthetic'] = 'synthetic'
    review_status: Literal['draft', 'approved', 'pending', 'rejected'] = 'approved'
    reviewed_by: str | None = None
    reviewed_at: str | None = None


class ChatRequest(Model):
    question: Text
    top_k: int = Field(default=3, ge=1, le=10)
    clarification_question: str | None = Field(default=None, max_length=2000)
    clarification_answer: str | None = Field(default=None, max_length=2000)


class Source(Knowledge):
    distance: float


class KnowledgeOption(Model):
    id: str
    problem: str
    vehicle_make: str | None = None
    vehicle_model: str | None = None


class GroundedAnswer(Model):
    answer: Text
    source_ids: list[str]
    insufficient_evidence: bool


class QueryExpansion(Model):
    expanded_query: Text


class ClarificationDecision(Model):
    question: str | None = Field(default=None, max_length=500)


class ClaimEvidence(Model):
    source_id: str
    quotes: list[str]
    supported: bool


class ClaimVerification(Model):
    evidence: list[ClaimEvidence]


class ChatResponse(Model):
    answer: str
    sources: list[Source]
    insufficient_evidence: bool
    clarification_question: str | None = None


class Expert(Model):
    id: str
    name: str
    specialty: str
    experience_years: int
    bio: str
    synthetic: bool = True
    photo: str | None = None


class ExpertCreate(Model):
    name: str = Field(min_length=2, max_length=100)
    specialty: str = Field(min_length=2, max_length=100)
    experience_years: int = Field(ge=0, le=80)
    bio: str = Field(min_length=10, max_length=1000)
    photo: str | None = None


class FeedbackInput(Model):
    kind: Literal['gap', 'expert'] = 'gap'
    question: str = Field(default='', max_length=20000)
    topic: Text
    details: Text
    email: str = Field(default='', max_length=320)


class FeedbackReceipt(Model):
    id: str
    status: Literal['saved'] = 'saved'


class GapMessage(Model):
    role: Literal['expert', 'reporter']
    text: Text
    created_at: str


class GapRecord(FeedbackInput):
    id: str
    created_at: str
    status: Literal['open', 'awaiting_clarification', 'awaiting_review', 'resolved'] = 'open'
    messages: list[GapMessage] = Field(default_factory=list)
    linked_knowledge_id: str | None = None


class GapAction(Model):
    action: Literal['ask_clarification', 'reply', 'add_expert_note', 'resolve']
    text: str = Field(default='', max_length=20000)
    linked_knowledge_id: str | None = None


class InterviewInput(Model):
    expert_id: Text
    transcript: Text


class ExtractedKnowledge(Model):
    problem: Text
    vehicle_make: str | None
    vehicle_model: str | None
    engine_type: str | None
    symptoms: list[str]
    operating_conditions: list[str]
    possible_causes: list[str]
    diagnostic_steps: list[str]
    observed_test_results: list[str] = Field(default_factory=list)
    confirmed_cause: str | None
    solution: str | None
    expert_insight: str | None
    common_mistakes: list[str]
    safety_precautions: list[str]

    @field_validator('vehicle_make', 'vehicle_model', 'engine_type', 'confirmed_cause', 'solution', 'expert_insight')
    @classmethod
    def missing_values(cls, value):
        if value is None or value.strip().lower() in {'', 'unknown', 'not specified', 'n/a', 'null'}:
            return None
        return value.strip()

    @field_validator('symptoms', 'operating_conditions', 'possible_causes', 'diagnostic_steps', 'observed_test_results', 'common_mistakes', 'safety_precautions')
    @classmethod
    def clean_lists(cls, values):
        return [value.strip() for value in values if value.strip()]


class SaveKnowledge(InterviewInput):
    knowledge: ExtractedKnowledge


class KnowledgeReview(Model):
    decision: Literal['approved', 'rejected']
    reviewer: Text

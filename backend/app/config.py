import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def local_path(value):
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


@dataclass
class Settings:
    ollama_url: str = field(default_factory=lambda: os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434'))
    chat_model: str = field(default_factory=lambda: os.getenv('OLLAMA_CHAT_MODEL', 'qwen3.5:9b'))
    embedding_model: str = field(default_factory=lambda: os.getenv('OLLAMA_EMBEDDING_MODEL', 'bge-m3:latest'))
    knowledge_path: Path = field(default_factory=lambda: local_path(os.getenv('KNOWLEDGE_PATH', './data/knowledge_base.json')))
    index_path: Path = field(default_factory=lambda: local_path(os.getenv('INDEX_PATH', './data/embeddings.json')))
    experts_path: Path = field(default_factory=lambda: local_path(os.getenv('EXPERTS_PATH', './data/experts.json')))
    feedback_path: Path = field(default_factory=lambda: local_path(os.getenv('FEEDBACK_PATH', './data/feedback.json')))
    query_log_path: Path | None = None
    whisper_model: str = field(default_factory=lambda: os.getenv('WHISPER_MODEL', 'tiny'))
    whisper_cache: Path = field(default_factory=lambda: local_path(os.getenv('WHISPER_CACHE_PATH', './.models')))
    max_distance: float = field(default_factory=lambda: float(os.getenv('RELEVANCE_THRESHOLD', '0.65')))
    retrieval_method: str = field(default_factory=lambda: os.getenv('RETRIEVAL_METHOD', 'dense'))
    query_expansion: str = field(default_factory=lambda: os.getenv('QUERY_EXPANSION', 'off'))
    cors_origins: list[str] = field(default_factory=lambda: os.getenv('CORS_ORIGINS', 'http://localhost:5173,http://localhost:3000').split(','))

    def __post_init__(self):
        if self.query_log_path is None:
            self.query_log_path = local_path(os.environ['QUERY_LOG_PATH']) if os.getenv('QUERY_LOG_PATH') else self.knowledge_path.parent / 'query_history.jsonl'
        if not 0 <= self.max_distance <= 2:
            raise ValueError('RELEVANCE_THRESHOLD must be between 0 and 2')
        if self.retrieval_method not in {'dense', 'hybrid'}:
            raise ValueError('RETRIEVAL_METHOD must be dense or hybrid')
        if self.query_expansion not in {'off', 'llm'}:
            raise ValueError('QUERY_EXPANSION must be off or llm')


def load_settings():
    load_dotenv(ROOT / '.env')
    return Settings()

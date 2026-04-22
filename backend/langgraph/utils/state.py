from typing import Any, TypedDict
from backend.langgraph.schema.jd import JD
from backend.langgraph.schema.interview_quiz import QuizOut
from backend.langgraph.schema.learning_progress import LearningProgress


class AgentState(TypedDict):
    jd_text: str = None
    jd: JD
    learningProgress: LearningProgress
    idx_module: int = None
    idx_topic: int = None
    messages: list = None
    next_agent: str = None
    exit_graph: bool = None
    thread_id: str = None
    knowledge_rag: str = None
    rag_matches: list[dict[str, Any]] = None
    quiz_user_id: str = None
    quiz_topic: str = None
    quiz_difficulty: str = None
    quiz_id: str = None
    quiz_answer: str = None
    quiz: QuizOut = None

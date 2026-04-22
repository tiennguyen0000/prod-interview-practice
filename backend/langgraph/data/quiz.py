from backend.langgraph.models.quiz import QuizModel
from backend.db.session import SessionLocal
import uuid
from datetime import datetime, timezone

def get_quiz(quiz_id: str) -> QuizModel:
    session = SessionLocal()
    try:
        quiz_uuid = uuid.UUID(quiz_id)
        return session.query(QuizModel).filter(QuizModel.id == quiz_uuid).first()
    finally:
        session.close()


def create_quiz(
    history: list[dict],
    question: str,
    generated_by_user_id: str,
    hint: str,
    difficulty: str,
    topic: str,
) -> QuizModel:
    session = SessionLocal()
    quiz = QuizModel(
        history=history,
        question=question,
        question_date_created=datetime.now(timezone.utc),
        generated_by_user_id=generated_by_user_id,
        hint=hint,
        difficulty=difficulty,
        topic=topic,
        status="active",
        user_answer=None,
        correct_answer=None,
        answered_by_user_id=None,
        answer_matching=None,
        answer_date_created=None,
        answer_feedback=None,
        references=None,
    )
    session.add(quiz)
    session.commit()
    session.close()
    return quiz

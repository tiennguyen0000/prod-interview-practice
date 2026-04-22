from backend.db.session import Base, engine
from backend.langgraph.models.quiz import QuizModel


def init_db():
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_db()

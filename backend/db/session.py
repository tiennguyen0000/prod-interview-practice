from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
import os
from dotenv import load_dotenv

load_dotenv()

db_user = os.getenv("POSTGRES_USER", "k1")
db_password = os.getenv("POSTGRES_PASSWORD", "k1")
db_host = os.getenv("DB_HOST", "127.0.0.1")
db_port = os.getenv("DB_PORT", "5432")
db_name = os.getenv("DB_NAME", "k1")

database_url = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}",
)

engine = create_engine(
    database_url,
    echo=os.getenv("SQLALCHEMY_ECHO", "false").lower() == "true",
)

# session
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
Base = declarative_base()

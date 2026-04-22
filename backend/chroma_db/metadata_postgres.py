# db/postgres.py
from sqlalchemy import create_engine, Column, String, JSON, Text
from sqlalchemy.orm import sessionmaker, declarative_base
from pathlib import Path
import os
import yaml

# đọc config
config_path = Path(__file__).resolve().parent / "config.yml"
with open(config_path, "r", encoding="utf-8") as f:
    config = yaml.safe_load(f)
pg = config['postgresql']
db_user = os.getenv("POSTGRES_USER", pg['user'])
db_password = os.getenv("POSTGRES_PASSWORD", pg['password'])
db_host = os.getenv("DB_HOST", pg['host'])
db_port = os.getenv("DB_PORT", str(pg['port']))
db_name = os.getenv("DB_NAME", pg['database'])

DATABASE_URL = f"postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Document(Base):
    __tablename__ = "vector_metadata"
    id = Column(String, primary_key=True, index=True)
    collection = Column(String, index=True)
    content = Column(Text)
    meta = Column(JSON)

def create_table():
    Base.metadata.create_all(engine)


if __name__ == "__main__":
    create_table()
    print("Table created!")
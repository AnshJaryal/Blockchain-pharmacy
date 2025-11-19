import os
from pathlib import Path
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv

project_root = Path(__file__).resolve().parent.parent  
dotenv_path = project_root / "env" / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path)
else:
    alt = project_root / ".env"
    if alt.exists():
        load_dotenv(alt)
    else:
        load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_async_engine(DATABASE_URL, echo=False, future=True)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

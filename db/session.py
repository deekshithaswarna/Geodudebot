from contextlib import asynccontextmanager
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)
from db.models import Base
from config import config

engine = create_async_engine(
    config.database_url,
    echo=(config.log_level == "DEBUG"),
    connect_args={"check_same_thread": False},
)

_SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with _SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create all tables if they don't exist. Run once on startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

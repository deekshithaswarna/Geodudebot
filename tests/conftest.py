import os

# Must be set before config is imported
os.environ.setdefault("TELEGRAM_TOKEN", "test_token")
os.environ.setdefault("ALLOWED_USER_ID", "99999")
os.environ.setdefault("GEMINI_API_KEY", "test_key")

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from db.models import Base
from db.queries import get_or_create_user


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def user(session: AsyncSession):
    u = await get_or_create_user(session, telegram_id=99999)
    await session.commit()
    return u

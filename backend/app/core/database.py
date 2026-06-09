from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


# The async engine — one per application, shared across all requests
engine = create_async_engine(
    settings.database_url,
    echo=settings.app_env == "development",  # Log SQL queries in dev mode
    pool_size=10,
    max_overflow=20,
)

# Session factory — call this to get a database session
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Keep objects accessible after commit
)


# Base class for all SQLAlchemy models
class Base(DeclarativeBase):
    pass


async def get_db():
    """
    FastAPI dependency — yields a DB session per request, always closes it.

    Usage in endpoints:
        async def my_endpoint(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

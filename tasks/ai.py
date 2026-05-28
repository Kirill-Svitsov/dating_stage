import asyncio
import random

from celery import shared_task
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from config import settings
from core.logger import logger
from db.crud import matches as matches_crud


@shared_task(name="tasks.ai.score_match")
def score_match_task(match_id: int):
    """AI-скоринг мэтча через отдельный event loop."""
    logger.info(f"AI scoring started for match {match_id}")
    return asyncio.run(_score_match(match_id))


async def _score_match(match_id: int):
    """Асинхронная логика AI-скоринга."""
    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=settings.DEBUG,
        poolclass=NullPool,
        pool_pre_ping=True,
    )
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with async_session() as db:
            match = await matches_crud.get_match_by_id(db, match_id)
            if not match:
                logger.error(f"Match {match_id} not found")
                return {"error": "Match not found"}

            is_approved = random.random() < 0.75
            score = (
                round(random.uniform(0.3, 0.95), 2)
                if is_approved
                else round(random.uniform(0.1, 0.4), 2)
            )
            ai_status = "approved" if is_approved else "rejected"

            await matches_crud.update_match_ai_result(db, match_id, ai_status, score)
            logger.info(f"Match {match_id} scored: {ai_status} ({score})")
            return {"match_id": match_id, "ai_status": ai_status, "ai_score": score}
    finally:
        await engine.dispose()

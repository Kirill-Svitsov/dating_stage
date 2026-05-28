import asyncio
import logging

from db.crud import matches as matches_crud
from db.session import AsyncSessionLocal
from tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="tasks.matches.expire_old_matches_task")
def expire_old_matches_task():
    """
    Celery задача для протухания старых мэтчей.
    Запускается по расписанию.
    """
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(_expire_matches())
        loop.close()
        logger.info(f"Expired {result} matches")
        return result
    except Exception as e:
        logger.error(f"Error in expire_old_matches_task: {e}")
        raise


async def _expire_matches() -> int:
    """Асинхронная часть задачи"""
    async with AsyncSessionLocal() as db:
        try:
            count = await matches_crud.expire_old_matches(db)
            await db.commit()
            return count
        except Exception as e:
            await db.rollback()
            logger.error(f"Error expiring matches: {e}")
            raise

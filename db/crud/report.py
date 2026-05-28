from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.user import User
from models.user_report import UserReport
from schemas.report import UserReportCreate


async def create_report(
    db: AsyncSession,
    reporter_id: int,
    reported_user_id: int,
    report_data: UserReportCreate,
) -> UserReport:
    """Создать жалобу на пользователя"""
    report = UserReport(
        reporter_id=reporter_id,
        reported_user_id=reported_user_id,
        reason=report_data.reason,
        status="pending",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def get_reports(
    db: AsyncSession,
    status: Optional[str] = None,
    reported_user_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
) -> Tuple[List[UserReport], int]:
    """Получить список жалоб с фильтрацией"""
    query = select(UserReport).options(
        selectinload(UserReport.reporter),
        selectinload(UserReport.reported_user),
        selectinload(UserReport.resolver),
    )
    if status:
        query = query.where(UserReport.status == status)
    if reported_user_id:
        query = query.where(UserReport.reported_user_id == reported_user_id)
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    query = query.order_by(UserReport.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    reports = result.scalars().all()
    return reports, total


async def get_reports_count_for_users(db: AsyncSession, user_ids: List[int]) -> dict:
    """Получить количество активных жалоб для списка пользователей"""
    if not user_ids:
        return {}
    result = await db.execute(
        select(UserReport.reported_user_id, func.count())
        .where(UserReport.reported_user_id.in_(user_ids), UserReport.status == "pending")
        .group_by(UserReport.reported_user_id)
    )
    return {row[0]: row[1] for row in result.all()}


async def resolve_report(
    db: AsyncSession,
    report_id: int,
    admin_id: int,
    action: str,
    comment: Optional[str] = None,
) -> Optional[UserReport]:
    """Разрешить жалобу (отклонить или забанить)"""
    report = await db.get(UserReport, report_id)
    if not report or report.status != "pending":
        return None
    report.status = "resolved_" + action
    report.resolved_by = admin_id
    report.resolved_at = datetime.now(timezone.utc)
    report.resolution_comment = comment
    if action == "ban":
        user = await db.get(User, report.reported_user_id)
        if user:
            user.is_banned = True
            user.is_active = False
    await db.commit()
    await db.refresh(report)
    return report


async def get_user_reports_summary(db: AsyncSession, user_id: int) -> dict:
    """Получить сводку по жалобам на пользователя"""
    result = await db.execute(
        select(UserReport.status, func.count().label("count"))
        .where(UserReport.reported_user_id == user_id)
        .group_by(UserReport.status)
    )
    summary = {"pending": 0, "resolved_reject": 0, "resolved_ban": 0, "total": 0}
    for row in result:
        summary[row[0]] = row[1]
        summary["total"] += row[1]
    return summary

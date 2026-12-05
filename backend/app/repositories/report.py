"""Repository for After-Action Reports."""
import logging
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.models.report import AfterActionReport
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)

class AfterActionReportRepository(BaseRepository):
    def __init__(self, session: AsyncSession):
        super().__init__(session, AfterActionReport)

    async def create_report(self, org_id: int, report_data: dict, campaign_id: Optional[int] = None) -> AfterActionReport:
        return await self.create({
            "organization_id": org_id,
            "campaign_id": campaign_id,
            "report_data": report_data
        })

    async def get_reports_by_org(self, org_id: int) -> List[AfterActionReport]:
        stmt = select(self.model).where(
            and_(
                self.model.organization_id == org_id,
                self.model.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

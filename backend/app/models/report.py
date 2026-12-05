"""After-Action Report model."""
from typing import Optional, Dict, Any
from sqlalchemy import String, Integer, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import BaseModel

class AfterActionReport(BaseModel):
    """Persists generated after-action reports for campaigns/exercises."""
    __tablename__ = "after_action_reports"

    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    campaign_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    report_data: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    def __repr__(self) -> str:
        return f"<AfterActionReport(id={self.id}, org={self.organization_id}, campaign={self.campaign_id})>"

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.data.entities.base import Base


class JobWorkspaceEntity(Base):
    __tablename__ = "job_workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_uuid: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("automation_jobs.uuid", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    root_path: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

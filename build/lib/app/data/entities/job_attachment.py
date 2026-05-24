from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.data.entities.base import Base


class JobAttachmentEntity(Base):
    __tablename__ = "job_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_uuid: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("automation_jobs.uuid", ondelete="CASCADE"),
        nullable=False,
    )
    archivo_id: Mapped[int] = mapped_column(Integer, nullable=False)
    attachment_type: Mapped[str] = mapped_column(String(128), nullable=False)
    nombre_original: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_kb: Mapped[int] = mapped_column(Integer, nullable=False)
    local_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    download_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        Index("ix_job_attachments_job_uuid", "job_uuid"),
        Index("ix_job_attachments_archivo_id", "archivo_id"),
    )

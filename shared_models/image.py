"""
Shared Image model mapped to the `images` table.
"""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector

from backend.src.core.database import Base


class Image(Base):
    """Document image model."""

    __tablename__ = "images"

    image_id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    doc_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.doc_id", ondelete="CASCADE"),
        nullable=False,
    )
    img_anchor_id = Column(Text, nullable=False)
    image_index = Column(Integer, nullable=False)
    img_path = Column(Text, nullable=False)
    postfix = Column(Text, nullable=False)
    line_number = Column(Integer, nullable=False)
    summary = Column(Text, nullable=True)
    detail_desc = Column(Text, nullable=True)
    img_type = Column(Text, nullable=True)
    summary_vec = Column(Vector(1024), nullable=True)
    detail_vec = Column(Vector(1024), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=True)

    chunk_links = relationship(
        "ChunkImage",
        back_populates="image",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<Image(image_id={self.image_id}, doc_id={self.doc_id}, "
            f"img_anchor_id={self.img_anchor_id})>"
        )

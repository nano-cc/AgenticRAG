"""
Shared Chunk model mapped to the `chunks` table.
"""

from sqlalchemy import Column, ForeignKey, Integer, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector

from backend.src.core.database import Base


class Chunk(Base):
    """Document chunk model."""

    __tablename__ = "chunks"

    chunk_id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    doc_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.doc_id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_chunk_id = Column(
        UUID(as_uuid=True),
        ForeignKey("chunks.chunk_id", ondelete="CASCADE"),
        nullable=True,
    )
    chunk_level = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1024), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=True)

    parent = relationship("Chunk", remote_side=[chunk_id], backref="children")
    image_links = relationship(
        "ChunkImage",
        back_populates="chunk",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<Chunk(chunk_id={self.chunk_id}, doc_id={self.doc_id}, "
            f"chunk_level={self.chunk_level})>"
        )

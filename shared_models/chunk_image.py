"""
Shared ChunkImage association model mapped to the `chunk_image` table.
"""

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.src.core.database import Base


class ChunkImage(Base):
    """Association model between parent chunks and images."""

    __tablename__ = "chunk_image"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    doc_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.doc_id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_id = Column(
        UUID(as_uuid=True),
        ForeignKey("chunks.chunk_id", ondelete="CASCADE"),
        nullable=False,
    )
    image_id = Column(
        UUID(as_uuid=True),
        ForeignKey("images.image_id", ondelete="CASCADE"),
        nullable=False,
    )
    image_order = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=True)

    chunk = relationship("Chunk", back_populates="image_links")
    image = relationship("Image", back_populates="chunk_links")

    def __repr__(self) -> str:
        return (
            f"<ChunkImage(id={self.id}, doc_id={self.doc_id}, "
            f"chunk_id={self.chunk_id}, image_id={self.image_id})>"
        )

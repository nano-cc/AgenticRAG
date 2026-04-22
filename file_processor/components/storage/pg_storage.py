"""
PostgreSQL存储服务
"""

import uuid
import os
from typing import List, Dict
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session


class PGStorage:
    """
    PostgreSQL存储服务

    职责：
    1. 批量插入文档分块（DocChunk）
    2. 批量插入图片（DocImage）
    """

    def __init__(self, config):
        self.config = config
        self.database_url = config.DATABASE_URL

        self._engine = None
        self._SessionLocal = None

    def _get_engine(self):
        """获取数据库引擎"""
        if self._engine is None:
            self._engine = create_engine(self.database_url, pool_pre_ping=True)
        return self._engine

    def _get_session(self) -> Session:
        """获取数据库会话"""
        if self._SessionLocal is None:
            self._SessionLocal = sessionmaker(bind=self._get_engine())
        return self._SessionLocal()

    async def insert_chunks(
        self, doc_id: uuid.UUID, chunks_data: List[Dict]
    ) -> List[uuid.UUID]:
        """
        批量插入文档分块

        Args:
            doc_id: 文档ID
            chunks_data: 分块数据列表
                [
                  {
                    'content': str,
                    'parent_id': UUID|None,
                    'chunk_level': int,  # 0=父, 1=子
                    'embedding': List[float]|None
                  },
                  ...
                ]

        Returns:
            chunk_id列表
        """
        session = self._get_session()
        chunk_ids = []

        try:
            from backend.src.models.doc_chunk import DocChunk

            for chunk_data in chunks_data:
                chunk = DocChunk(
                    doc_id=doc_id,
                    parent_id=chunk_data.get("parent_id"),
                    content=chunk_data["content"],
                    embedding=chunk_data.get("embedding"),
                    chunk_level=chunk_data["chunk_level"],
                )
                session.add(chunk)
                session.flush()
                chunk_ids.append(chunk.chunk_id)

            session.commit()
            return chunk_ids

        except Exception as e:
            session.rollback()
            print(f"批量插入chunks失败: {e}")
            raise
        finally:
            session.close()

    async def insert_images(self, doc_id: uuid.UUID, images_data: List[Dict]) -> None:
        """
        批量插入图片

        Args:
            doc_id: 文档ID
            images_data: 图片数据列表
                [
                  {
                    'img_anchor_id': str,
                    'img_path': str,
                    'summary': str,
                    'detail_desc': str,
                    'context_text': str,
                    'img_type': str,
                    'summary_vec': List[float]|None,
                    'detail_vec': List[float]|None
                  },
                  ...
                ]
        """
        session = self._get_session()

        try:
            from backend.src.models.doc_image import DocImage

            for img_data in images_data:
                image = DocImage(
                    img_anchor_id=img_data["img_anchor_id"],
                    doc_id=doc_id,
                    img_path=img_data["img_path"],
                    summary=img_data.get("summary"),
                    detail_desc=img_data.get("detail_desc"),
                    context_text=img_data.get("context_text"),
                    summary_vec=img_data.get("summary_vec"),
                    detail_vec=img_data.get("detail_vec"),
                    img_type=img_data.get("img_type"),
                    postfix=os.path.splitext(img_data["img_path"])[1].lower(),
                )
                session.add(image)

            session.commit()

        except Exception as e:
            session.rollback()
            print(f"批量插入images失败: {e}")
            raise
        finally:
            session.close()

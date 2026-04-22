"""
处理链基类
"""

import uuid
from abc import ABC, abstractmethod
from typing import Dict, List, Optional


class BasePipeline(ABC):
    """
    处理链基类 - 所有文件类型的处理链都继承此类
    """

    def __init__(self, config):
        self.config = config
        self._init_components()

    def _init_components(self):
        """初始化共享组件"""
        from ..components.splitters.char_splitter import CharSplitter
        from ..components.splitters.markdown_splitter import MarkdownSplitter
        from ..components.embedding.embedding_service import EmbeddingService
        from ..components.vlm.vlm_wrapper import VLMWrapper
        from ..components.storage.pg_storage import PGStorage
        from ..components.storage.es_storage import ESStorage

        self.char_splitter = CharSplitter(self.config)
        self.md_splitter = MarkdownSplitter(self.config)
        self.embedding_service = EmbeddingService(self.config)
        self.vlm_wrapper = VLMWrapper(self.config)
        self.pg_storage = PGStorage(self.config)
        self.es_storage = ESStorage(self.config)

    @abstractmethod
    async def process(
        self, file_path: str, doc_id: uuid.UUID, document_metadata: dict
    ) -> Dict:
        """
        处理文件并存储结果

        Args:
            file_path: 本地文件路径
            doc_id: 已存在的document_id
            document_metadata: 文档元数据（file_name, file_hash, file_path, postfix等）

        Returns:
            处理结果统计 {
                'success': bool,
                'chunks_count': int,
                'images_count': int,
                'errors': list
            }
        """
        pass

    async def _process_text_chunks(
        self, text: str, doc_id: uuid.UUID, split_by_header: bool = False
    ) -> List[Dict]:
        """
        处理文本切片

        Args:
            text: 文本内容
            doc_id: 文档ID
            split_by_header: 是否按标题切分（Markdown）

        Returns:
            已入库的 chunk 信息列表
        """
        if split_by_header:
            chunks = self.md_splitter.split(text)
        else:
            chunks = self.char_splitter.split(text)

        if not chunks:
            return []

        parent_chunks: List[Dict] = []
        child_chunks: List[Dict] = []

        if split_by_header:
            for parent in chunks:
                parent_data = {
                    "content": parent["content"],
                    "chunk_level": 0,
                    "parent_id": None,
                    "embedding": None,
                }
                parent_chunks.append(parent_data)

                for child in parent.get("children", []):
                    child_chunks.append(
                        {
                            "content": child["content"],
                            "chunk_level": 1,
                            "parent_index": len(parent_chunks) - 1,
                            "parent_id": None,
                            "embedding": None,
                        }
                    )
        else:
            for chunk in chunks:
                child_chunks.append(
                    {
                        "content": chunk["content"],
                        "chunk_level": 1,
                        "parent_id": None,
                        "embedding": None,
                    }
                )

        parent_records: List[Dict] = []
        if parent_chunks:
            parent_ids = await self.pg_storage.insert_chunks(doc_id, parent_chunks)
            parent_records = [
                {
                    "chunk_id": chunk_id,
                    "content": chunk["content"],
                    "chunk_level": 0,
                    "parent_id": None,
                }
                for chunk_id, chunk in zip(parent_ids, parent_chunks)
            ]

            for child in child_chunks:
                parent_index = child.pop("parent_index", None)
                if parent_index is not None and parent_index < len(parent_ids):
                    child["parent_id"] = parent_ids[parent_index]

        if child_chunks:
            child_texts = [chunk["content"] for chunk in child_chunks]
            embeddings = await self.embedding_service.get_embeddings_batch(child_texts)
            for chunk, embedding in zip(child_chunks, embeddings):
                chunk["embedding"] = embedding

            child_ids = await self.pg_storage.insert_chunks(doc_id, child_chunks)
            child_records = [
                {
                    "chunk_id": chunk_id,
                    "content": chunk["content"],
                    "chunk_level": 1,
                    "parent_id": chunk.get("parent_id"),
                }
                for chunk_id, chunk in zip(child_ids, child_chunks)
            ]
        else:
            child_records = []

        return parent_records + child_records

    async def _index_chunks_to_es(self, doc_id: uuid.UUID, chunks_data: List[Dict]):
        """索引chunks到Elasticsearch"""
        chunks_to_index = [
            {
                "chunk_id": str(chunk["chunk_id"]),
                "doc_id": str(doc_id),
                "content": chunk["content"],
            }
            for chunk in chunks_data
        ]
        await self.es_storage.bulk_index_chunks(chunks_to_index)

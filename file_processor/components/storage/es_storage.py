"""
Elasticsearch存储服务
"""

from typing import List, Dict
from elasticsearch import AsyncElasticsearch
from elasticsearch.helpers import async_bulk


class ESStorage:
    """
    Elasticsearch存储服务

    职责：
    1. 批量索引文档分块
    2. 批量索引图片
    """

    def __init__(self, config):
        self.config = config
        self.chunk_index = config.ES_CHUNK_INDEX
        self.image_index = config.ES_IMAGE_INDEX

        self._client = None

    async def _get_client(self) -> AsyncElasticsearch:
        """获取Elasticsearch客户端"""
        if self._client is None:
            es_url = getattr(self.config, "ELASTICSEARCH_URL", "http://elasticsearch:9200")
            self._client = AsyncElasticsearch(es_url)
        return self._client

    async def bulk_index_chunks(self, chunks_data: List[Dict]) -> int:
        """
        批量索引文档分块

        Args:
            chunks_data: 分块数据列表
                [
                  {
                    'chunk_id': str,
                    'doc_id': str,
                    'content': str
                  },
                  ...
                ]

        Returns:
            成功索引数量
        """
        actions = [
            {
                "_index": self.chunk_index,
                "_id": chunk["chunk_id"],
                "_source": {
                    "chunk_id": chunk["chunk_id"],
                    "doc_id": chunk["doc_id"],
                    "content": chunk["content"],
                },
            }
            for chunk in chunks_data
        ]

        try:
            client = await self._get_client()
            success, failed = await async_bulk(client, actions)
            return success
        except Exception as e:
            print(f"批量索引chunks失败: {e}")
            return 0

    async def bulk_index_images(self, images_data: List[Dict]) -> int:
        """
        批量索引图片

        Args:
            images_data: 图片数据列表
                [
                  {
                    'img_anchor_id': str,
                    'doc_id': str,
                    'summary': str,
                    'detail_desc': str,
                    'context_text': str,
                    'img_type': str
                  },
                  ...
                ]

        Returns:
            成功索引数量
        """
        actions = [
            {
                "_index": self.image_index,
                "_id": image["img_anchor_id"],
                "_source": {
                    "img_anchor_id": image["img_anchor_id"],
                    "doc_id": image["doc_id"],
                    "summary": image.get("summary", ""),
                    "detail_desc": image.get("detail_desc", ""),
                    "context_text": image.get("context_text", ""),
                    "img_type": image.get("img_type", ""),
                },
            }
            for image in images_data
        ]

        try:
            client = await self._get_client()
            success, failed = await async_bulk(client, actions)
            return success
        except Exception as e:
            print(f"批量索引images失败: {e}")
            return 0

    async def close(self):
        """关闭客户端连接"""
        if self._client:
            await self._client.close()

"""
关键词检索服务 - Elasticsearch
"""

from typing import List, Dict, Optional
from elasticsearch import AsyncElasticsearch
from elasticsearch.helpers import async_bulk
import json


class KeywordSearchService:
    """关键词检索服务"""

    def __init__(self, elasticsearch_url: str):
        self.es_client = AsyncElasticsearch(elasticsearch_url)
        self.chunk_index = "doc_chunks"
        self.image_index = "doc_images"

    async def search_chunks(
        self, query: str, top_k: int = 5, min_score: float = 1.0
    ) -> List[Dict]:
        """
        检索文档分块关键词

        Args:
            query: 查询文本
            top_k: 返回结果数量
            min_score: 最小分数阈值

        Returns:
            检索结果列表
        """
        try:
            response = await self.es_client.search(
                index=self.chunk_index,
                body={
                    "query": {
                        "bool": {
                            "should": [
                                {"match": {"content": {"query": query, "boost": 2.0}}},
                                {
                                    "match_phrase": {
                                        "content": {"query": query, "boost": 3.0}
                                    }
                                },
                                {
                                    "wildcard": {
                                        "content": {"value": f"*{query}*", "boost": 0.5}
                                    }
                                },
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                    "size": top_k,
                    "min_score": min_score,
                },
            )

            results = []
            for hit in response["hits"]["hits"]:
                source = hit["_source"]
                results.append(
                    {
                        "type": "chunk",
                        "content": source.get("content", ""),
                        "score": hit["_score"],
                        "doc_id": source.get("doc_id", ""),
                        "chunk_id": source.get("chunk_id", ""),
                        "source": "keyword",
                    }
                )

            return results

        except Exception as e:
            print(f"Elasticsearch 检索失败: {e}")
            return []

    async def search_images(
        self, query: str, top_k: int = 3, min_score: float = 1.0
    ) -> List[Dict]:
        """
        检索图片关键词

        Args:
            query: 查询文本
            top_k: 返回结果数量
            min_score: 最小分数阈值

        Returns:
            检索结果列表
        """
        try:
            response = await self.es_client.search(
                index=self.image_index,
                body={
                    "query": {
                        "bool": {
                            "should": [
                                {"match": {"summary": {"query": query, "boost": 2.5}}},
                                {
                                    "match": {
                                        "detail_desc": {"query": query, "boost": 1.5}
                                    }
                                },
                                {
                                    "match": {
                                        "context_text": {"query": query, "boost": 1.0}
                                    }
                                },
                                {
                                    "match_phrase": {
                                        "summary": {"query": query, "boost": 3.0}
                                    }
                                },
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                    "size": top_k,
                    "min_score": min_score,
                },
            )

            results = []
            for hit in response["hits"]["hits"]:
                source = hit["_source"]
                content = f"[图片: {source.get('summary', '')}]\n{source.get('detail_desc', '')}\n上下文: {source.get('context_text', '')}"
                results.append(
                    {
                        "type": "image",
                        "content": content,
                        "score": hit["_score"],
                        "doc_id": source.get("doc_id", ""),
                        "img_anchor_id": source.get("img_anchor_id", ""),
                        "source": "keyword",
                    }
                )

            return results

        except Exception as e:
            print(f"Elasticsearch 图片检索失败: {e}")
            return []

    async def search_all(
        self, query: str, top_k: int = 5, min_score: float = 1.0
    ) -> List[Dict]:
        """
        混合关键词检索：文档分块 + 图片

        Args:
            query: 查询文本
            top_k: 返回结果数量
            min_score: 最小分数阈值

        Returns:
            检索结果列表
        """
        chunk_results = await self.search_chunks(query, top_k, min_score)
        image_results = await self.search_images(query, top_k // 2, min_score)

        all_results = chunk_results + image_results
        all_results.sort(key=lambda x: x["score"], reverse=True)

        return all_results[:top_k]

    async def index_chunk(self, chunk_data: Dict) -> bool:
        """
        索引文档分块

        Args:
            chunk_data: 分块数据

        Returns:
            是否成功
        """
        try:
            await self.es_client.index(
                index=self.chunk_index, id=chunk_data["chunk_id"], body=chunk_data
            )
            return True
        except Exception as e:
            print(f"索引分块失败: {e}")
            return False

    async def index_image(self, image_data: Dict) -> bool:
        """
        索引图片

        Args:
            image_data: 图片数据

        Returns:
            是否成功
        """
        try:
            await self.es_client.index(
                index=self.image_index, id=image_data["img_anchor_id"], body=image_data
            )
            return True
        except Exception as e:
            print(f"索引图片失败: {e}")
            return False

    async def bulk_index_chunks(self, chunks_data: List[Dict]) -> int:
        """
        批量索引文档分块

        Args:
            chunks_data: 分块数据列表

        Returns:
            成功索引数量
        """
        actions = [
            {"_index": self.chunk_index, "_id": chunk["chunk_id"], "_source": chunk}
            for chunk in chunks_data
        ]

        try:
            success, failed = await async_bulk(self.es_client, actions)
            return success
        except Exception as e:
            print(f"批量索引分块失败: {e}")
            return 0

    async def bulk_index_images(self, images_data: List[Dict]) -> int:
        """
        批量索引图片

        Args:
            images_data: 图片数据列表

        Returns:
            成功索引数量
        """
        actions = [
            {
                "_index": self.image_index,
                "_id": image["img_anchor_id"],
                "_source": image,
            }
            for image in images_data
        ]

        try:
            success, failed = await async_bulk(self.es_client, actions)
            return success
        except Exception as e:
            print(f"批量索引图片失败: {e}")
            return 0

    async def delete_chunk(self, chunk_id: str) -> bool:
        """
        删除分块索引

        Args:
            chunk_id: 分块ID

        Returns:
            是否成功
        """
        try:
            await self.es_client.delete(index=self.chunk_index, id=chunk_id)
            return True
        except Exception as e:
            print(f"删除分块索引失败: {e}")
            return False

    async def delete_image(self, img_anchor_id: str) -> bool:
        """
        删除图片索引

        Args:
            img_anchor_id: 图片锚点ID

        Returns:
            是否成功
        """
        try:
            await self.es_client.delete(index=self.image_index, id=img_anchor_id)
            return True
        except Exception as e:
            print(f"删除图片索引失败: {e}")
            return False

    async def close(self):
        """关闭客户端连接"""
        await self.es_client.close()

"""
Elasticsearch 客户端模块

提供关键词全文检索功能，支持文档块的检索
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from elasticsearch import AsyncElasticsearch

from .config import ES_CONFIG, ES_CHUNK_INDEX


@dataclass
class ChunkSearchResult:
    """文档块关键词检索结果

    Attributes:
        chunk_id: 文档块 UUID
        content: 文档块内容
        score: 检索相关度分数
        highlights: 高亮片段列表
    """
    chunk_id: str
    content: str
    score: float
    highlights: Optional[List[str]] = None

    def __repr__(self) -> str:
        return f"ChunkSearchResult(id={self.chunk_id[:20]}..., score={self.score:.4f})"


class ESClient:
    """Elasticsearch 关键词检索客户端

    提供基于关键词的全文检索功能，支持文档块的检索和高亮显示。

    Attributes:
        es_url: Elasticsearch 服务地址
        chunk_index: 文档块索引名称
        client: AsyncElasticsearch 客户端实例
    """

    def __init__(
        self,
        es_url: Optional[str] = None,
        chunk_index: Optional[str] = None,
    ):
        """初始化 ESClient

        Args:
            es_url: Elasticsearch 地址，默认使用配置
            chunk_index: 文档块索引名称，默认使用配置
        """
        self.es_url = es_url or ES_CONFIG["host"]
        self.chunk_index = chunk_index or ES_CHUNK_INDEX
        self.client: Optional[AsyncElasticsearch] = None

    async def connect(self) -> bool:
        """建立 Elasticsearch 连接

        Returns:
            bool: 连接是否成功
        """
        try:
            self.client = AsyncElasticsearch(self.es_url)
            # 测试连接
            info = await self.client.info()
            print(f"✓ Elasticsearch 连接成功: {info['version']['number']}")
            return True
        except Exception as e:
            print(f"✗ Elasticsearch 连接失败: {e}")
            return False

    async def close(self):
        """关闭 Elasticsearch 连接"""
        if self.client:
            await self.client.close()
            self.client = None

    async def search_chunks(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 1.0,
    ) -> List[ChunkSearchResult]:
        """
        检索文档块关键词

        使用多字段匹配查询，支持：
        - 全文匹配 (match)
        - 短语匹配 (match_phrase)，给予更高权重
        - 高亮显示匹配片段

        Args:
            query: 查询文本
            top_k: 返回结果数量，默认 5
            min_score: 最小分数阈值，默认 1.0

        Returns:
            List[ChunkSearchResult]: 检索结果列表，按分数降序排列
        """
        if not self.client:
            raise RuntimeError("ESClient not connected. Call connect() first.")

        try:
            response = await self.client.search(
                index=self.chunk_index,
                body={
                    "query": {
                        "bool": {
                            "should": [
                                {
                                    "match": {
                                        "content": {
                                            "query": query,
                                            "boost": 2.0,
                                        }
                                    }
                                },
                                {
                                    "match_phrase": {
                                        "content": {
                                            "query": query,
                                            "boost": 3.0,
                                        }
                                    }
                                },
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                    "size": top_k,
                    "min_score": min_score,
                    "highlight": {
                        "fields": {
                            "content": {
                                "fragment_size": 200,
                                "number_of_fragments": 2,
                            }
                        }
                    },
                },
            )

            # 解析结果
            results = []
            for hit in response["hits"]["hits"]:
                source = hit["_source"]
                chunk_id = source.get("chunk_id", "")
                content = source.get("content", "")
                score = hit["_score"]

                # 提取高亮片段
                highlights = None
                if "highlight" in hit:
                    highlights = hit["highlight"].get("content", [])

                result = ChunkSearchResult(
                    chunk_id=chunk_id,
                    content=content,
                    score=score,
                    highlights=highlights,
                )
                results.append(result)

            return results

        except Exception as e:
            print(f"Elasticsearch 检索失败: {e}")
            return []

    async def index_chunk(self, chunk_data: Dict[str, Any]) -> bool:
        """
        索引单个文档块

        Args:
            chunk_data: 文档块数据，需包含 chunk_id 和 content

        Returns:
            bool: 是否成功
        """
        if not self.client:
            raise RuntimeError("ESClient not connected. Call connect() first.")

        try:
            await self.client.index(
                index=self.chunk_index,
                id=chunk_data["chunk_id"],
                body=chunk_data,
            )
            return True
        except Exception as e:
            print(f"索引文档块失败: {e}")
            return False

    async def bulk_index_chunks(self, chunks_data: List[Dict[str, Any]]) -> int:
        """
        批量索引文档块

        Args:
            chunks_data: 文档块数据列表

        Returns:
            int: 成功索引的数量
        """
        if not self.client:
            raise RuntimeError("ESClient not connected. Call connect() first.")

        from elasticsearch.helpers import async_bulk

        actions = [
            {
                "_index": self.chunk_index,
                "_id": chunk["chunk_id"],
                "_source": chunk,
            }
            for chunk in chunks_data
        ]

        try:
            success, failed = await async_bulk(self.client, actions)
            return success
        except Exception as e:
            print(f"批量索引文档块失败: {e}")
            return 0

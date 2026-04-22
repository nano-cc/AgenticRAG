"""
Embedding向量生成服务
"""

import json
import time
import urllib.request
import urllib.error
from typing import List, Optional


class EmbeddingService:
    """
    Embedding向量生成服务

    职责：
    1. 调用OpenAI API生成文本向量
    2. 支持单文本和批量文本
    3. 自动重试机制
    """

    def __init__(self, config):
        self.config = config
        self.api_key = config.OPENAI_API_KEY
        self.api_base = config.OPENAI_API_BASE
        self.model = config.EMBEDDING_MODEL
        self.dimension = config.EMBEDDING_DIMENSION
        self.batch_size = config.EMBEDDING_BATCH_SIZE
        self.timeout = config.EMBEDDING_TIMEOUT
        self.max_retries = 3

    async def get_embedding(self, text: str) -> Optional[List[float]]:
        """
        生成单个文本的嵌入向量

        Args:
            text: 文本内容

        Returns:
            长度为EMBEDDING_DIMENSION的向量，失败返回None
        """
        for attempt in range(1, self.max_retries + 1):
            try:
                result = await self._call_embedding_api([text])
                if result and len(result) > 0:
                    return result[0]
                return None
            except Exception as e:
                if attempt < self.max_retries:
                    time.sleep(attempt * 1)
                else:
                    print(f"Embedding生成失败: {e}")
                    return None

    async def get_embeddings_batch(
        self, texts: List[str]
    ) -> List[Optional[List[float]]]:
        """
        批量生成嵌入向量

        Args:
            texts: 文本列表

        Returns:
            向量列表，每个向量长度为EMBEDDING_DIMENSION
            失败的位置为None
        """
        all_embeddings = []

        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]

            try:
                embeddings = await self._call_embedding_api(batch)
                all_embeddings.extend(embeddings)
            except Exception as e:
                print(f"批量Embedding生成失败: {e}")
                all_embeddings.extend([None] * len(batch))

        return all_embeddings

    async def _call_embedding_api(
        self, texts: List[str]
    ) -> List[Optional[List[float]]]:
        """
        调用Embedding API

        Args:
            texts: 文本列表

        Returns:
            向量列表
        """
        url = f"{self.api_base}/embeddings"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "input": texts,
        }

        data = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(url, data=data, headers=headers, method="POST")

        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
            embeddings = [item["embedding"] for item in result["data"]]
            return embeddings

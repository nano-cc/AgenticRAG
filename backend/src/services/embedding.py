"""
嵌入向量生成服务
"""

from typing import List, Optional
import openai


class EmbeddingService:
    """嵌入向量生成服务"""

    def __init__(
        self,
        api_key: str,
        api_base: Optional[str] = None,
        model: str = "text-embedding-3-small",
    ):
        self.api_key = api_key
        self.api_base = api_base
        self.model = model

        if api_base:
            openai.api_base = api_base
        openai.api_key = api_key

    async def get_embedding(self, text: str) -> List[float]:
        """
        生成单个文本的嵌入向量

        Args:
            text: 文本内容

        Returns:
            嵌入向量
        """
        try:
            response = await openai.Embedding.acreate(model=self.model, input=text)
            return response["data"][0]["embedding"]
        except Exception as e:
            print(f"生成嵌入向量失败: {e}")
            return []

    async def get_embeddings_batch(
        self, texts: List[str], batch_size: int = 20
    ) -> List[List[float]]:
        """
        批量生成嵌入向量

        Args:
            texts: 文本列表
            batch_size: 批次大小

        Returns:
            嵌入向量列表
        """
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]

            try:
                response = await openai.Embedding.acreate(model=self.model, input=batch)
                embeddings = [item["embedding"] for item in response["data"]]
                all_embeddings.extend(embeddings)
            except Exception as e:
                print(f"批量生成嵌入向量失败: {e}")
                all_embeddings.extend([[] for _ in batch])

        return all_embeddings

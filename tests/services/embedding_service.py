import os
import urllib.request
import json
import time
from typing import List, Optional

from tests.entity.image_save import ImageSave


class EmbeddingService:
    """
    Embedding 服务类
    
    功能:
    1. 批量文本 embedding
    2. ImageSave 对象 embedding（处理 summary 和 detail_desc）
    
    配置从环境变量读取:
    - EMBEDDING_MODEL: embedding 模型名称
    - EMBEDDING_DIMENSION: embedding 维度
    - EMBEDDING_BATCH_SIZE: 批量处理大小
    - EMBEDDING_MAX_RETRIES: 最大重试次数
    - EMBEDDING_RETRY_DELAY: 重试延迟（秒）
    - OPENAI_API_KEY: API 密钥
    - OPENAI_API_BASE: API 基础 URL
    """
    
    def __init__(self):
        """从环境变量加载配置"""
        self.embedding_model = os.getenv(
            "EMBEDDING_MODEL", "doubao-embedding-vision-251215"
        )
        self.embedding_dimension = int(
            os.getenv("EMBEDDING_DIMENSION", "1024")
        )
        self.embedding_batch_size = int(
            os.getenv("EMBEDDING_BATCH_SIZE", "20")
        )
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.openai_api_base = os.getenv(
            "OPENAI_API_BASE",
            "https://ark.cn-beijing.volces.com/api/v3/embeddings/multimodal"
        )
        
        # 重试配置
        self.max_retries = int(os.getenv("EMBEDDING_MAX_RETRIES", "3"))
        self.retry_delay = float(os.getenv("EMBEDDING_RETRY_DELAY", "1.0"))
    
    def _log(self, message: str, level: str = "INFO"):
        """打印日志"""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{level}] {message}")
    
    def _call_embedding_api(self, texts: List[str]) -> List[List[float]]:
        """
        调用 embedding API（内部方法，支持重试）
        
        Args:
            texts: 文本列表
            
        Returns:
            embedding 向量列表
            
        Raises:
            Exception: API 调用失败
        """
        last_error = None
        
        for attempt in range(1, self.max_retries + 1):
            try:
                headers = {
                    "Authorization": f"Bearer {self.openai_api_key}",
                    "Content-Type": "application/json",
                }
                
                # 构建 multimodal 格式的 input
                input_data = [
                    {"type": "text", "text": text if text else "ERROR"}
                    for text in texts
                ]
                
                payload = {
                    "model": self.embedding_model,
                    "input": input_data
                }
                
                data = json.dumps(payload).encode("utf-8")
                
                request = urllib.request.Request(
                    self.openai_api_base,
                    data=data,
                    headers=headers,
                    method="POST"
                )
                
                with urllib.request.urlopen(request, timeout=60) as response:
                    result = json.loads(response.read().decode("utf-8"))
                    
                    # 解析响应（兼容豆包和 OpenAI 格式）
                    embeddings = self._parse_embedding_response(result, texts)
                    return embeddings
                    
            except Exception as e:
                last_error = e
                self._log(f"Embedding API 调用失败 (尝试 {attempt}/{self.max_retries}): {e}", "WARNING")
                if attempt < self.max_retries:
                    wait_time = self.retry_delay * attempt
                    self._log(f"等待 {wait_time}s 后重试...", "INFO")
                    time.sleep(wait_time)
        
        # 所有重试失败
        self._log(f"Embedding API 调用失败，已达到最大重试次数：{last_error}", "ERROR")
        raise last_error
    
    def _parse_embedding_response(self, result: dict, texts: List[str]) -> List[List[float]]:
        """
        解析 embedding API 响应
        
        Args:
            result: API 响应 JSON
            texts: 原始文本列表（用于维度检查）
            
        Returns:
            embedding 向量列表
            
        Raises:
            ValueError: 无法解析响应
        """
        # 豆包格式：{"data": {"embedding": [[...]]}}
        if "data" in result and isinstance(result["data"], dict):
            if "embedding" in result["data"]:
                embeddings = result["data"]["embedding"]
                if isinstance(embeddings, list) and len(embeddings) == len(texts):
                    return embeddings
                # 单个 embedding，复制多份
                return [embeddings] * len(texts)
        
        # OpenAI 格式：{"data": [{"embedding": [...]}, ...]}
        if "data" in result and isinstance(result["data"], list):
            return [item["embedding"] for item in result["data"]]
        
        raise ValueError(f"无法解析 embedding 响应：{list(result.keys())}")
    
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """
        批量文本 embedding
        
        Args:
            texts: 文本列表
            
        Returns:
            embedding 向量列表
        """
        if not texts:
            return []
        
        self._log(f"开始批量 embedding，共 {len(texts)} 条文本", "INFO")
        
        all_embeddings = []
        
        # 分批处理
        batch_size = self.embedding_batch_size
        total_batches = (len(texts) + batch_size - 1) // batch_size
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_num = i // batch_size + 1
            self._log(f"处理批次 {batch_num}/{total_batches}", "DEBUG")
            
            batch_embeddings = self._call_embedding_api(batch)
            all_embeddings.extend(batch_embeddings)
        
        self._log(f"✓ Embedding 完成，共 {len(all_embeddings)} 条", "SUCCESS")
        return all_embeddings
    
    def embed_image_save(self, image: ImageSave) -> ImageSave:
        """
        对 ImageSave 对象的 summary 和 detail_desc 进行 embedding
        
        Args:
            image: ImageSave 对象
            
        Returns:
            填充了 summary_vec 和 detail_vec 的 ImageSave 对象
        """
        self._log(f"处理图片：{image.img_anchor_id[:50]}...", "INFO")
        
        # 准备文本（处理 None 值）
        summary = image.summary if image.summary else ""
        detail = image.detail_desc if image.detail_desc else ""
        
        # 批量调用 embedding
        texts = [summary, detail]
        embeddings = self._call_embedding_api(texts)
        
        # 填充向量
        image.summary_vec = embeddings[0]
        image.detail_vec = embeddings[1]
        
        self._log(f"✓ 完成：{image.img_anchor_id[:50]}...", "SUCCESS")
        return image
    
    def embed_image_saves(self, images: List[ImageSave]) -> List[ImageSave]:
        """
        批量处理 ImageSave 对象的 embedding
        
        Args:
            images: ImageSave 对象列表
            
        Returns:
            填充了 embedding 向量的 ImageSave 对象列表
        """
        if not images:
            return []
        
        self._log(f"开始批量处理 ImageSave，共 {len(images)} 个", "INFO")
        
        # 收集所有需要 embedding 的文本
        summaries = []
        details = []
        
        for img in images:
            summaries.append(img.summary if img.summary else "")
            details.append(img.detail_desc if img.detail_desc else "")
        
        # 批量调用 embedding
        self._log(f"调用 embedding API: summary ({len(summaries)}条), detail ({len(details)}条)", "INFO")
        summary_embeddings = self.embed_texts(summaries)
        detail_embeddings = self.embed_texts(details)
        
        # 填充向量到对应对象
        for i, img in enumerate(images):
            img.summary_vec = summary_embeddings[i]
            img.detail_vec = detail_embeddings[i]
        
        self._log(f"✓ ImageSave 批量 embedding 完成", "SUCCESS")
        return images

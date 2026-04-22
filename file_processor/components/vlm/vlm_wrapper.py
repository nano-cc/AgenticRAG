"""
VLM (Vision Language Model) 封装
基于现有的 vlm_processor.py
"""

import json
import base64
import time
import os
import urllib.request
import urllib.error
from typing import Dict, List, Optional


class VLMWrapper:
    """
    VLM处理封装

    支持直接处理图片和带上下文处理图片
    """

    def __init__(self, config):
        self.config = config
        self.model = config.VLM_MODEL
        self.api_key = config.OPENAI_API_KEY
        self.api_base = config.OPENAI_API_BASE
        self.timeout = config.VLM_TIMEOUT
        self.max_retries = config.VLM_MAX_RETRIES

    async def process_image_direct(self, image_path: str) -> Optional[Dict]:
        """
        直接处理图片（无上下文）

        Args:
            image_path: 图片文件路径

        Returns:
            {
                'summary': str,
                'detail_desc': str,
                'img_type': str
            }
        """
        prompt = """请详细描述这张图片的内容，请按以下格式返回 JSON：

{
    "summary": "一句话概述图片内容",
    "detail_desc": "详细描述图片，包括图表类型、关键数据、主要结论等",
    "img_type": "图片类型（table/chart/photo/diagram/flowchart 之一）"
}

只返回 JSON，不要其他说明文字。"""

        img_b64 = self._encode_image(image_path)
        result = await self._call_vlm(prompt, img_b64)

        return result

    async def process_image_with_context(
        self, image_path: str, context: str
    ) -> Optional[Dict]:
        """
        带上下文处理图片

        Args:
            image_path: 图片文件路径
            context: 图片上下文

        Returns:
            {
                'summary': str,
                'detail_desc': str,
                'img_type': str
            }
        """
        max_context_chars = self.config.IMAGE_CONTEXT_CHARS
        if len(context) > max_context_chars:
            context = context[:max_context_chars] + "..."

        prompt = f"""请结合以下文档上下文，详细描述这张图片。请按以下格式返回 JSON：

文档上下文：
{context}

请按以下格式返回描述：
{{
    "summary": "一句话概述图片内容",
    "detail_desc": "详细描述图片，结合上下文解释图片的含义和作用",
    "img_type": "图片类型（table/chart/photo/diagram/flowchart 之一）"
}}

只返回 JSON，不要其他说明文字。"""

        img_b64 = self._encode_image(image_path)
        result = await self._call_vlm(prompt, img_b64)

        return result

    async def process_batch(self, images: List[Dict]) -> List[Optional[Dict]]:
        """
        批量处理图片

        Args:
            images: [{'path': str, 'context': str|None}, ...]

        Returns:
            处理结果列表，失败的位置为None
        """
        results = []

        for img_info in images:
            path = img_info["path"]
            context = img_info.get("context")

            try:
                if context:
                    result = await self.process_image_with_context(path, context)
                else:
                    result = await self.process_image_direct(path)
                results.append(result)
            except Exception as e:
                print(f"VLM处理失败 {path}: {e}")
                results.append(None)

        return results

    def _encode_image(self, image_path: str) -> str:
        """编码图片为base64"""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    async def _call_vlm(self, prompt: str, image_base64: str) -> Optional[Dict]:
        """调用VLM API"""
        for attempt in range(1, self.max_retries + 1):
            try:
                url = f"{self.api_base}/chat/completions"

                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                }

                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_base64}"
                                },
                            },
                        ],
                    }
                ]

                payload = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": 0.7,
                    "max_tokens": 500,
                }

                data = json.dumps(payload).encode("utf-8")

                request = urllib.request.Request(
                    url, data=data, headers=headers, method="POST"
                )

                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    result = json.loads(response.read().decode("utf-8"))
                    content = result["choices"][0]["message"]["content"]
                    return self._clean_and_load_json(content)

            except Exception as e:
                if attempt < self.max_retries:
                    time.sleep(attempt * 1)
                else:
                    print(f"VLM调用失败: {e}")
                    return None

    def _clean_and_load_json(self, raw_response: str) -> Dict:
        """清理并加载JSON"""
        clean_str = (
            raw_response.strip().replace("```json", "").replace("```", "").strip()
        )
        try:
            return json.loads(clean_str)
        except:
            return {
                "summary": "无法解析",
                "detail_desc": raw_response[:500],
                "img_type": "unknown",
            }

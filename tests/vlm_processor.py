import json
import base64
import time
import sys
import os
from typing import Dict, List, Optional
import urllib.request
import urllib.error


class VLMProcessor:
    def __init__(self):
        # 从.env 读取配置
        self.load_config()

    def load_config(self):
        """从.env 文件加载配置"""
        env_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/.env"

        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ[key] = value

        # 读取配置
        self.model = os.getenv("FAST_MODEL", "doubao-seed-1-8-251228")
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.openai_api_base = os.getenv(
            "OPENAI_API_BASE", "https://ark.cn-beijing.volces.com/api/v3"
        )

        self.log(f"FAST_MODEL: {self.model}", "INFO")
        self.log(f"API_BASE: {self.openai_api_base}", "INFO")

    def log(self, message: str, level: str = "INFO"):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{level}] {message}")
        sys.stdout.flush()

    def encode_image(self, image_path: str) -> str:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    def call_vlm(self, prompt: str, image_base64: str, timeout: int = 90) -> str:
        """调用多模态 LLM"""
        max_retries = 5
        base_delay = 1  # 基础延迟 30s

        for attempt in range(1, max_retries + 1):
            try:
                self.log(
                    f"Calling VLM (Attempt {attempt}/{max_retries}) with prompt length: {len(prompt)} chars", "DEBUG")

                url = f"{self.openai_api_base}/chat/completions"

                headers = {
                    "Authorization": f"Bearer {self.openai_api_key}",
                    "Content-Type": "application/json",
                }

                messages = [{"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"},
                    },
                ]}]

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

                with urllib.request.urlopen(request, timeout=timeout) as response:
                    result = json.loads(response.read().decode("utf-8"))
                    content = result["choices"][0]["message"]["content"]
                    self.log(
                        f"VLM response received, length: {len(content)} chars", "DEBUG")
                    return self.clean_and_load(content)

            except Exception as e:
                self.log(f"第 {attempt} 次调用失败：{e}", "WARNING")
                if attempt < max_retries:
                    wait_time = attempt * base_delay
                    self.log(f"等待 {wait_time} 秒后进行下一次重试...", "INFO")
                    time.sleep(wait_time)
                else:
                    self.log(f"已达到最大重试次数 ({max_retries})，放弃调用。", "ERROR")
                    raise e

    def clean_and_load(self, raw_response: str):
        # 去除可能存在的 markdown 标签
        clean_str = raw_response.strip().replace(
            "```json", "").replace("```", "").strip()
        return json.loads(clean_str)

    def process_image_direct(self, img_info: Dict) -> Dict:
        self.log(
            f"Processing DIRECT mode for image: {img_info['img_anchor_id'][:50]}",
            "INFO",
        )

        prompt = """请详细描述这张图片的内容，请按以下格式返回 JSON：

{
    "summary": "一句话概述图片内容",
    "detail_desc": "详细描述图片，包括图表类型、关键数据、主要结论等",
    "img_type": "图片类型（table/chart/photo/diagram/flowchart 之一）"
}

只返回 JSON，不要其他说明文字。"""

        img_b64 = self.encode_image(img_info["img_full_path"])
        start_time = time.time()

        try:
            result = self.call_vlm(prompt, img_b64)
            elapsed = time.time() - start_time

            self.log(
                f"Direct processing success, time: {elapsed:.2f}s", "SUCCESS")
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            self.log(f"Direct processing failed after retries: {e}", "ERROR")
            return {
                "summary": None,
                "detail_desc": None,
                "img_type": None,
                "processing_time": elapsed,
                "success": False,
                "error": str(e),
            }

    def process_image_with_context(
        self, img_info: Dict, max_context_chars: int = 2000
    ) -> Dict:
        self.log(
            f"Processing CONTEXT mode for image: {img_info['img_anchor_id'][:50]}",
            "INFO",
        )

        context = img_info.get("context", "")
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

        img_b64 = self.encode_image(img_info["img_full_path"])
        start_time = time.time()

        try:
            result = self.call_vlm(prompt, img_b64)
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            self.log(f"Context processing failed after retries: {e}", "ERROR")
            return {
                "summary": None,
                "detail_desc": None,
                "img_type": None,
                "processing_time": elapsed,
                "success": False,
                "error": str(e),
            }

    def _parse_vlm_response(self, response: str) -> Dict:
        import re
        # 改进的正则，尝试抓取最外层的 JSON 大括号
        json_pattern = r"\{.*\}"
        match = re.search(json_pattern, response, re.DOTALL)

        if match:
            try:
                return json.loads(match.group())
            except:
                pass

        return {
            "summary": response[:200],
            "detail_desc": response,
            "img_type": "unknown",
        }

    def process_batch(
        self, images: List[Dict], mode: str = "direct"
    ) -> List[Dict]:
        results = []
        self.log(
            f"Starting batch processing: mode={mode}, total_images={len(images)}", "INFO")

        for i, img_info in enumerate(images):
            self.log(
                f"[{i + 1}/{len(images)}] Processing: {img_info['img_anchor_id'][:50]}", "INFO")

            if mode == "direct":
                result = self.process_image_direct(img_info)
            else:
                result = self.process_image_with_context(img_info)

            results.append({**img_info, "vlm_result": result, "mode": mode})

        return results


def main():
    input_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/extracted_images.json"
    output_direct = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_direct_results.json"
    output_context = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json"

    processor = VLMProcessor()
    processor.log("=" * 60, "INFO")
    processor.log(
        "VLM Processing Started with Auto-Retry (Max 5 attempts)", "INFO")
    processor.log("=" * 60, "INFO")

    try:
        with open(input_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        images = data["images"]
        processor.log(f"Loaded {len(images)} images for processing", "INFO")
    except Exception as e:
        processor.log(f"Failed to load images: {e}", "ERROR")
        return

    # 初始化结果变量以防报错
    direct_results = []
    context_results = []

    # Process CONTEXT mode (按你代码逻辑先跑这个)
    try:
        context_results = processor.process_batch(images, mode="context")
        print(context_results)
        with open(output_context, "w", encoding="utf-8") as f:
            json.dump(context_results, f, ensure_ascii=False, indent=2)
        processor.log(
            f"✓ Context results saved to {output_context}", "SUCCESS")
    except Exception as e:
        processor.log(f"✗ Context processing fatal error: {e}", "ERROR")

    # Final summary
    processor.log("\n" + "=" * 60, "INFO")
    processor.log("Processing Summary", "INFO")
    processor.log("=" * 60, "INFO")

    context_success = sum(
        1 for r in context_results if r["vlm_result"]["success"])
    processor.log(
        f"CONTEXT mode: {context_success}/{len(images)} successful", "INFO")
    processor.log("Processing completed!", "SUCCESS")


if __name__ == "__main__":
    main()

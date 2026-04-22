import json
import base64
import time
import sys
import urllib.request
from typing import Dict, List


class VLMRetryProcessor:
    def __init__(
        self,
        ollama_url: str = "http://127.0.0.1:11434/api/chat",
        model: str = "qwen3.5:4b",
    ):
        self.ollama_url = ollama_url
        self.model = model

    def log(self, message: str, level: str = "INFO"):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{level}] {message}")
        sys.stdout.flush()

    def encode_image(self, image_path: str) -> str:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    def call_vlm(self, prompt: str, image_base64: str, timeout: int = 120) -> str:
        try:
            import json

            self.log(f"Calling VLM with timeout={timeout}s", "DEBUG")

            payload = json.dumps(
                {
                    "model": self.model,
                    "messages": [
                        {"role": "user", "content": prompt, "images": [image_base64]}
                    ],
                    "stream": False,
                }
            ).encode("utf-8")

            request = urllib.request.Request(
                self.ollama_url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urllib.request.urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
                content = result["message"]["content"]
                self.log(
                    f"VLM response received, length: {len(content)} chars", "DEBUG"
                )
                return content
        except Exception as e:
            self.log(f"VLM调用失败: {e}", "ERROR")
            raise

    def _parse_vlm_response(self, response: str) -> Dict:
        import re

        json_pattern = r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}"
        matches = re.findall(json_pattern, response)

        if matches:
            try:
                return json.loads(matches[-1])
            except:
                pass

        return {
            "summary": response[:200],
            "detail_desc": response,
            "img_type": "unknown",
        }

    def retry_direct(self, img_info: Dict) -> Dict:
        self.log(f"Retrying DIRECT mode for: {img_info['img_anchor_id'][:50]}", "INFO")

        prompt = """请详细描述这张图片的内容，请按以下格式返回JSON：

{
    "summary": "一句话概述图片内容",
    "detail_desc": "详细描述图片，包括图表类型、关键数据、主要结论等",
    "img_type": "图片类型（table/chart/photo/diagram/flowchart之一）"
}

只返回JSON，不要其他说明文字。"""

        img_b64 = self.encode_image(img_info["img_full_path"])
        start_time = time.time()

        try:
            # 尝试3次，每次增加超时时间
            for attempt, timeout in enumerate([90, 120, 150], 1):
                try:
                    result = self.call_vlm(prompt, img_b64, timeout=timeout)
                    elapsed = time.time() - start_time

                    result_json = self._parse_vlm_response(result)
                    result_json["processing_time"] = elapsed
                    result_json["success"] = True
                    result_json["attempts"] = attempt

                    self.log(
                        f"✓ Direct retry success (attempt {attempt}), time: {elapsed:.2f}s",
                        "SUCCESS",
                    )
                    return result_json
                except Exception as e:
                    if attempt < 3:
                        self.log(f"  Attempt {attempt} failed, retrying...", "WARNING")
                        time.sleep(2)
                    else:
                        raise

            elapsed = time.time() - start_time
            return {
                "summary": None,
                "detail_desc": None,
                "img_type": None,
                "processing_time": elapsed,
                "success": False,
                "attempts": 3,
                "error": str(e),
            }
        except Exception as e:
            elapsed = time.time() - start_time
            self.log(f"✗ Direct retry failed: {e}", "ERROR")
            return {
                "summary": None,
                "detail_desc": None,
                "img_type": None,
                "processing_time": elapsed,
                "success": False,
                "attempts": 3,
                "error": str(e),
            }

    def retry_context(self, img_info: Dict) -> Dict:
        self.log(f"Retrying CONTEXT mode for: {img_info['img_anchor_id'][:50]}", "INFO")

        context = img_info["context"]
        if len(context) > 2000:
            context = context[:2000] + "..."

        prompt = f"""请结合以下文档上下文，详细描述这张图片。请按以下格式返回JSON：

文档上下文：
{context}

请按以下格式返回描述：
{{
    "summary": "一句话概述图片内容",
    "detail_desc": "详细描述图片，结合上下文解释图片的含义和作用",
    "img_type": "图片类型（table/chart/photo/diagram/flowchart之一）"
}}

只返回JSON，不要其他说明文字。"""

        img_b64 = self.encode_image(img_info["img_full_path"])
        start_time = time.time()

        try:
            for attempt, timeout in enumerate([90, 120, 150], 1):
                try:
                    result = self.call_vlm(prompt, img_b64, timeout=timeout)
                    elapsed = time.time() - start_time

                    result_json = self._parse_vlm_response(result)
                    result_json["processing_time"] = elapsed
                    result_json["success"] = True
                    result_json["attempts"] = attempt

                    self.log(
                        f"✓ Context retry success (attempt {attempt}), time: {elapsed:.2f}s",
                        "SUCCESS",
                    )
                    return result_json
                except Exception as e:
                    if attempt < 3:
                        self.log(f"  Attempt {attempt} failed, retrying...", "WARNING")
                        time.sleep(2)
                    else:
                        raise

            elapsed = time.time() - start_time
            return {
                "summary": None,
                "detail_desc": None,
                "img_type": None,
                "processing_time": elapsed,
                "success": False,
                "attempts": 3,
                "error": str(e),
            }
        except Exception as e:
            elapsed = time.time() - start_time
            self.log(f"✗ Context retry failed: {e}", "ERROR")
            return {
                "summary": None,
                "detail_desc": None,
                "img_type": None,
                "processing_time": elapsed,
                "success": False,
                "attempts": 3,
                "error": str(e),
            }

    def merge_results(
        self, original_results: List[Dict], retry_results: List[Dict]
    ) -> List[Dict]:
        """合并重试结果到原结果中"""
        updated_results = []

        for orig_img in original_results:
            img_id = orig_img["img_anchor_id"]

            # 查找是否有重试成功的
            retry_img = None
            for retry_item in retry_results:
                if (
                    retry_item["img_anchor_id"] == img_id
                    and retry_item["vlm_result"]["success"]
                ):
                    retry_img = retry_item
                    break

            if retry_img:
                # 使用重试结果
                updated_results.append(retry_img)
                self.log(f"Updated result for: {img_id[:50]}...", "SUCCESS")
            else:
                # 保持原结果
                updated_results.append(orig_img)

        return updated_results


def main():
    processor = VLMRetryProcessor()

    processor.log("=" * 80, "INFO")
    processor.log("VLM Retry Processing Started", "INFO")
    processor.log("=" * 80, "INFO")

    # 加载失败图片
    processor.log("Loading failed images...", "INFO")
    with open(
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/failed_images.json", "r"
    ) as f:
        failed_data = json.load(f)

    direct_failed = failed_data["direct_failed"]
    context_failed = failed_data["context_failed"]

    processor.log(
        f"Direct failed: {len(direct_failed)}, Context failed: {len(context_failed)}",
        "INFO",
    )

    # 重试 DIRECT 模式
    if direct_failed:
        processor.log("\n" + "=" * 80, "INFO")
        processor.log("Retrying DIRECT mode failed images", "INFO")
        processor.log("=" * 80, "INFO")

        direct_retry_results = []
        for img_info in direct_failed:
            result = processor.retry_direct(img_info)
            direct_retry_results.append(
                {**img_info, "vlm_result": result, "mode": "direct"}
            )
            time.sleep(2)

        # 合并结果
        with open(
            "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_direct_results.json",
            "r",
        ) as f:
            original_direct = json.load(f)

        updated_direct = processor.merge_results(original_direct, direct_retry_results)

        with open(
            "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_direct_results.json",
            "w",
            encoding="utf-8",
        ) as f:
            json.dump(updated_direct, f, ensure_ascii=False, indent=2)

        processor.log("✓ Direct results updated", "SUCCESS")

    # 重试 CONTEXT 模式
    if context_failed:
        processor.log("\n" + "=" * 80, "INFO")
        processor.log("Retrying CONTEXT mode failed images", "INFO")
        processor.log("=" * 80, "INFO")

        context_retry_results = []
        for img_info in context_failed:
            result = processor.retry_context(img_info)
            context_retry_results.append(
                {**img_info, "vlm_result": result, "mode": "context"}
            )
            time.sleep(2)

        # 合并结果
        with open(
            "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json",
            "r",
        ) as f:
            original_context = json.load(f)

        updated_context = processor.merge_results(
            original_context, context_retry_results
        )

        with open(
            "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json",
            "w",
            encoding="utf-8",
        ) as f:
            json.dump(updated_context, f, ensure_ascii=False, indent=2)

        processor.log("✓ Context results results updated", "SUCCESS")

    # 总结
    processor.log("\n" + "=" * 80, "INFO")
    processor.log("Retry Processing Summary", "INFO")
    processor.log("=" * 80, "INFO")

    with open(
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_direct_results.json",
        "r",
    ) as f:
        final_direct = json.load(f)
    with open(
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json",
        "r",
    ) as f:
        final_context = json.load(f)

    direct_success = sum(1 for img in final_direct if img["vlm_result"]["success"])
    context_success = sum(1 for img in final_context if img["vlm_result"]["success"])

    processor.log(
        f"FINAL DIRECT: {direct_success}/{len(final_direct)} successful", "INFO"
    )
    processor.log(
        f"FINAL CONTEXT: {context_success}/{len(final_context)} successful", "INFO"
    )
    processor.log("Retry processing completed!", "SUCCESS")


if __name__ == "__main__":
    main()

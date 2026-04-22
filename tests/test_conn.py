import httpx
import asyncio
import json


async def stream_chat():
    url = "http://localhost:8000/chat/1ea74e50-8f33-4c18-aad6-e8a6bca3ee1a/stream"

    # 设置较长的超时时间，防止大模型思考太久导致连接断开
    timeout = httpx.Timeout(10.0, read=60.0)

    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            # 使用 stream 方法发起 GET 请求
            async with client.stream("GET", url) as response:
                # 检查状态码
                if response.status_code != 200:
                    print(f"❌ 请求失败，状态码: {response.status_code}")
                    return

                print("--- 已连接，开始接收流式数据 ---")

                # 异步迭代每一行
                async for line in response.aiter_lines():
                    # 过滤掉心跳包或空行
                    if not line or not line.startswith("data: "):
                        continue

                    # 去掉 "data: " 前缀
                    payload = line[len("data: "):].strip()

                    # 检查结束信号
                    if payload == "[DONE]":
                        print("\n--- 任务完成 ---")
                        break

                    try:
                        # 解析 JSON
                        data = json.loads(payload)
                        # 假设后端返回 {"content": "xxx"}
                        content = data.get("content", "")

                        # 打印 token，实现打字机效果
                        print(content, end="", flush=True)

                    except json.JSONDecodeError:
                        # 如果不是标准 JSON，直接输出原始数据
                        print(f"\n[Raw] {payload}")

        except httpx.ConnectError:
            print("❌ 无法连接到服务器，请检查后端是否开启。")
        except Exception as e:
            print(f"\n❌ 发生错误: {type(e).__name__}: {e}")

if __name__ == "__main__":
    asyncio.run(stream_chat())

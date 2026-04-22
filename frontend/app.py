"""
Chainlit 前端 - 支持会话管理和流式聊天

功能:
- 会话管理 (自动创建和保存 session_id)
- 聊天界面 (流式响应)
- 文件上传 (PDF, DOCX, 图片等)
"""

import json
import os
from typing import Optional, Dict, Any
import asyncio

import chainlit as cl
import httpx

# 后端配置
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
SESSIONS_ENDPOINT = f"{BACKEND_URL}/sessions"
DOCUMENTS_ENDPOINT = f"{BACKEND_URL}/documents/upload"
CHAT_ENDPOINT = f"{BACKEND_URL}/chat"


# ==================== 会话管理 ====================

async def get_or_create_session() -> str:
    """
    获取或创建会话

    1. 首先尝试从用户会话中获取 session_id
    2. 如果没有，创建新会话并保存

    Returns:
        session_id: 会话 ID
    """
    # 尝试从用户会话中获取
    session_id = cl.user_session.get("session_id")

    if session_id:
        return session_id

    # 创建新会话
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            SESSIONS_ENDPOINT,
            json={"title": "新会话"},
        )

        if response.status_code == 201:
            data = response.json()
            session_id = data.get("id")

            # 保存到用户会话
            cl.user_session.set("session_id", session_id)

            print(f"创建新会话：{session_id}")
            return session_id
        else:
            print(f"创建会话失败：{response.status_code}")
            # 返回一个临时 ID
            return f"temp_{os.urandom(8).hex()}"


async def clear_session():
    """清除当前会话"""
    cl.user_session.set("session_id", None)
    cl.user_session.set("history", [])


# ==================== 文件上传 ====================

async def upload_document(file) -> Optional[Dict[str, Any]]:
    """上传文档到后端"""
    try:
        # 读取文件内容
        file_content = await file.read()

        async with httpx.AsyncClient(timeout=60.0) as client:
            files = {"file": (file.name, file_content,
                              file.type or "application/octet-stream")}
            response = await client.post(DOCUMENTS_ENDPOINT, files=files)

            if response.status_code == 200:
                return response.json()
    except Exception as e:
        print(f"上传文件失败：{e}")
    return None


# ==================== Chainlit 事件处理 ====================

@cl.on_chat_start
async def on_chat_start():
    """聊天开始时初始化"""
    # 不自动发送欢迎消息，让用户看到欢迎页面
    # 欢迎页面由 chainlit.md 和 config.toml 控制
    pass


@cl.on_message
async def on_message(message: cl.Message):
    """
    处理用户消息和文件上传
    """
    # --- 1. 检查是否有文件附件 (逻辑不动) ---
    if message.elements:
        for file in message.elements:
            upload_msg = cl.Message(content=f"📎 正在上传文件：**{file.name}**...")
            await upload_msg.send()

            result = await upload_document(file)

            if result:
                await upload_msg.update(
                    content=f"✅ 文件 **{file.name}** 上传成功！\n\n文件 ID: {result.get('doc_id', 'N/A')}"
                )
            else:
                await upload_msg.update(
                    content=f"❌ 文件 **{file.name}** 上传失败，请稍后重试。"
                )
        return

    # --- 2. 获取或创建会话 (逻辑不动) ---
    user_question = message.content.strip()
    if not user_question:
        await cl.Message(content="请输入有效的问题。").send()
        return

    session_id = await get_or_create_session()
    print(f"使用会话 ID: {session_id}")

    progress_msg = cl.Message(content="**思考中...**")
    await progress_msg.send()

    try:
        # --- 3. 获取 task_id (逻辑不动) ---
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                CHAT_ENDPOINT,
                json={
                    "question": user_question,
                    "session_id": session_id,
                },
            )

            if response.status_code != 200:
                await progress_msg.remove()
                await cl.Message(content=f"❌ 请求失败：{response.status_code}").send()
                return

            task_data = response.json()
            task_id = task_data['task_id']
            print(f"创建任务：{task_id}")

        # --- 4. 修改后的流式接口请求逻辑 ---
        print(f"[DEBUG] 开始请求流式接口：{CHAT_ENDPOINT}/{task_id}/stream")

        # 增加 read 超时配置，防止大模型生成长文本时连接断开
        timeout_config = httpx.Timeout(30.0, read=120.0)

        async with httpx.AsyncClient(timeout=timeout_config) as client:
            # 关键修改：使用 stream() 而不是 await get()
            async with client.stream("GET", f"{CHAT_ENDPOINT}/{task_id}/stream") as response:
                print(f"[DEBUG] 响应状态码：{response}")

                if response.status_code != 200:
                    await progress_msg.remove()
                    await cl.Message(content=f"❌ 流式接口异常：{response.status_code}").send()
                    return

                first_token = True
                token_count = 0

                # 异步迭代响应行
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue

                    try:
                        payload = line[len("data: "):].strip()
                        print(f"payload:{payload}")

                        # 检查结束信号
                        if payload == "[DONE]":
                            print(f"[DEBUG] 收到 [DONE] 信号")
                            break

                        data = json.loads(payload)
                        msg_type = data.get('type')

                        # 处理 token
                        if msg_type == 'token':
                            token = data.get('content', '')
                            token_count += 1

                            if first_token:
                                progress_msg.content = ""  # 清除“思考中...”
                                await progress_msg.update()
                                first_token = False

                            await progress_msg.stream_token(token)

                        # 处理错误
                        elif msg_type == 'error':
                            error_detail = data.get('content', '未知错误')
                            print(f"[DEBUG] 收到后端错误：{error_detail}")
                            await cl.Message(content=f"❌ 错误：{error_detail}").send()
                            break

                        # 处理完成
                        elif msg_type == 'complete':
                            print(f"[DEBUG] 任务完成")
                            break

                    except json.JSONDecodeError as e:
                        print(f"[DEBUG] JSON 解析异常：{e}")
                        continue

            # 最终更新消息状态
            await progress_msg.update()

    except httpx.TimeoutException:
        if progress_msg:
            await progress_msg.remove()
        await cl.Message(content="⏱️ 请求超时，后端响应过慢，请稍后重试。").send()

    except Exception as e:
        if progress_msg:
            await progress_msg.remove()
        await cl.Message(content=f"❌ 发生异常：{str(e)}").send()


@cl.set_chat_profiles
async def set_chat_profiles():
    """设置聊天配置档（可选）"""
    return [
        cl.ChatProfile(
            name="标准模式",
            markdown_description="使用标准模式进行问答。",
        ),
    ]

"""
File Processor 测试脚本
"""

import asyncio
import uuid
from file_processor import FileRouter, settings


async def test_txt_pipeline():
    """测试TXT处理链"""
    print("\n=== 测试TXT处理链 ===")

    router = FileRouter()

    doc_id = uuid.uuid4()
    document_metadata = {
        "file_name": "test.txt",
        "file_hash": "test_hash_123",
        "file_path": "test_hash_123/origin/origintxt",
        "postfix": "txt",
    }

    result = await router.route(
        file_path="/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/full.md",
        file_postfix="md",
        doc_id=doc_id,
        document_metadata=document_metadata,
    )

    print(f"处理结果: {result}")


async def test_markdown_pipeline():
    """测试Markdown处理链"""
    print("\n=== 测试Markdown处理链 ===")

    router = FileRouter()

    doc_id = uuid.uuid4()
    document_metadata = {
        "file_name": "test.md",
        "file_hash": "test_hash_456",
        "file_path": "test_hash_456/origin/originmd",
        "postfix": "md",
    }

    result = await router.route(
        file_path="/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/full.md",
        file_postfix="md",
        doc_id=doc_id,
        document_metadata=document_metadata,
    )

    print(f"处理结果: {result}")


async def test_pdf_pipeline():
    """测试PDF处理链（扫描版，使用MinerU Mock）"""
    print("\n=== 测试PDF处理链 ===")

    router = FileRouter()

    doc_id = uuid.uuid4()
    document_metadata = {
        "file_name": "test.pdf",
        "file_hash": "test_hash_789",
        "file_path": "test_hash_789/origin/originpdf",
        "postfix": "pdf",
    }

    # 使用一个真实存在的PDF文件路径（如果有的话）
    pdf_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/0a01d462-6517-403e-8074-4748614b9214_origin.pdf"

    result = await router.route(
        file_path=pdf_path,
        file_postfix="pdf",
        doc_id=doc_id,
        document_metadata=document_metadata,
    )

    print(f"处理结果: {result}")


async def main():
    """主测试函数"""
    print("File Processor 模块测试")
    print("=" * 50)

    print(f"\n配置信息:")
    print(f"  - Embedding模型: {settings.EMBEDDING_MODEL}")
    print(f"  - Embedding维度: {settings.EMBEDDING_DIMENSION}")
    print(f"  - MinerU Mock目录: {settings.MINERU_MOCK_DIR}")
    print(f"  - MinIO Bucket: {settings.MINIO_BUCKET}")
    print(f"  - 数据库URL: {settings.DATABASE_URL[:50]}...")

    # 取消注释以运行测试（需要数据库连接）
    # await test_txt_pipeline()
    # await test_markdown_pipeline()
    # await test_pdf_pipeline()

    print("\n测试完成！")


if __name__ == "__main__":
    asyncio.run(main())

"""
Elasticsearch 索引初始化脚本
"""

from elasticsearch import AsyncElasticsearch
import asyncio


async def init_indices():
    """初始化Elasticsearch索引"""

    es_client = AsyncElasticsearch("http://elasticsearch:9200")

    # 文档分块索引配置
    chunk_index_mapping = {
        "mappings": {
            "properties": {
                "chunk_id": {"type": "keyword"},
                "doc_id": {"type": "keyword"},
                "parent_id": {"type": "keyword"},
                "content": {
                    "type": "text",
                    "analyzer": "ik_max_word",
                    "search_analyzer": "ik_smart",
                },
                "chunk_level": {"type": "integer"},
            }
        },
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "analysis": {
                "analyzer": {
                    "ik_max_word": {"type": "standard"},
                    "ik_smart": {"type": "standard"},
                }
            },
        },
    }

    # 图片索引配置
    image_index_mapping = {
        "mappings": {
            "properties": {
                "img_anchor_id": {"type": "keyword"},
                "doc_id": {"type": "keyword"},
                "img_path": {"type": "keyword", "index": False},
                "summary": {"type": "text", "analyzer": "ik_max_word"},
                "detail_desc": {"type": "text", "analyzer": "ik_max_word"},
                "context_text": {"type": "text", "analyzer": "ik_max_word"},
                "img_type": {"type": "keyword"},
            }
        },
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "analysis": {"analyzer": {"ik_max_word": {"type": "standard"}}},
        },
    }

    try:
        # 创建文档分块索引
        if not await es_client.indices.exists(index="doc_chunks"):
            await es_client.indices.create(index="doc_chunks", body=chunk_index_mapping)
            print("成功创建 doc_chunks 索引")
        else:
            print("doc_chunks 索引已存在")

        # 创建图片索引
        if not await es_client.indices.exists(index="doc_images"):
            await es_client.indices.create(index="doc_images", body=image_index_mapping)
            print("成功创建 doc_images 索引")
        else:
            print("doc_images 索引已存在")

        await es_client.close()
        print("索引初始化完成")

    except Exception as e:
        print(f"索引初始化失败: {e}")
        await es_client.close()


if __name__ == "__main__":
    asyncio.run(init_indices())

import json
import uuid
import psycopg2
from elasticsearch import Elasticsearch
from typing import List, Dict


class DatabaseImporter:
    def __init__(self, json_path: str, db_config: Dict, es_config: Dict):
        self.json_path = json_path
        self.db_config = db_config
        self.es_config = es_config
        self.chunks = []
        self.db_conn = None
        self.es_client = None

    def load_chunks(self):
        with open(self.json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            self.chunks = data["chunks"]
        print(f"Loaded {len(self.chunks)} chunks from {self.json_path}")

    def connect_postgresql(self):
        try:
            self.db_conn = psycopg2.connect(**self.db_config)
            print(f"Connected to PostgreSQL database: {self.db_config['dbname']}")
        except Exception as e:
            print(f"Error connecting to PostgreSQL: {e}")
            raise

    def connect_elasticsearch(self):
        try:
            self.es_client = Elasticsearch(self.es_config["host"])
            if self.es_client.ping():
                print(f"Connected to Elasticsearch: {self.es_config['host']}")
            else:
                raise Exception("Could not connect to Elasticsearch")
        except Exception as e:
            print(f"Error connecting to Elasticsearch: {e}")
            raise

    def create_elasticsearch_index(self):
        index_name = self.es_config.get("index_name", "doc_chunks")

        try:
            if self.es_client.indices.exists(index=index_name):
                print(f"Index '{index_name}' already exists")
                return
        except Exception as e:
            print(f"Error checking index existence: {e}")
            try:
                if self.es_client.indices.exists(index=index_name):
                    print(f"Index '{index_name}' already exists")
                    return
            except:
                print(f"Could not verify index existence, attempting to create...")

        index_mapping = {
            "mappings": {
                "properties": {
                    "chunk_id": {"type": "keyword"},
                    "parent_id": {"type": "keyword"},
                    "content": {
                        "type": "text",
                        "analyzer": "standard",
                    },
                    "chunk_level": {"type": "integer"},
                    "embedding": {"type": "dense_vector", "dims": 768},
                    "metadata": {
                        "properties": {
                            "title": {"type": "text"},
                            "start_line": {"type": "integer"},
                            "end_line": {"type": "integer"},
                            "content_length": {"type": "integer"},
                        }
                    },
                    "created_at": {"type": "date"},
                }
            },
            "settings": {"number_of_shards": 1, "number_of_replicas": 0},
        }

        try:
            response = self.es_client.indices.create(
                index=index_name, body=index_mapping
            )
            if response.get("acknowledged"):
                print(f"Created Elasticsearch index: {index_name}")
            else:
                raise Exception(f"Failed to create index: {response}")
        except Exception as e:
            print(f"Error creating Elasticsearch index: {e}")
            raise

    def import_to_postgresql(self):
        cursor = self.db_conn.cursor()

        insert_query = """
            INSERT INTO doc_chunks (chunk_id, parent_id, content, embedding, chunk_level)
            VALUES (%s, %s, %s, %s, %s)
        """

        parent_chunks = [c for c in self.chunks if c["chunk_level"] == 0]
        child_chunks = [c for c in self.chunks if c["chunk_level"] == 1]

        batch_size = 100
        imported = 0

        try:
            for i in range(0, len(parent_chunks), batch_size):
                batch = parent_chunks[i : i + batch_size]
                values = []
                for chunk in batch:
                    embedding = None
                    if chunk.get("embedding"):
                        embedding = str(chunk["embedding"])

                    values.append(
                        (
                            uuid.UUID(chunk["chunk_id"]),
                            None,
                            chunk["content"],
                            embedding,
                            chunk["chunk_level"],
                        )
                    )

                cursor.executemany(insert_query, values)
                self.db_conn.commit()
                imported += len(batch)
                print(f"Imported parent chunks: {imported}/{len(parent_chunks)}")

            for i in range(0, len(child_chunks), batch_size):
                batch = child_chunks[i : i + batch_size]
                values = []
                for chunk in batch:
                    embedding = None
                    if chunk.get("embedding"):
                        embedding = str(chunk["embedding"])

                    parent_uuid = (
                        uuid.UUID(chunk["parent_id"])
                        if chunk.get("parent_id")
                        else None
                    )

                    values.append(
                        (
                            uuid.UUID(chunk["chunk_id"]),
                            parent_uuid,
                            chunk["content"],
                            embedding,
                            chunk["chunk_level"],
                        )
                    )

                cursor.executemany(insert_query, values)
                self.db_conn.commit()
                imported += len(batch)
                print(
                    f"Imported child chunks: {imported - len(parent_chunks)}/{len(child_chunks)}"
                )

            print(f"Successfully imported {len(self.chunks)} chunks to PostgreSQL")

        except Exception as e:
            self.db_conn.rollback()
            print(f"Error importing to PostgreSQL: {e}")
            raise
        finally:
            cursor.close()

    def import_to_elasticsearch(self):
        index_name = self.es_config.get("index_name", "doc_chunks")

        child_chunks = [c for c in self.chunks if c["chunk_level"] == 1]

        batch_size = 100
        imported = 0

        try:
            from elasticsearch.helpers import bulk

            for i in range(0, len(child_chunks), batch_size):
                batch = child_chunks[i : i + batch_size]
                actions = []

                for chunk in batch:
                    doc = {
                        "chunk_id": chunk["chunk_id"],
                        "parent_id": chunk.get("parent_id"),
                        "content": chunk["content"],
                        "chunk_level": chunk["chunk_level"],
                        "embedding": chunk.get("embedding"),
                        "metadata": chunk.get("metadata", {}),
                        "created_at": "now",
                    }

                    actions.append(
                        {"_index": index_name, "_id": chunk["chunk_id"], "_source": doc}
                    )

                success, failed = bulk(self.es_client, actions)

                imported += success
                print(f"Imported to Elasticsearch: {imported}/{len(child_chunks)}")

            print(
                f"Successfully imported {len(child_chunks)} child chunks to Elasticsearch"
            )

        except Exception as e:
            print(f"Error importing to Elasticsearch: {e}")
            raise

    def run(self):
        self.load_chunks()

        self.connect_postgresql()
        self.connect_elasticsearch()

        self.create_elasticsearch_index()

        self.import_to_postgresql()
        self.import_to_elasticsearch()

        print("\n=== Import Summary ===")
        print(f"Total chunks processed: {len(self.chunks)}")
        print(f"Parent chunks: {sum(1 for c in self.chunks if c['chunk_level'] == 0)}")
        print(f"Child chunks: {sum(1 for c in self.chunks if c['chunk_level'] == 1)}")

    def close(self):
        if self.db_conn:
            self.db_conn.close()
        if self.es_client:
            self.es_client.close()


def main():
    json_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/test/doc_chunks.json"

    db_config = {
        "host": "localhost",
        "port": 5432,
        "dbname": "pesticide_test_db",
        "user": "postgres_user",
        "password": "postgres_password_secure_2024",  # 请修改为实际密码
    }

    es_config = {"host": "http://localhost:9200", "index_name": "doc_chunks"}

    importer = DatabaseImporter(
        json_path=json_path, db_config=db_config, es_config=es_config
    )

    try:
        importer.run()
    except Exception as e:
        print(f"Import failed: {e}")
    finally:
        importer.close()


if __name__ == "__main__":
    main()

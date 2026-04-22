import psycopg2
from elasticsearch import Elasticsearch, __version__
import requests


def setup_postgresql_table(db_config):
    conn = psycopg2.connect(**db_config)
    cursor = conn.cursor()

    create_table_query = """
        CREATE EXTENSION IF NOT EXISTS vector;
        
        CREATE TABLE IF NOT EXISTS public.doc_chunks (
            chunk_id uuid DEFAULT DEFAULT uuid_generate_v4() NOT NULL,
            parent_id uuid NULL,
            content text NOT NULL,
            embedding public.vector NULL,
            chunk_level int4 DEFAULT 1 NOT NULL,
            created_at timestamp DEFAULT NOW(),
            CONSTRAINT doc_chunks_chunk_level_check CHECK ((chunk_level = ANY (ARRAY[0, 1]))),
            CONSTRAINT doc_chunks_pkey PRIMARY KEY (chunk_id),
            CONSTRAINT doc_chunks_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.doc_chunks(chunk_id) ON DELETE CASCADE
        );
        
        CREATE INDEX IF NOT EXISTS idx_doc_chunks_parent_id ON public.doc_chunks(parent_id);
        CREATE INDEX IF NOT EXISTS idx_doc_chunks_chunk_level ON public.doc_chunks(chunk_level);
    """

    try:
        cursor.execute(create_table_query)
        conn.commit()
        print("PostgreSQL table 'doc_chunks' created successfully")
    except Exception as e:
        conn.rollback()
        print(f"Error creating PostgreSQL table: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


def setup_elasticsearch_index(es_config):
    es_host = es_config["host"]
    index_name = es_config.get("index_name", "doc_chunks")

    print(f"Using Elasticsearch client version: {__version__}")

    try:
        client = Elasticsearch(es_host)

        if not client.ping():
            raise Exception("Could not connect to Elasticsearch")

        print(f"Connected to Elasticsearch at {es_host}")

        if client.indices.exists(index=index_name):
            print(f"Elasticsearch index '{index_name}' already exists")
            return

        index_mapping = {
            "mappings": {
                "properties": {
                    "chunk_id": {"type": "keyword"},
                    "parent_id": {"type": "keyword"},
                    "content": {"type": "text", "analyzer": "standard"},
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

        response = client.indices.create(index=index_name, body=index_mapping)

        if response.get("acknowledged"):
            print(f"Elasticsearch index '{index_name}' created successfully")
        else:
            raise Exception(f"Failed to create index: {response}")

    except Exception as e:
        print(f"Error creating Elasticsearch index: {e}")
        raise


def main():
    db_config = {
        "host": "localhost",
        "port": 5432,
        "dbname": "pesticide_test_db",
        "user": "postgres_user",
        "password": "postgres_password_secure_2024",  # 请修改为实际密码
    }

    es_config = {"host": "http://localhost:9200", "index_name": "doc_chunks"}

    print("Setting up PostgreSQL table...")
    # setup_postgresql_table(db_config)

    print("\nSetting up Elasticsearch index...")
    setup_elasticsearch_index(es_config)

    print("\nSetup completed successfully!")


if __name__ == "__main__":
    main()

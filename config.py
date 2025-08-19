# config.py
MINIO_ENDPOINT = "127.0.0.1:9000"   # Endpoint của MinIO, bỏ "http://"
MINIO_ACCESS_KEY = "minioadmin"   # access_key_id trong DVC config
MINIO_SECRET_KEY = "minioadmin"   # secret_access_key trong DVC config
MINIO_SECURE = False              # False vì endpointurl dùng HTTP, không phải HTTPS
MINIO_BUCKET_NAME = "dataset"        # "s3://data" → bucket name = data


DATABASE_URL = "sqlite:///./analysis.db"



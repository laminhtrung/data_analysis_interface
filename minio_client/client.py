
from minio import Minio
import os
from config import MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY, MINIO_SECURE

minio_client = Minio(
    MINIO_ENDPOINT,
    access_key=MINIO_ACCESS_KEY,
    secret_key=MINIO_SECRET_KEY,
    secure=MINIO_SECURE
)

def download_folder(bucket_name, prefix, local_dir):
    """
    Download all files from bucket (optionally filtered by prefix)
    to local_dir keeping folder structure.
    If prefix is empty string or None, tải toàn bộ bucket.
    """
    if prefix is None:
        prefix = ""

    objects = minio_client.list_objects(bucket_name, prefix=prefix, recursive=True)
    
    for obj in objects:
        relative_path = obj.object_name
        
        if prefix:
            relative_path = os.path.relpath(obj.object_name, prefix) #download all data in prefix and create a new path for server (downloaded_data/(all data)) without prefix in path
    
        local_path = os.path.join(local_dir, relative_path)
        
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        
        print(f"Downloading {obj.object_name} -> {local_path}")
        
        minio_client.fget_object(bucket_name, obj.object_name, local_path)

# print the list name of downloaded file
    print(f"Files downloaded to {local_dir}:")
    for root, dirs, files in os.walk(local_dir):
        for file in files:
            print(os.path.join(root, file))



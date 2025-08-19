import os
from minio import Minio
from minio.error import S3Error

# Khởi tạo MinIO client (ví dụ)
client = Minio(
    endpoint="localhost:9000",
    access_key="admin",
    secret_key="admin123",
    secure=False
)

def download_folder(bucket_name: str, prefix: str, dest: str):
    """
    Tải toàn bộ file từ bucket với prefix xuống folder dest
    """
    objects = client.list_objects(bucket_name, prefix=prefix, recursive=True)
    for obj in objects:
        rel_path = os.path.relpath(obj.object_name, prefix)
        local_path = os.path.join(dest, rel_path)
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        client.fget_object(bucket_name, obj.object_name, local_path)


def upload_folder(local_folder: str, bucket_name: str, prefix: str = ""):
    """
    Upload toàn bộ file trong local_folder (bao gồm các folder con) lên bucket.
    Giữ cấu trúc folder.
    Nếu prefix != '', upload vào đường dẫn prefix trong bucket.
    """
    if not os.path.exists(local_folder):
        raise ValueError(f"Folder {local_folder} không tồn tại")

    for root, dirs, files in os.walk(local_folder):
        for file_name in files:
            local_path = os.path.join(root, file_name)
            # Path trong bucket giữ cấu trúc folder
            rel_path = os.path.relpath(local_path, local_folder)
            object_name = os.path.join(prefix, rel_path).replace("\\", "/")  # chuẩn hóa dấu /
            try:
                client.fput_object(bucket_name, object_name, local_path)
                print(f"Uploaded {local_path} -> {bucket_name}/{object_name}")
            except S3Error as e:
                print(f"Failed to upload {local_path}: {e}")

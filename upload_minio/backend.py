import os
import uuid
import time
import asyncio
import re
from typing import List, Dict, Any

from fastapi import FastAPI, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from minio import Minio
from minio.error import S3Error

# ==== Cấu hình MinIO ====
MINIO_ENDPOINT  = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS    = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET    = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_SECURE    = os.getenv("MINIO_SECURE", "false").lower() == "true"
BUCKET_NAME     = os.getenv("MINIO_BUCKET", "dataset")

# ==== Khởi tạo MinIO client ====
client = Minio(
    endpoint=MINIO_ENDPOINT,
    access_key=MINIO_ACCESS,
    secret_key=MINIO_SECRET,
    secure=MINIO_SECURE
)

# ==== Đảm bảo bucket tồn tại ====
if not client.bucket_exists(BUCKET_NAME):
    client.make_bucket(BUCKET_NAME)

app = FastAPI(title="Folder Upload to MinIO with Progress")

# ==== CORS ====
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==== RAM tiến độ ====
uploads: Dict[str, Dict[str, Any]] = {}
uploads_lock = asyncio.Lock()

# ==== Helper: sanitize tên folder ====
def sanitize_folder_name(name: str) -> str:
    name = name.strip().replace("\\", "/")
    name = re.sub(r"[^A-Za-z0-9\-_\/]", "_", name)
    name = re.sub(r"^/+", "", name)
    name = re.sub(r"/+$", "", name)
    if not name:
        name = f"upload_{int(time.time())}"
    return name

# ==== Helper: ProgressStream ====
class ProgressStream:
    def __init__(self, fileobj, upload_id: str, chunk_size: int = 1024*1024):
        self.file = fileobj
        self.upload_id = upload_id
        self.chunk_size = chunk_size

    def read(self, amt: int = -1):
        data = self.file.read(self.chunk_size if amt == -1 else amt)
        if data and self.upload_id in uploads:
            uploads[self.upload_id]["uploaded_bytes"] += len(data)
        return data

    def __iter__(self):
        return self

    def __next__(self):
        chunk = self.read(self.chunk_size)
        if not chunk:
            raise StopIteration
        return chunk

# ==== API: init upload ====
@app.post("/upload/init")
async def init_upload(rename_to: str = Form(...), total_bytes: int = Form(...)):
    rename_to = sanitize_folder_name(rename_to)
    upload_id = str(uuid.uuid4())
    async with uploads_lock:
        uploads[upload_id] = {
            "rename_to": rename_to,
            "total_bytes": int(total_bytes),
            "uploaded_bytes": 0,
            "started_at": time.time(),
            "done": False,
        }
    return {"upload_id": upload_id, "rename_to": rename_to, "bucket": BUCKET_NAME}

# ==== API: upload batch ====
@app.post("/upload/{upload_id}")
async def upload_batch(
    upload_id: str,
    files: List[UploadFile],
    relpaths: List[str] = Form(...)
):
    if upload_id not in uploads:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")

    rename_to = uploads[upload_id]["rename_to"]

    if len(files) != len(relpaths):
        raise HTTPException(status_code=400, detail="Số lượng files và relpaths không khớp")

    for f, rel in zip(files, relpaths):
        rel = rel.strip().replace("\\", "/")
        object_key = f"{rename_to}/{rel}"
        object_key = re.sub(r"^/+", "", object_key)

        # lấy size file chính xác
        f.file.seek(0, 2)
        size = f.file.tell()
        f.file.seek(0)

        # log debug
        print(f"Uploading {object_key} size={size} bytes")

        client.put_object(
            bucket_name=BUCKET_NAME,
            object_name=object_key,
            data=ProgressStream(f.file, upload_id),
            length=size,
            part_size=5*1024*1024,
            content_type=f.content_type or "application/octet-stream"
        )

    return {"status": "ok", "count": len(files)}

# ==== API: finish ====
@app.post("/upload/{upload_id}/finish")
async def finish_upload(upload_id: str):
    if upload_id not in uploads:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")
    uploads[upload_id]["done"] = True
    return {"status": "done"}

# ==== API: progress ====
@app.get("/progress/{upload_id}")
async def get_progress(upload_id: str):
    info = uploads.get(upload_id)
    if not info:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")
    total = max(1, info["total_bytes"])
    uploaded = info["uploaded_bytes"]
    percent = min(100.0, round(uploaded*100.0/total,2))
    return {
        "upload_id": upload_id,
        "rename_to": info["rename_to"],
        "total_bytes": total,
        "uploaded_bytes": uploaded,
        "percent": percent,
        "done": info["done"],
        "bucket": BUCKET_NAME
    }

# ==== API: cancel ====
@app.post("/upload/{upload_id}/cancel")
async def cancel_upload(upload_id: str):
    async with uploads_lock:
        if upload_id in uploads:
            del uploads[upload_id]
    return {"status": "canceled"}

# ==== Healthcheck ====
@app.get("/health")
async def health():
    try:
        client.stat_object(BUCKET_NAME, "__health__.txt")
    except S3Error:
        pass
    return {"status": "ok", "bucket": BUCKET_NAME}

@app.get("/favicon.ico")
async def favicon():
    return ""

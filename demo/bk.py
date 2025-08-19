import os
import uuid
import time
import asyncio
import re
from typing import List, Dict, Any

from fastapi import FastAPI, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from minio import Minio

from database.models import SessionLocal, AnalysisMetadata, init_db
from minio_client.client import download_folder
from utils.file_utils import clear_folder
from config import MINIO_BUCKET_NAME
from analysis.run_analysis import analyze_dataset

# ==== BASE DIR và STATS DIR ====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # demo/
STATS_DIR = os.path.abspath(os.path.join(BASE_DIR, "../data/stats"))
LOCAL_DIR = os.path.abspath(os.path.join(BASE_DIR, "../downloaded_data"))
OUTPUT_JSON = os.path.join(STATS_DIR, "statistics.json")

# ==== Tạo folder nếu chưa có ====
os.makedirs(STATS_DIR, exist_ok=True)
os.makedirs(LOCAL_DIR, exist_ok=True)

# ==== Config MinIO ====
MINIO_ENDPOINT  = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS    = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET    = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_SECURE    = os.getenv("MINIO_SECURE", "false").lower() == "true"
BUCKET_NAME     = os.getenv("MINIO_BUCKET", "dataset")

# ==== Init MinIO client ====
client = Minio(
    endpoint=MINIO_ENDPOINT,
    access_key=MINIO_ACCESS,
    secret_key=MINIO_SECRET,
    secure=MINIO_SECURE
)
if not client.bucket_exists(BUCKET_NAME):
    client.make_bucket(BUCKET_NAME)

# ==== FastAPI app ====
app = FastAPI(title="Folder Upload to MinIO with Progress")

# ==== Mount folder stats để serve ảnh ====
app.mount("/charts", StaticFiles(directory=STATS_DIR), name="charts")

# ==== CORS ====
origins = [
    "http://localhost:7865",
    "http://127.0.0.1:7865",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==== RAM tiến độ upload ====
uploads: Dict[str, Dict[str, Any]] = {}
uploads_lock = asyncio.Lock()

# ==== Helper sanitize folder name ====
def sanitize_folder_name(name: str) -> str:
    name = name.strip().replace("\\", "/")
    name = re.sub(r"[^A-Za-z0-9\-_\/]", "_", name)
    name = re.sub(r"^/+", "", name)
    name = re.sub(r"/+$", "", name)
    if not name:
        name = f"upload_{int(time.time())}"
    return name

# ==== Helper ProgressStream ====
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

# ==== Init upload ====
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

# ==== Upload batch ====
@app.post("/upload/{upload_id}")
async def upload_batch(
    upload_id: str,
    files: List[UploadFile],
    relpaths: List[str] = Form(...)
):
    if upload_id not in uploads:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")

    for f, rel in zip(files, relpaths):
        object_key = f"{uploads[upload_id]['rename_to']}/{rel}".lstrip("/")
        f.file.seek(0, 2)
        size = f.file.tell()
        f.file.seek(0)

        client.put_object(
            bucket_name=BUCKET_NAME,
            object_name=object_key,
            data=ProgressStream(f.file, upload_id),
            length=size,
            part_size=5*1024*1024,
            content_type=f.content_type or "application/octet-stream"
        )

    return {"status": "ok", "count": len(files)}

# ==== Finish upload ====
@app.post("/upload/{upload_id}/finish")
async def finish_upload(upload_id: str):
    if upload_id not in uploads:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")
    uploads[upload_id]["done"] = True
    return {"status": "done"}

# ==== Progress upload ====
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
        "total_bytes": total,
        "uploaded_bytes": uploaded,
        "percent": percent,
        "done": info["done"],
        "bucket": BUCKET_NAME
    }

# ==== Analyze dataset ====
@app.get("/analyze/{upload_id}")
def analyze_data(upload_id: str):
    session = uploads.get(upload_id)
    if not session:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")
    rename_to = session["rename_to"]

    try:
        clear_folder(LOCAL_DIR)
        download_folder(BUCKET_NAME, prefix=rename_to, local_dir=LOCAL_DIR)
        result = analyze_dataset(LOCAL_DIR, OUTPUT_JSON)

        images = [f"/charts/{f}" for f in os.listdir(STATS_DIR) if f.endswith(".png")]
        images.sort()
        return {"images": images}

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"Exception: {tb}")
        return {"error": str(e), "traceback": tb}

# ==== Streaming progress analyze dataset ====
@app.get("/progress/analyze/{upload_id}")
def progress_stream(upload_id: str):
    session = uploads.get(upload_id)
    if not session:
        raise HTTPException(status_code=404, detail="upload_id không tồn tại")
    rename_to = session["rename_to"]

    def event_generator():
        steps = [
            "Clear local folder",
            f"Download dataset ({rename_to})",
            "Analyze dataset",
            "Done"
        ]
        total_steps = len(steps)
        for i, msg in enumerate(steps, start=1):
            percent = int(i / total_steps * 100)
            yield f"data: {percent};{msg}\n\n"
            time.sleep(1)
        yield "data: 100;Done\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

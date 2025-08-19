import os
from fastapi import FastAPI
from database.models import SessionLocal, AnalysisMetadata, init_db
from minio_client.client import download_folder  # hàm download folder từ MinIO
from utils.file_utils import clear_folder
from config import MINIO_BUCKET_NAME
from analysis.run_analysis import analyze_dataset
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

app = FastAPI()

# Cấu hình CORS cho phép frontend chạy trên 5500 được gọi API
origins = [
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Khởi tạo DB
init_db()

LOCAL_DIR = "downloaded_data"
OUTPUT_JSON = "data/stats/statistics.json"
MINIO_DATASET_PREFIX = "downloaded_data"  # dữ liệu nằm trực tiếp trong bucket

@app.get("/")
def root():
    return {"message": "API is running. Access /analyze to analyze dataset."}

@app.get("/analyze")
def analyze_data():
    try:
        print("Step 1: Clear local folder") 
        clear_folder(LOCAL_DIR) #Clear old data in saving data location(local_dir) 

        print(f"Step 2: Downloading entire bucket '{MINIO_BUCKET_NAME}' to '{LOCAL_DIR}'")
        download_folder(MINIO_BUCKET_NAME, MINIO_DATASET_PREFIX, LOCAL_DIR)

        if not os.path.exists(LOCAL_DIR):
            return {"error": f"Folder {LOCAL_DIR} not found after download"}

        yaml_files = [f for f in os.listdir(LOCAL_DIR) if f.endswith(".yaml")]
        if not yaml_files:
            return {"error": f"No yaml file found in {LOCAL_DIR}"}
        print(f"YAML files found: {yaml_files}")

        print("Step 3: Analyzing dataset")
        result = analyze_dataset(LOCAL_DIR, OUTPUT_JSON)
        if not result:
            return {"error": "analyze_dataset returned empty or None"}

        print("Step 4: Saving metadata to DB")
        all_stats = result.get("all")
        if not all_stats:
            return {"error": "Missing 'all' key in analysis result"}

        db = SessionLocal()
        metadata = AnalysisMetadata(
            dataset_name=MINIO_BUCKET_NAME,
            total_labels=sum(v.get("total_labels", 0) for v in result.values()),
            class_distribution=all_stats.get("objects_per_class", {})
        )
        db.add(metadata)
        db.commit()
        db.refresh(metadata)
        db.close()

        # Trả về danh sách các file ảnh .png trong thư mục stats dưới dạng JSON
        stats_dir = "data/stats"
        images = [f for f in os.listdir(stats_dir) if f.endswith(".png")]
        return {"images": images}

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"Exception: {tb}")
        return {"error": str(e), "traceback": tb}

@app.get("/dashboard/chart/{chart_name}")
def get_chart(chart_name: str):
    chart_path = os.path.join("data/stats", chart_name)
    if not os.path.exists(chart_path):
        return {"error": "Chart not found"}
    return FileResponse(chart_path, media_type="image/png")

import time
from fastapi.responses import StreamingResponse

progress_state = {"percent": 0, "message": ""}

@app.get("/progress")
def progress_stream():
    def event_generator():
        total_steps = 4
        steps = [
            "Clear local folder",
            "Download dataset",
            "Analyze dataset",
            "Save metadata"
        ]
        for i, msg in enumerate(steps, start=1):
            progress_state["percent"] = int(i / total_steps * 100)
            progress_state["message"] = msg
            yield f"data: {progress_state['percent']};{progress_state['message']}\n\n"
            time.sleep(1)  # giả lập thời gian cho mỗi bước
        yield "data: 100;Done\n\n"
    return StreamingResponse(event_generator(), media_type="text/event-stream")

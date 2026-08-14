import mimetypes
import os
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from evaluator import OllamaEvaluator
from models import (
    AnalyzeSingleRequest,
    BatchAnalyzeRequest,
    ExportCSVRequest,
    HealthCheckResponse,
    PhotoEvaluationResult,
    ScanFolderRequest,
    ScanFolderResponse,
)
from utils import export_results_to_csv_bytes, scan_local_directory

app = FastAPI(
    title="Objective Photo Analyzer & Quality Curation Engine",
    description="Privacy-first, local photo curation and aesthetic evaluation app backed by Ollama multimodal vision models.",
    version="1.0.0",
)

# Enable CORS for local development flexibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

evaluator = OllamaEvaluator()

# Serve static frontend files
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


import database
from database import (
    delete_evaluation,
    get_all_evaluations,
    get_evaluations_for_folder,
    init_db,
    save_evaluation,
)

# Initialize database schema on startup
init_db()


@app.get("/")
async def get_index():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {
        "message": "FastAPI Photo Analyzer API is running. Build static UI in /static/index.html"
    }


@app.get("/api/health", response_model=HealthCheckResponse)
async def check_health():
    """Returns Ollama status and list of installed vision models."""
    return evaluator.check_health()


@app.post("/api/scan-folder", response_model=ScanFolderResponse)
async def scan_folder(req: ScanFolderRequest):
    """Scans a local directory for supported image files directly on disk and loads cached evaluations from DB."""
    if not req.folder_path or not req.folder_path.strip():
        return ScanFolderResponse(
            success=False,
            folder_path="",
            total_images=0,
            error="Please enter a valid local folder path.",
        )

    try:
        norm_path, images = scan_local_directory(req.folder_path)
        existing_evals = get_evaluations_for_folder(norm_path)
        return ScanFolderResponse(
            success=True,
            folder_path=norm_path,
            total_images=len(images),
            images=images,
            existing_evaluations=existing_evals,
        )
    except Exception as e:
        return ScanFolderResponse(
            success=False,
            folder_path=req.folder_path,
            total_images=0,
            error=str(e),
        )


@app.get("/api/image")
async def serve_local_image(path: str = Query(..., description="Absolute local image path")):
    """Streams a local image directly from disk for thumbnail and full-res modal previews."""
    norm_path = os.path.abspath(path)

    if not os.path.exists(norm_path):
        raise HTTPException(status_code=404, detail=f"Image file not found: {norm_path}")

    if not os.path.isfile(norm_path):
        raise HTTPException(status_code=400, detail="Requested path is not a file.")

    mime_type, _ = mimetypes.guess_type(norm_path)
    if not mime_type:
        mime_type = "image/jpeg"

    return FileResponse(norm_path, media_type=mime_type)


@app.post("/api/analyze-single", response_model=PhotoEvaluationResult)
async def analyze_single(req: AnalyzeSingleRequest):
    """Analyzes a single image using local Ollama vision model and saves evaluation to SQLite database."""
    if not os.path.exists(req.file_path):
        raise HTTPException(
            status_code=404, detail=f"File not found: {req.file_path}"
        )

    result = evaluator.analyze_photo(
        file_path=req.file_path,
        target_cue=req.target_cue,
        model_name=req.model_name,
        max_dimension=req.max_dimension,
    )

    # Save evaluation to SQLite database
    save_evaluation(
        file_path=req.file_path,
        result=result,
        model_name=req.model_name or "gemma4:latest",
    )
    return result


@app.post("/api/batch-analyze", response_model=List[PhotoEvaluationResult])
async def batch_analyze(req: BatchAnalyzeRequest):
    """Analyzes a list of image file paths sequentially and saves evaluations to SQLite database."""
    results = []
    for file_path in req.file_paths:
        if os.path.exists(file_path):
            res = evaluator.analyze_photo(
                file_path=file_path,
                target_cue=req.target_cue,
                model_name=req.model_name,
                max_dimension=req.max_dimension,
            )
            save_evaluation(
                file_path=file_path,
                result=res,
                model_name=req.model_name or "gemma4:latest",
            )
            results.append(res)
    return results


@app.get("/api/evaluations")
async def get_evaluations(folder_path: Optional[str] = None):
    """Fetches cached evaluations from SQLite database."""
    if folder_path:
        return get_evaluations_for_folder(folder_path)
    return get_all_evaluations()


@app.delete("/api/evaluation")
async def delete_single_evaluation(file_path: str = Query(...)):
    """Deletes evaluation record from SQLite database."""
    success = delete_evaluation(file_path)
    return {"success": success, "file_path": file_path}


@app.post("/api/export-csv")
async def export_csv(payload: dict):
    """Generates and downloads a formatted CSV leaderboard."""
    results_list = payload.get("results", [])
    csv_bytes = export_results_to_csv_bytes(results_list)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=photo_evaluations_leaderboard.csv"
        },
    )

import mimetypes
import os
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from config import DEFAULT_VISION_MODEL, SERVER_HOST, SERVER_PORT
from evaluator import OllamaEvaluator
from models import (
    AnalyzeSingleRequest,
    BatchAnalyzeRequest,
    ExportCSVRequest,
    BrowseDirectoryRequest,
    BrowseDirectoryResponse,
    ResolveFolderRequest,
    ResolveFolderResponse,
    HealthCheckResponse,
    PhotoEvaluationResult,
    ScanFolderRequest,
    ScanFolderResponse,
)
from utils import (
    browse_local_directory,
    export_results_to_csv_bytes,
    get_or_create_thumbnail,
    resolve_local_folder_path,
    scan_local_directory,
)

import logging

# Configure application-wide logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(os.path.dirname(__file__), "photo_rater.log"), encoding="utf-8")
    ]
)
logger = logging.getLogger("photo_rater")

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


@app.post("/api/browse-directory", response_model=BrowseDirectoryResponse)
async def browse_directory(req: BrowseDirectoryRequest):
    """Lists subdirectories for the interactive directory picker modal."""
    try:
        data = browse_local_directory(req.current_path)
        return BrowseDirectoryResponse(**data)
    except Exception as e:
        return BrowseDirectoryResponse(
            success=False,
            current_path=req.current_path or "",
            error=str(e),
        )


@app.post("/api/resolve-folder", response_model=ResolveFolderResponse)
async def resolve_folder(req: ResolveFolderRequest):
    """Resolves relative directory name to absolute local disk path."""
    try:
        abs_path = resolve_local_folder_path(req.folder_name)
        return ResolveFolderResponse(success=True, resolved_path=abs_path)
    except Exception as e:
        return ResolveFolderResponse(success=False, resolved_path="", error=str(e))


@app.get("/api/pick-folder-native")
async def pick_folder_native():
    """Opens a native OS folder picker dialog via a subprocess and returns the selected path."""
    import subprocess
    import sys
    try:
        # We run this in a subprocess to avoid blocking the FastAPI event loop 
        # and to ensure tkinter runs safely in the main thread of its own process.
        script = (
            "import tkinter as tk; "
            "from tkinter import filedialog; "
            "root = tk.Tk(); "
            "root.withdraw(); "
            "root.attributes('-topmost', True); "
            "path = filedialog.askdirectory(title='Select Folder'); "
            "print(path if path else '')"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            check=True
        )
        folder_path = result.stdout.strip()
        if folder_path:
            return {"success": True, "folder_path": os.path.normpath(folder_path)}
        else:
            return {"success": False, "error": "No folder selected"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/api/thumbnail")
async def serve_thumbnail(
    path: str = Query(..., description="Absolute local image path"),
    size: int = Query(360, description="Max dimension in pixels for thumbnail"),
):
    """Generates (or fetches from disk cache) a lightweight thumbnail for grid/table views."""
    norm_path = os.path.abspath(path)

    if not os.path.exists(norm_path):
        raise HTTPException(status_code=404, detail=f"Image file not found: {norm_path}")

    if not os.path.isfile(norm_path):
        raise HTTPException(status_code=400, detail="Requested path is not a file.")

    try:
        thumb_path = get_or_create_thumbnail(norm_path, max_dim=size)
        return FileResponse(
            thumb_path,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400, immutable"},
        )
    except Exception as e:
        logger.error("Error generating thumbnail for '%s': %s", norm_path, e)
        raise HTTPException(status_code=500, detail=f"Thumbnail generation failed: {str(e)}")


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

    return FileResponse(
        norm_path,
        media_type=mime_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.post("/api/analyze-single", response_model=PhotoEvaluationResult)
async def analyze_single(req: AnalyzeSingleRequest):
    """Analyzes a single image using local Ollama vision model and saves evaluation to SQLite database."""
    logger.info("Received analyze-single request for path: '%s' (model: '%s')", req.file_path, req.model_name)
    if not os.path.exists(req.file_path):
        logger.error("File not found for analyze-single: '%s'", req.file_path)
        raise HTTPException(
            status_code=404, detail=f"File not found: {req.file_path}"
        )

    result = evaluator.analyze_photo(
        file_path=req.file_path,
        target_cue=req.target_cue,
        model_name=req.model_name,
        max_dimension=req.max_dimension,
    )

    logger.info(
        "Analysis completed for '%s': success=%s, rating=%.1f, error=%s",
        req.file_path,
        result.success,
        result.overall_rating,
        result.error or "None",
    )

    # Save evaluation to SQLite database
    save_evaluation(
        file_path=req.file_path,
        result=result,
        model_name=req.model_name or DEFAULT_VISION_MODEL,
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
                model_name=req.model_name or DEFAULT_VISION_MODEL,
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


if __name__ == "__main__":
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser(
        description="Photo Rater AI — Objective & Unbiased Photo Quality Curation Engine"
    )
    parser.add_argument(
        "--host",
        type=str,
        default=SERVER_HOST,
        help=f"Host interface to bind (default: {SERVER_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=SERVER_PORT,
        help=f"Port number to listen on (default: {SERVER_PORT})",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable auto-reload on code changes for development",
    )
    args = parser.parse_args()

    print("\n" + "=" * 65)
    print(" 📸 Photo Rater AI — Starting Web Engine")
    print(f" 👉 Web Application UI : http://{args.host}:{args.port}")
    print(f" ⚙️ REST API Docs      : http://{args.host}:{args.port}/docs")
    print(f" 🤖 Ollama Endpoint    : {evaluator.host}")
    print("=" * 65 + "\n")

    uvicorn.run("main:app", host=args.host, port=args.port, reload=args.reload)


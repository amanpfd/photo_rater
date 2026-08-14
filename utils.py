import base64
import datetime
import io
import os

import pandas as pd
from PIL import Image, ImageOps

from config import SUPPORTED_IMAGE_EXTENSIONS
from models import ImageItem


def scan_local_directory(folder_path: str):
    """Scans a local directory for image files without copying or modifying them."""
    normalized_path = os.path.abspath(folder_path.strip())

    if not os.path.exists(normalized_path):
        raise ValueError(f"Directory path does not exist: {normalized_path}")

    if not os.path.isdir(normalized_path):
        raise ValueError(f"Specified path is not a directory: {normalized_path}")

    images = []
    try:
        entries = os.scandir(normalized_path)
        for entry in entries:
            if entry.is_file():
                ext = os.path.splitext(entry.name)[1].lower()
                if ext in SUPPORTED_IMAGE_EXTENSIONS:
                    stat = entry.stat()
                    mod_time = datetime.datetime.fromtimestamp(
                        stat.st_mtime
                    ).isoformat()
                    images.append(
                        ImageItem(
                            file_path=os.path.normpath(entry.path),
                            file_name=entry.name,
                            file_size_bytes=stat.st_size,
                            modified_time=mod_time,
                        )
                    )
    except Exception as e:
        raise RuntimeError(f"Error scanning directory '{normalized_path}': {str(e)}")

    # Sort images alphabetically by filename
    images.sort(key=lambda x: x.file_name.lower())
    return normalized_path, images


def preprocess_and_encode_image(
    file_path: str, max_dimension: int = 1024
) -> tuple[bytes, str]:
    """Auto-scales high-res image to max_dimension preserving aspect ratio, returns (raw_bytes, base64_str)."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Image file not found: {file_path}")

    with Image.open(file_path) as img:
        # Correct image orientation based on EXIF metadata
        img = ImageOps.exif_transpose(img)

        # Convert to RGB mode if RGBA, P, or L
        if img.mode != "RGB":
            img = img.convert("RGB")

        # Downscale if dimensions exceed max_dimension
        w, h = img.size
        if max(w, h) > max_dimension:
            if w >= h:
                new_w = max_dimension
                new_h = max(1, int(h * (max_dimension / float(w))))
            else:
                new_h = max_dimension
                new_w = max(1, int(w * (max_dimension / float(h))))

            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        # Save to JPEG buffer
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=88, optimize=True)
        image_bytes = buffer.getvalue()
        b64_str = base64.b64encode(image_bytes).decode("utf-8")

        return image_bytes, b64_str


def export_results_to_csv_bytes(results: list[dict]) -> bytes:
    """Formats photo evaluation results into CSV bytes for download."""
    rows = []
    for item in results:
        tech = item.get("technical_breakdown", {})
        flaws = ", ".join(tech.get("key_technical_flaws", []))
        rows.append(
            {
                "Filename": item.get("file_name", ""),
                "Overall Rating (0-10)": item.get("overall_rating", 0.0),
                "Post Ready": "Yes" if item.get("is_post_ready") else "No",
                "Main Subject Details": item.get("main_subject_details", "Primary subject"),
                "Contains Target Person": "Yes"
                if item.get("contains_target_person", True)
                else "No",
                "Facial Clarity Score": tech.get("facial_clarity_score", 0.0),
                "Attractiveness Score": tech.get("attractiveness_score", 0.0),
                "Lighting Quality Score": tech.get("lighting_quality_score", 0.0),
                "Composition Score": tech.get("composition_score", 0.0),
                "Key Technical Flaws": flaws,
                "Unbiased Summary": item.get("unbiased_summary", ""),
                "Actionable Improvements": item.get("actionable_improvements", ""),
                "File Path": item.get("file_path", ""),
                "Processed At": item.get("processed_at", ""),
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(by="Overall Rating (0-10)", ascending=False)

    stream = io.StringIO()
    df.to_csv(stream, index=False)
    return stream.getvalue().encode("utf-8")

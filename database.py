import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from models import PhotoEvaluationResult, TechnicalBreakdown

DB_PATH = os.path.join(os.path.dirname(__file__), "photo_rater.db")


def get_db_connection():
    """Returns a connection to the SQLite database with row factory set."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initializes the SQLite database schema and handles column migrations."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                file_path TEXT PRIMARY KEY,
                file_name TEXT NOT NULL,
                folder_path TEXT NOT NULL,
                overall_rating REAL NOT NULL,
                is_post_ready INTEGER NOT NULL,
                contains_target_person INTEGER NOT NULL,
                main_subject_details TEXT,
                attractiveness_score REAL,
                facial_clarity_score REAL,
                lighting_quality_score REAL,
                composition_score REAL,
                key_technical_flaws TEXT,
                unbiased_summary TEXT,
                actionable_improvements TEXT,
                model_used TEXT,
                evaluated_at TEXT NOT NULL,
                success INTEGER DEFAULT 1,
                error TEXT
            )
            """
        )
        # Create index on folder_path for fast query on scan
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_folder_path ON evaluations(folder_path);
            """
        )

        # Migration check for existing database instances
        cursor.execute("PRAGMA table_info(evaluations)")
        cols = [row["name"] for row in cursor.fetchall()]
        if "success" not in cols:
            cursor.execute("ALTER TABLE evaluations ADD COLUMN success INTEGER DEFAULT 1")
        if "error" not in cols:
            cursor.execute("ALTER TABLE evaluations ADD COLUMN error TEXT")

        conn.commit()


def save_evaluation(
    file_path: str,
    result: PhotoEvaluationResult,
    model_name: str = "gemma4:latest",
) -> None:
    """Saves or updates an image evaluation result in SQLite database."""
    init_db()
    norm_path = os.path.abspath(file_path)
    file_name = os.path.basename(norm_path)
    folder_path = os.path.dirname(norm_path)
    evaluated_at = datetime.now(timezone.utc).isoformat()

    flaws_json = json.dumps(result.technical_breakdown.key_technical_flaws)

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO evaluations (
                file_path,
                file_name,
                folder_path,
                overall_rating,
                is_post_ready,
                contains_target_person,
                main_subject_details,
                attractiveness_score,
                facial_clarity_score,
                lighting_quality_score,
                composition_score,
                key_technical_flaws,
                unbiased_summary,
                actionable_improvements,
                model_used,
                evaluated_at,
                success,
                error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_path) DO UPDATE SET
                file_name=excluded.file_name,
                folder_path=excluded.folder_path,
                overall_rating=excluded.overall_rating,
                is_post_ready=excluded.is_post_ready,
                contains_target_person=excluded.contains_target_person,
                main_subject_details=excluded.main_subject_details,
                attractiveness_score=excluded.attractiveness_score,
                facial_clarity_score=excluded.facial_clarity_score,
                lighting_quality_score=excluded.lighting_quality_score,
                composition_score=excluded.composition_score,
                key_technical_flaws=excluded.key_technical_flaws,
                unbiased_summary=excluded.unbiased_summary,
                actionable_improvements=excluded.actionable_improvements,
                model_used=excluded.model_used,
                evaluated_at=excluded.evaluated_at,
                success=excluded.success,
                error=excluded.error
            """,
            (
                norm_path,
                file_name,
                folder_path,
                result.overall_rating,
                1 if result.is_post_ready else 0,
                1 if result.contains_target_person else 0,
                result.main_subject_details,
                result.technical_breakdown.attractiveness_score,
                result.technical_breakdown.facial_clarity_score,
                result.technical_breakdown.lighting_quality_score,
                result.technical_breakdown.composition_score,
                flaws_json,
                result.unbiased_summary,
                result.actionable_improvements,
                model_name,
                evaluated_at,
                1 if result.success else 0,
                result.error,
            ),
        )
        conn.commit()


def row_to_evaluation_result(row: sqlite3.Row) -> PhotoEvaluationResult:
    """Converts SQLite Row back into PhotoEvaluationResult pydantic object."""
    flaws = []
    if row["key_technical_flaws"]:
        try:
            flaws = json.loads(row["key_technical_flaws"])
        except Exception:
            flaws = []

    tech_breakdown = TechnicalBreakdown(
        facial_clarity_score=float(row["facial_clarity_score"] or 0.0),
        attractiveness_score=float(row["attractiveness_score"] or 0.0),
        lighting_quality_score=float(row["lighting_quality_score"] or 0.0),
        composition_score=float(row["composition_score"] or 0.0),
        key_technical_flaws=flaws,
    )

    success = bool(row["success"]) if "success" in row.keys() and row["success"] is not None else True
    error = row["error"] if "error" in row.keys() else None

    return PhotoEvaluationResult(
        file_path=row["file_path"],
        file_name=row["file_name"],
        success=success,
        error=error,
        contains_target_person=bool(row["contains_target_person"]),
        main_subject_details=row["main_subject_details"] or "",
        overall_rating=float(row["overall_rating"]),
        is_post_ready=bool(row["is_post_ready"]),
        technical_breakdown=tech_breakdown,
        unbiased_summary=row["unbiased_summary"] or "",
        actionable_improvements=row["actionable_improvements"] or "",
        processed_at=row["evaluated_at"] if "evaluated_at" in row.keys() else None,
    )


def get_evaluation(file_path: str) -> Optional[PhotoEvaluationResult]:
    """Retrieves single evaluation result from DB if available."""
    init_db()
    norm_path = os.path.abspath(file_path)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM evaluations WHERE file_path = ?", (norm_path,))
        row = cursor.fetchone()
        if row:
            return row_to_evaluation_result(row)
    return None


def get_evaluations_for_folder(folder_path: str) -> Dict[str, PhotoEvaluationResult]:
    """Retrieves all evaluations for a specific folder path as a dict keyed by file_path."""
    init_db()
    norm_folder = os.path.abspath(folder_path)
    evaluations = {}

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM evaluations WHERE folder_path = ?", (norm_folder,))
        rows = cursor.fetchall()
        for row in rows:
            evaluations[row["file_path"]] = row_to_evaluation_result(row)

    return evaluations


def get_all_evaluations() -> Dict[str, PhotoEvaluationResult]:
    """Retrieves all stored evaluations across all folders."""
    init_db()
    evaluations = {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM evaluations")
        rows = cursor.fetchall()
        for row in rows:
            evaluations[row["file_path"]] = row_to_evaluation_result(row)
    return evaluations


def delete_evaluation(file_path: str) -> bool:
    """Deletes evaluation record for given file_path."""
    init_db()
    norm_path = os.path.abspath(file_path)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM evaluations WHERE file_path = ?", (norm_path,))
        conn.commit()
        return cursor.rowcount > 0

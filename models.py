from typing import List, Optional
from pydantic import BaseModel, Field


class TechnicalBreakdown(BaseModel):
    facial_clarity_score: float = Field(
        5.0,
        ge=0.0,
        le=10.0,
        description="Facial focus, eye contact, sharpness, and expression naturalness (0.0 to 10.0)",
    )
    attractiveness_score: float = Field(
        5.0,
        ge=0.0,
        le=10.0,
        description="Objective visual appeal, styling, posture, facial symmetry, and presentation quality (0.0 to 10.0)",
    )
    lighting_quality_score: float = Field(
        5.0,
        ge=0.0,
        le=10.0,
        description="Exposure accuracy, shadow control, dynamic range, and color balance (0.0 to 10.0)",
    )
    composition_score: float = Field(
        5.0,
        ge=0.0,
        le=10.0,
        description="Framing, rule of thirds, headroom, posture, and background clean-up (0.0 to 10.0)",
    )
    key_technical_flaws: List[str] = Field(
        default_factory=list,
        description="List of specific flaws observed (e.g. motion blur, harsh overhead glare, cluttered background)",
    )


class PhotoEvaluationResult(BaseModel):
    file_path: str = Field("", description="Absolute local path of the image file")
    file_name: str = Field("", description="Filename of the image")
    success: bool = Field(
        True,
        description="Whether evaluation completed successfully without network or parse errors",
    )
    error: Optional[str] = Field(
        None,
        description="Detailed error message if evaluation failed",
    )
    contains_target_person: bool = Field(
        True,
        description="Whether the specified target subject is detected in the image",
    )
    main_subject_details: str = Field(
        "Primary person in foreground",
        description="Concise identification of the main subject evaluated in multi-person or single shots",
    )
    overall_rating: float = Field(
        5.0,
        ge=0.0,
        le=10.0,
        description="Calibrated, objective overall aesthetic quality rating from 0.0 to 10.0",
    )
    is_post_ready: bool = Field(
        False,
        description="Flag indicating if photo is high-aesthetic and ready for social media publishing",
    )
    technical_breakdown: TechnicalBreakdown = Field(
        default_factory=lambda: TechnicalBreakdown()
    )
    unbiased_summary: str = Field(
        "",
        description="Direct, objective assessment highlighting strengths and weaknesses without fluff",
    )
    actionable_improvements: str = Field(
        "",
        description="Concrete edit recommendations (e.g. crop alignment, shadow lifting, exposure adjustment)",
    )
    processed_at: Optional[str] = Field(None, description="ISO timestamp of when photo was analyzed")



class ImageItem(BaseModel):
    file_path: str
    file_name: str
    file_size_bytes: int
    modified_time: str


class ScanFolderRequest(BaseModel):
    folder_path: str


class ScanFolderResponse(BaseModel):
    success: bool
    folder_path: str
    total_images: int
    images: List[ImageItem] = Field(default_factory=list)
    existing_evaluations: Optional[dict] = Field(default_factory=dict)
    error: Optional[str] = None


class AnalyzeSingleRequest(BaseModel):
    file_path: str
    target_cue: Optional[str] = None
    model_name: Optional[str] = "gemma4:latest"
    max_dimension: int = 1024


class BatchAnalyzeRequest(BaseModel):
    file_paths: List[str]
    target_cue: Optional[str] = None
    model_name: Optional[str] = "gemma4:latest"
    max_dimension: int = 1024


class ExportCSVRequest(BaseModel):
    results: List[dict]


class HealthCheckResponse(BaseModel):
    status: str
    ollama_connected: bool
    ollama_host: str
    available_models: List[str]
    recommended_model: Optional[str] = None
    error: Optional[str] = None


class BrowseDirectoryRequest(BaseModel):
    current_path: Optional[str] = None


class DirectoryEntry(BaseModel):
    name: str
    path: str
    has_subdirs: bool = False


class BrowseDirectoryResponse(BaseModel):
    success: bool
    current_path: str
    parent_path: Optional[str] = None
    directories: List[DirectoryEntry] = Field(default_factory=list)
    drives: List[str] = Field(default_factory=list)
    error: Optional[str] = None


class ResolveFolderRequest(BaseModel):
    folder_name: str


class ResolveFolderResponse(BaseModel):
    success: bool
    resolved_path: str
    error: Optional[str] = None

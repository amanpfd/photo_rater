import datetime
import json
import logging
import math
import os
import re
from typing import Optional

import ollama

from config import (
    DEFAULT_MAX_DIMENSION,
    DEFAULT_SUBSCORE,
    DEFAULT_VISION_MODEL,
    FALLBACK_VISION_MODELS,
    GENERATE_TIMEOUT_SECONDS,
    GENERATION_TEMPERATURE,
    MAX_TARGET_CUE_LENGTH,
    OLLAMA_HOST,
    POST_READY_THRESHOLD,
    SYSTEM_PROMPT,
)
from models import HealthCheckResponse, PhotoEvaluationResult, TechnicalBreakdown
from utils import preprocess_and_encode_image

logger = logging.getLogger(__name__)


def _clamp_score(value, default=DEFAULT_SUBSCORE, lo=0.0, hi=10.0) -> float:
    """Safely coerce a model-returned score to a float in [lo, hi]."""
    if value is None:
        return default
    try:
        val = float(value)
        if math.isnan(val) or math.isinf(val):
            return default
        return max(lo, min(hi, val))
    except (TypeError, ValueError):
        return default


def _sanitize_cue(cue: str) -> str:
    """Sanitizes user target cue string to prevent prompt injection and limit length."""
    return cue.strip().replace("\n", " ")[:MAX_TARGET_CUE_LENGTH]


def _error_result(
    file_path: str,
    file_name: str,
    summary: str,
    action_tip: str,
    error_detail: Optional[str] = None,
) -> PhotoEvaluationResult:
    """Returns a PhotoEvaluationResult with success=False and error context."""
    return PhotoEvaluationResult(
        file_path=file_path,
        file_name=file_name,
        success=False,
        error=error_detail or summary,
        contains_target_person=False,
        overall_rating=0.0,
        is_post_ready=False,
        technical_breakdown=TechnicalBreakdown(
            facial_clarity_score=0.0,
            attractiveness_score=0.0,
            lighting_quality_score=0.0,
            composition_score=0.0,
            key_technical_flaws=[summary],
        ),
        unbiased_summary=summary,
        actionable_improvements=action_tip,
        processed_at=datetime.datetime.now().isoformat(),
    )


class OllamaEvaluator:

    def __init__(self, host: str = OLLAMA_HOST):
        self.host = host.rstrip("/")

    def get_client(self, timeout: Optional[float] = GENERATE_TIMEOUT_SECONDS) -> ollama.Client:
        return ollama.Client(host=self.host, timeout=timeout)

    def check_health(self) -> HealthCheckResponse:
        try:
            client = self.get_client(timeout=10.0)
            models_res = client.list()

            # Handle object vs dict models response
            raw_models = (
                models_res.get("models", [])
                if isinstance(models_res, dict)
                else getattr(models_res, "models", [])
            )

            model_names = []
            for m in raw_models:
                if isinstance(m, dict):
                    name = m.get("name") or m.get("model")
                else:
                    name = getattr(m, "name", None) or getattr(m, "model", None)
                if name:
                    model_names.append(name)

            # Prioritize gemma4 / gemma / vision models
            rec_model = DEFAULT_VISION_MODEL
            for m in model_names:
                if "gemma4" in m.lower():
                    rec_model = m
                    break

            if rec_model == DEFAULT_VISION_MODEL and model_names:
                for m in model_names:
                    if any(
                        v_kw in m.lower()
                        for v_kw in ["gemma", "vision", "vl", "minicpm", "llava"]
                    ):
                        rec_model = m
                        break

            return HealthCheckResponse(
                status="online",
                ollama_connected=True,
                ollama_host=self.host,
                available_models=model_names,
                recommended_model=rec_model,
            )
        except Exception as e:
            logger.exception("Health check failed for Ollama at %s", self.host)
            return HealthCheckResponse(
                status="offline",
                ollama_connected=False,
                ollama_host=self.host,
                available_models=[],
                error=f"Could not connect to Ollama service at '{self.host}': {str(e)}",
            )

    def _extract_and_parse_json(self, response_text: str) -> dict:
        """Extracts JSON structure from model output text and parses it."""
        text = response_text.strip()

        # Remove markdown code fencing if present
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

        # Direct JSON load attempt
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Regex fallback to find outermost {...}
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            json_str = match.group(0)
            try:
                return json.loads(json_str)
            except json.JSONDecodeError:
                pass

        raise ValueError(
            f"Failed to extract valid JSON from response: {response_text[:300]}..."
        )

    def analyze_photo(
        self,
        file_path: str,
        target_cue: Optional[str] = None,
        model_name: Optional[str] = None,
        max_dimension: int = DEFAULT_MAX_DIMENSION,
    ) -> PhotoEvaluationResult:
        file_name = os.path.basename(file_path)
        selected_model = model_name or DEFAULT_VISION_MODEL

        # Step 1: Preprocess and downscale image
        try:
            _, b64_img = preprocess_and_encode_image(
                file_path, max_dimension=max_dimension
            )
        except (FileNotFoundError, OSError) as e:
            logger.exception("Could not read image %s", file_name)
            return _error_result(
                file_path,
                file_name,
                f"Could not read image: {e}",
                "Check that the file path is correct and the file isn't corrupted.",
                error_detail=str(e),
            )

        # Step 2: Build prompt
        user_prompt = "Perform an objective aesthetic and technical evaluation of this image."
        if target_cue and target_cue.strip():
            user_prompt += f"\nTARGET PERSON IDENTIFIER CUE: Focus your evaluation on the person matching '{_sanitize_cue(target_cue)}'."
        user_prompt += "\nReturn your response ONLY in strict JSON format as instructed in system prompt."

        client = self.get_client(timeout=GENERATE_TIMEOUT_SECONDS)

        # Step 3: Ollama generation & parse call
        try:
            logger.info("Sending generation request to Ollama model '%s' for '%s'...", selected_model, file_name)
            response = client.generate(
                model=selected_model,
                system=SYSTEM_PROMPT,
                prompt=user_prompt,
                images=[b64_img],
                format="json",
                options={"temperature": GENERATION_TEMPERATURE},
            )

            raw_response_text = (
                response.get("response", "")
                if isinstance(response, dict)
                else getattr(response, "response", "")
            )
            logger.info("Ollama response received for '%s' (%d chars)", file_name, len(raw_response_text))

            parsed_json = self._extract_and_parse_json(raw_response_text)

        except (ollama.ResponseError, ConnectionError, TimeoutError, OSError) as e:
            logger.exception("Ollama connection/generation failed for %s", file_name)
            return _error_result(
                file_path,
                file_name,
                f"Could not reach Ollama or request timed out: {e}",
                "Check that the Ollama service is running, reachable, and the model is loaded.",
                error_detail=str(e),
            )
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            logger.exception("Failed to parse model response for %s", file_name)
            return _error_result(
                file_path,
                file_name,
                f"Model returned unparsable response: {e}",
                "The model may not support structured JSON output reliably; try a different model.",
                error_detail=str(e),
            )
        except Exception as e:
            err_msg = str(e)
            summary_msg = f"Analysis failed for {file_name}: {err_msg}"
            action_tip = (
                "Check Ollama service connection, model selection, or image corruption."
            )

            if "unknown model architecture" in err_msg or "mllama" in err_msg:
                summary_msg = f"Model Architecture Error for '{selected_model}': installed Ollama version doesn't support this model's vision architecture."
                action_tip = (
                    "Upgrade Ollama from https://ollama.com to support vision models."
                )
            elif "llama-server binary not found" in err_msg or "llama-server" in err_msg:
                summary_msg = f"Non-vision model selected ('{selected_model}'): this model is text-only."
                action_tip = "Select a vision-capable model (e.g. 'llama3.2-vision', 'llava') or update Ollama."

            logger.exception("Unhandled error analyzing %s", file_name)
            return _error_result(
                file_path, file_name, summary_msg, action_tip, error_detail=err_msg
            )

        # Step 4: Extract and clamp all scores
        tb_data = parsed_json.get("technical_breakdown", {})
        facial_score = _clamp_score(tb_data.get("facial_clarity_score"))

        attract_raw = tb_data.get("attractiveness_score")
        if attract_raw is None:
            attract_raw = tb_data.get("facial_clarity_score")
        attract_score = _clamp_score(attract_raw, default=facial_score)

        lighting_score = _clamp_score(tb_data.get("lighting_quality_score"))
        composition_score = _clamp_score(tb_data.get("composition_score"))

        tech_breakdown = TechnicalBreakdown(
            facial_clarity_score=facial_score,
            attractiveness_score=attract_score,
            lighting_quality_score=lighting_score,
            composition_score=composition_score,
            key_technical_flaws=tb_data.get("key_technical_flaws", []),
        )

        overall = _clamp_score(parsed_json.get("overall_rating"))
        min_subscore = min(facial_score, attract_score, lighting_score, composition_score)
        fallback_post_ready = (
            overall >= POST_READY_THRESHOLD
            and facial_score >= 7.5
            and min_subscore >= 5.5
        )

        return PhotoEvaluationResult(
            file_path=file_path,
            file_name=file_name,
            success=True,
            contains_target_person=bool(parsed_json.get("contains_target_person", True)),
            main_subject_details=str(
                parsed_json.get("main_subject_details", "Primary subject evaluated")
            ),
            overall_rating=overall,
            is_post_ready=bool(
                parsed_json.get("is_post_ready", fallback_post_ready)
            ),
            technical_breakdown=tech_breakdown,
            unbiased_summary=str(
                parsed_json.get("unbiased_summary", "Evaluation complete.")
            ),
            actionable_improvements=str(
                parsed_json.get("actionable_improvements", "No specific edits required.")
            ),
            processed_at=datetime.datetime.now().isoformat(),
        )

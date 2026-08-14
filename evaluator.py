import datetime
import json
import os
import re
from typing import Optional

import ollama

from config import DEFAULT_VISION_MODEL, FALLBACK_VISION_MODELS, OLLAMA_HOST, SYSTEM_PROMPT
from models import HealthCheckResponse, PhotoEvaluationResult, TechnicalBreakdown
from utils import preprocess_and_encode_image


class OllamaEvaluator:

    def __init__(self, host: str = OLLAMA_HOST):
        self.host = host.rstrip("/")

    def get_client(self) -> ollama.Client:
        return ollama.Client(host=self.host)

    def check_health(self) -> HealthCheckResponse:
        try:
            client = self.get_client()
            models_res = client.list()

            # Handle object vs dict models response
            raw_models = models_res.get("models", []) if isinstance(models_res, dict) else getattr(models_res, "models", [])
            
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
                    if any(v_kw in m.lower() for v_kw in ["gemma", "vision", "vl", "minicpm", "llava"]):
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

        raise ValueError(f"Failed to extract valid JSON from response: {response_text[:300]}...")

    def analyze_photo(
        self,
        file_path: str,
        target_cue: Optional[str] = None,
        model_name: Optional[str] = None,
        max_dimension: int = 1024,
    ) -> PhotoEvaluationResult:
        file_name = os.path.basename(file_path)
        selected_model = model_name or DEFAULT_VISION_MODEL

        # Preprocess and downscale image to optimize GPU memory & payload speed
        _, b64_img = preprocess_and_encode_image(
            file_path, max_dimension=max_dimension
        )

        user_prompt = "Perform an objective aesthetic and technical evaluation of this image."
        if target_cue and target_cue.strip():
            user_prompt += f"\nTARGET PERSON IDENTIFIER CUE: Focus your evaluation on the person matching '{target_cue.strip()}'."

        user_prompt += "\nReturn your response ONLY in strict JSON format as instructed in system prompt."

        client = self.get_client()

        try:
            response = client.generate(
                model=selected_model,
                system=SYSTEM_PROMPT,
                prompt=user_prompt,
                images=[b64_img],
                format="json",
                options={
                    "temperature": 0.1, # Low temperature for precise calibrated scoring
                },
            )

            raw_response_text = response.get("response", "") if isinstance(response, dict) else getattr(response, "response", "")
            
            parsed_json = self._extract_and_parse_json(raw_response_text)

            # Ensure technical_breakdown is formatted
            tb_data = parsed_json.get("technical_breakdown", {})
            tech_breakdown = TechnicalBreakdown(
                facial_clarity_score=float(tb_data.get("facial_clarity_score", 5.0)),
                attractiveness_score=float(tb_data.get("attractiveness_score", tb_data.get("facial_clarity_score", 5.0))),
                lighting_quality_score=float(tb_data.get("lighting_quality_score", 5.0)),
                composition_score=float(tb_data.get("composition_score", 5.0)),
                key_technical_flaws=tb_data.get("key_technical_flaws", []),
            )

            overall = float(parsed_json.get("overall_rating", 5.0))
            overall = max(0.0, min(10.0, overall))

            result = PhotoEvaluationResult(
                file_path=file_path,
                file_name=file_name,
                contains_target_person=bool(parsed_json.get("contains_target_person", True)),
                main_subject_details=str(parsed_json.get("main_subject_details", "Primary subject evaluated")),
                overall_rating=overall,
                is_post_ready=bool(parsed_json.get("is_post_ready", overall >= 7.5)),
                technical_breakdown=tech_breakdown,
                unbiased_summary=str(parsed_json.get("unbiased_summary", "Evaluation complete.")),
                actionable_improvements=str(parsed_json.get("actionable_improvements", "No specific edits required.")),
                processed_at=datetime.datetime.now().isoformat(),
            )
            return result

        except Exception as e:
            err_msg = str(e)
            action_tip = "Check Ollama service connection, model selection, or image corruption."
            summary_msg = f"Analysis failed for {file_name}: {err_msg}"

            if "unknown model architecture" in err_msg or "mllama" in err_msg:
                summary_msg = f"Model Architecture Error for '{selected_model}': Your installed version of Ollama does not support this model's vision architecture."
                action_tip = "FIX: Upgrade Ollama to the latest version from https://ollama.com to support vision models."
            elif "llama-server binary not found" in err_msg or "llama-server" in err_msg:
                summary_msg = f"Non-Vision Model Selected ('{selected_model}'): This model is text-only and cannot process images in Ollama."
                action_tip = "FIX: Select a vision-capable model in Ollama (e.g. 'llama3.2-vision' or 'llava') or update Ollama from https://ollama.com."

            # Fallback error structure so queue item doesn't crash batch flow
            return PhotoEvaluationResult(
                file_path=file_path,
                file_name=file_name,
                contains_target_person=False,
                overall_rating=0.0,
                is_post_ready=False,
                technical_breakdown=TechnicalBreakdown(
                    facial_clarity_score=0.0,
                    lighting_quality_score=0.0,
                    composition_score=0.0,
                    key_technical_flaws=[f"Ollama Error: {err_msg}"],
                ),
                unbiased_summary=summary_msg,
                actionable_improvements=action_tip,
                processed_at=datetime.datetime.now().isoformat(),
            )

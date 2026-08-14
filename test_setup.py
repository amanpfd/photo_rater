import os
from PIL import Image, ImageDraw

from evaluator import OllamaEvaluator
from utils import export_results_to_csv_bytes, scan_local_directory


def create_test_images():
    test_dir = os.path.join(os.path.dirname(__file__), "test_photos")
    os.makedirs(test_dir, exist_ok=True)

    # 1. Sample Portrait
    img1 = Image.new("RGB", (1200, 1600), color="#1e293b")
    draw1 = ImageDraw.Draw(img1)
    # Head and shoulders outline
    draw1.ellipse([450, 400, 750, 700], fill="#fbcfe8", outline="#f472b6", width=4) # Head
    draw1.rectangle([350, 700, 850, 1200], fill="#38bdf8") # Torso
    img1.save(os.path.join(test_dir, "portrait_sample.jpg"), quality=90)

    # 2. Sample Landscape
    img2 = Image.new("RGB", (1920, 1080), color="#0f172a")
    draw2 = ImageDraw.Draw(img2)
    draw2.rectangle([0, 500, 1920, 1080], fill="#059669") # Field
    draw2.ellipse([1400, 150, 1600, 350], fill="#fbbf24") # Sun
    img2.save(os.path.join(test_dir, "landscape_sample.jpg"), quality=90)

    # 3. Sample Sunset
    img3 = Image.new("RGB", (1080, 1080), color="#854d0e")
    draw3 = ImageDraw.Draw(img3)
    draw3.rectangle([0, 400, 1080, 1080], fill="#991b1b")
    img3.save(os.path.join(test_dir, "sunset_sample.jpg"), quality=90)

    return test_dir


def run_tests():
    print("--- 1. Generating Test Images ---")
    test_dir = create_test_images()
    print(f"Created sample test photos in: {test_dir}")

    print("\n--- 2. Testing Ollama Health Check ---")
    evaluator = OllamaEvaluator()
    health = evaluator.check_health()
    print(f"Health Status: {health.status}")
    print(f"Ollama Connected: {health.ollama_connected}")
    print(f"Available Models: {health.available_models}")
    print(f"Recommended Model: {health.recommended_model}")

    print("\n--- 3. Testing Local Directory Scanner ---")
    norm_path, images = scan_local_directory(test_dir)
    print(f"Scanned directory: {norm_path}")
    print(f"Found {len(images)} images:")
    for img in images:
        print(f"  - {img.file_name} ({img.file_size_bytes} bytes)")

    print("\n--- 4. Testing CSV Exporter ---")
    mock_results = [
        {
            "file_name": "portrait_sample.jpg",
            "file_path": os.path.join(test_dir, "portrait_sample.jpg"),
            "contains_target_person": True,
            "overall_rating": 8.5,
            "is_post_ready": True,
            "technical_breakdown": {
                "facial_clarity_score": 8.8,
                "lighting_quality_score": 8.2,
                "composition_score": 8.5,
                "key_technical_flaws": ["Minor background shadow"],
            },
            "unbiased_summary": "Strong facial focus and vibrant colors.",
            "actionable_improvements": "Slight crop to left frame.",
            "processed_at": "2026-08-15T00:00:00",
        }
    ]
    csv_bytes = export_results_to_csv_bytes(mock_results)
    print(f"Generated CSV ({len(csv_bytes)} bytes)")
    print(csv_bytes.decode("utf-8"))

    print("\n--- 5. Testing Ollama Vision Inference on portrait_sample.jpg ---")
    if health.ollama_connected and health.recommended_model:
        img_path = os.path.join(test_dir, "portrait_sample.jpg")
        print(f"Running inference with model '{health.recommended_model}' on {img_path}...")
        try:
            eval_res = evaluator.analyze_photo(
                file_path=img_path,
                target_cue="person shape in pink and blue",
                model_name=health.recommended_model,
            )
            print("Inference Result:")
            print(f"  Overall Score: {eval_res.overall_rating}")
            print(f"  Post Ready: {eval_res.is_post_ready}")
            print(f"  Contains Target: {eval_res.contains_target_person}")
            print(f"  Summary: {eval_res.unbiased_summary}")
            print(f"  Improvements: {eval_res.actionable_improvements}")
        except Exception as e:
            print(f"Inference error: {e}")

    print("\n[SUCCESS] Verification script completed successfully!")


if __name__ == "__main__":
    run_tests()

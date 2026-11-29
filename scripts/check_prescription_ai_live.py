"""Explicit live provider check with a synthetic image; never reads patient data."""
import argparse
from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))


def fictional_image():
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1100, 650), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=30)
    lines = ["RECETA FICTICIA - SOLO PRUEBA ACADEMICA", "Sin paciente ni datos personales",
             "Medicamento: MUESTRA DEMO A", "Dosis: TEXTO DEMOSTRATIVO",
             "Horarios: 08:00 y 20:00", "Fecha de inicio: 2026-11-22"]
    for index, line in enumerate(lines):
        draw.text((35, 40 + index * 80), line, fill="black", font=font)
    output = BytesIO()
    image.save(output, "JPEG", quality=90)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Make one real Gemini request using a fictional image.")
    args = parser.parse_args()
    if not args.live:
        parser.error("Add --live to authorize one real provider request; no request was sent.")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from portal.prescription_ai.config import configuration
    from portal.prescription_ai.errors import ExtractionError
    from portal.prescription_ai.provider import extract

    evidence = {"executedUtc": datetime.now(timezone.utc).isoformat(),
                "scope": "real Gemini provider; synthetic image, no Android/Firebase end-to-end assertion",
                "networkAttempted": False, "status": "failed"}
    started = time.monotonic()
    try:
        config = configuration()
        evidence["model"] = config.model
        jpeg = fictional_image()
        evidence["networkAttempted"] = True
        result = extract(config, jpeg)
        evidence["result"] = result
        if result["draft"]["horarios"] == ["08:00", "20:00"] and result["draft"]["medicamento"] and result["draft"]["dosis"]:
            evidence["status"] = "passed"
        else:
            evidence["errorCode"] = "FIXTURE_REQUIRES_REVIEW"
    except ExtractionError as error:
        evidence["errorCode"] = error.code
        evidence["message"] = error.message
    evidence["seconds"] = round(time.monotonic() - started, 2)
    output = ROOT / "build/ci/prescription-ai-live.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    print(f"Evidence: {output}")
    return 0 if evidence["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())

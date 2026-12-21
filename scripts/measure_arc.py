"""Estimate a known visible circular boundary in local 16:9 stills and clips."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

WIDTH, HEIGHT = 960, 540
APEX, EDGE = 0.50, 0.6713
POSITION_TOLERANCE = 0.02
TEMPORAL_TOLERANCE = 0.01


def measure(gray):
    height, width = gray.shape
    cols = np.linspace(width * 0.06, width * 0.94, 89).astype(int)
    sag = height * (EDGE - APEX)
    radius = ((width / 2) ** 2 + sag ** 2) / (2 * sag)
    y_target = height * APEX + radius - np.sqrt(radius ** 2 - (cols + 0.5 - width / 2) ** 2)
    centers = np.rint(y_target).astype(int)
    window = round(height * 0.06)
    rows = centers[None, :] + np.arange(-window, window + 1)[:, None]
    # Absolute vertical contrast covers both light and dark reference variants.
    contrast = np.abs(gray[rows + 2, cols] - gray[rows - 2, cols])
    best = np.argmax(contrast, axis=0)
    indices = np.arange(len(cols))
    visible = contrast[best, indices] >= 14
    coverage = float(np.mean(visible))
    result = {"coverage": round(coverage, 3)}
    if coverage < 0.70:
        return result | {"status": "review", "reason": "insufficient_visible_edge"}
    offsets = rows[best, indices][visible] - y_target[visible]
    median = float(np.median(offsets))
    p90 = float(np.quantile(np.abs(offsets), 0.9))
    residual = float(np.quantile(np.abs(offsets - median), 0.9))
    return result | {
        "status": "within_tolerance" if p90 <= height * POSITION_TOLERANCE else "outside_tolerance",
        "median_shift_y_pct": round(100 * median / height, 3),
        "p90_abs_error_y_pct": round(100 * p90 / height, 3),
        "p90_after_translation_y_pct": round(100 * residual / height, 3),
    }


def audit(path, interval):
    if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        with Image.open(path) as image:
            if abs(image.width / image.height - 16 / 9) > 0.01:
                raise ValueError(f"Expected 16:9 image: {path.name}")
            gray = image.convert("L").resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
            return {"file": path.name, **measure(np.asarray(gray, dtype=np.float32))}
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
               "-vf", f"fps=1/{interval},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease",
               "-pix_fmt", "gray", "-threads:v", "1", "-f", "rawvideo", "pipe:1"]
    dimensions = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                          "-show_entries", "stream=width,height", "-of", "json", str(path)])
    stream = json.loads(dimensions)["streams"][0]
    if abs(stream["width"] / stream["height"] - 16 / 9) > 0.001:
        raise ValueError(f"Expected 16:9 clip: {path.name}")
    # Match the exact working raster once the source aspect is verified.
    command[command.index("-vf") + 1] = f"fps=1/{interval},scale={WIDTH}:{HEIGHT}"
    evidence = []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        while raw := proc.stdout.read(WIDTH * HEIGHT):
            if len(raw) != WIDTH * HEIGHT:
                raise ValueError(f"Incomplete decoded frame: {path.name}")
            gray = np.frombuffer(raw, dtype=np.uint8).reshape(HEIGHT, WIDTH).astype(np.float32)
            evidence.append({"sample_index": len(evidence), **measure(gray)})
        if proc.wait() or not evidence:
            raise ValueError(f"Could not decode sampled video: {path.name}")
    shifts = [r["median_shift_y_pct"] for r in evidence if "median_shift_y_pct" in r]
    spread = round(max(shifts) - min(shifts), 3) if len(shifts) >= 2 else None
    status = "review"
    if any(r["status"] == "outside_tolerance" for r in evidence) or (
        spread is not None and spread > 100 * TEMPORAL_TOLERANCE
    ):
        status = "outside_tolerance"
    elif len(shifts) == len(evidence) and spread is not None:
        status = "within_tolerance"
    return {"file": path.name, "status": status, "sample_interval_s": interval,
            "shift_range_y_pct": spread, "samples": evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--interval", default=0.25, type=float)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if not 0.05 <= args.interval <= 1:
        parser.error("Use an interval from 0.05 to 1 second.")
    results = [audit(source, args.interval) for source in args.inputs]
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

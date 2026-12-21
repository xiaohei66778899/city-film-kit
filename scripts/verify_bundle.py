"""交付校验：逐个文件算 SHA256、读 ffprobe、完整解码，并和预期规格逐项比对。

用法示例：
    python -X utf8 verify_bundle.py --spec 交付规格.json --out-dir 验收输出 文件1 文件2 ...

交付规格.json 形如：
    {"一弧见三门峡_无字版.mp4": {"width": 1280, "height": 720, "fps": "30/1",
                                 "frames": 870, "has_audio": true},
     "封面_16x9_1920x1080.jpg": {"width": 1920, "height": 1080}}

任何一项不符，脚本以非零码退出，并写明哪一项不过。
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

VIDEO_SUFFIX = {".mp4", ".mov", ".mkv", ".webm"}
IMAGE_SUFFIX = {".jpg", ".jpeg", ".png", ".webp"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def probe(path):
    output = subprocess.check_output([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format",
        "-of", "json", str(path),
    ])
    return json.loads(output)


def full_decode(path):
    result = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                             "-i", str(path), "-f", "null", "-"],
                            capture_output=True, text=True)
    return result.returncode == 0, result.stderr.strip()


def image_size(path):
    output = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height", "-of", "json", str(path),
    ])
    stream = json.loads(output)["streams"][0]
    return int(stream["width"]), int(stream["height"])


def inspect(path):
    record = {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}
    if path.suffix.lower() in VIDEO_SUFFIX:
        info = probe(path)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
        record.update({
            "kind": "video",
            "codec": video["codec_name"],
            "width": int(video["width"]),
            "height": int(video["height"]),
            "fps": video["avg_frame_rate"],
            "frames": int(video.get("nb_read_frames", 0)),
            "pix_fmt": video.get("pix_fmt", ""),
            "duration": round(float(info["format"]["duration"]), 3),
            "has_audio": audio is not None,
            "audio_hz": int(audio["sample_rate"]) if audio else 0,
            "audio_channels": int(audio["channels"]) if audio else 0,
        })
        ok, message = full_decode(path)
        record["decode_ok"] = ok
        record["decode_note"] = message[:200]
    elif path.suffix.lower() in IMAGE_SUFFIX:
        width, height = image_size(path)
        ok, note = full_decode(path)
        record.update({"kind": "image", "width": width, "height": height, "decode_ok": ok, "decode_note": note})
    else:
        record.update({"kind": "other", "decode_ok": True})
    return record


def compare(record, expected):
    problems = []
    for key, want in expected.items():
        if key not in record:
            problems.append(f"{key} 无法读取")
            continue
        if record[key] != want:
            problems.append(f"{key} 实际 {record[key]} ≠ 预期 {want}")
    if not record.get("decode_ok"):
        problems.append(f"完整解码失败：{record.get('decode_note', '')}")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--spec", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8")) if args.spec else {}
    if args.spec and (len({p.name for p in args.files}) != len(args.files) or set(spec) != {p.name for p in args.files}):
        raise SystemExit("规格与实际文件名集合不一致，检查漏交、重名或额外文件")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    records, failures = [], []
    for path in args.files:
        path = path.resolve(strict=True)
        record = inspect(path)
        problems = compare(record, spec.get(path.name, {}))
        record["problems"] = problems
        records.append(record)
        if problems:
            failures.append((path.name, problems))

    fields = ["file", "kind", "bytes", "sha256", "codec", "width", "height", "fps",
              "frames", "pix_fmt", "duration", "has_audio", "audio_hz", "audio_channels",
              "decode_ok", "problems"]
    csv_path = args.out_dir / "交付清单_SHA256.csv"
    if csv_path.exists():
        raise SystemExit(f"输出已存在，拒绝覆盖：{csv_path}")
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for record in records:
            row = dict(record)
            row["problems"] = "；".join(record["problems"])
            writer.writerow(row)
    json_path = args.out_dir / "交付验收记录.json"
    json_path.write_text(json.dumps({"records": records}, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    print(json.dumps({"csv": str(csv_path), "json": str(json_path),
                      "checked": len(records), "failed": len(failures)},
                     ensure_ascii=False, indent=2))
    for name, problems in failures:
        print(f"未通过：{name} → " + "；".join(problems), file=sys.stderr)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()

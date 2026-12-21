"""Render a frame-based 16:9 hard-cut timeline, using an explicit source for each slot."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile


def probe(file, count=False):
    command = ["ffprobe", "-v", "error"]
    if count:
        command += ["-count_frames"]
    return json.loads(subprocess.check_output(
        command + ["-show_streams", "-show_format", "-of", "json", str(file)]
    ))


def source_file(base, value):
    file = (base / value).resolve(strict=True)
    if not file.is_relative_to(base) or not file.is_file():
        raise ValueError(f"Expected a local file: {file}")
    return file


def render(plan_file, output):
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("Choose a new .mp4 output path.")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    fps, width, height = (plan[k] for k in ("fps", "width", "height"))
    if fps not in (24, 25, 30, 50, 60) or (width, height) not in ((1280, 720), (1920, 1080), (3840, 2160)):
        raise ValueError("Use supported integer fps and 720p, 1080p or UHD output.")
    base = plan_file.resolve().parent
    music = source_file(base, plan["audio"])
    shots = plan["shots"]
    if not 1 <= len(shots) <= 32:
        raise ValueError("Specify 1 to 32 shots.")
    command = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-filter_complex_threads", "2"]
    filters, source_info = [], []
    previous_end = 0
    for index, shot in enumerate(shots):
        start, end, source_start = (shot[k] for k in ("from_frame", "to_frame", "source_start_frame"))
        if any(type(value) is not int for value in (start, end, source_start)):
            raise ValueError("All boundaries must be integers.")
        if start != previous_end or end <= start or source_start < 0:
            raise ValueError("The timeline must be positive and contiguous from frame zero.")
        clip = source_file(base, shot["source"])
        stream = next(s for s in probe(clip)["streams"] if s["codec_type"] == "video")
        if abs(stream["width"] / stream["height"] - 16 / 9) > 0.01:
            raise ValueError(f"Normalize the source framing first: {clip.name}")
        source_info.append({"shot": shot["id"], "file": clip.name,
                            "width": stream["width"], "height": stream["height"],
                            "source_rate": stream["avg_frame_rate"],
                            "range_in_playlist_frames": [start, end]})
        command += ["-threads", "2", "-i", str(clip)]
        filters.append(
            f"[{index}:v]fps={fps},trim=start_frame={source_start}:end_frame={source_start + end - start},"
            f"setpts=PTS-STARTPTS,scale={width}:{height}:flags=lanczos,setsar=1,format=yuv420p[v{index}]"
        )
        previous_end = end
    duration = previous_end / fps
    if float(probe(music)["format"]["duration"]) + 0.001 < duration:
        raise ValueError("Music is shorter than the timeline.")
    command += ["-i", str(music)]
    filters.append("".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[v]")
    gain = float(plan.get("audio_gain_db", 0))
    if not -24 <= gain <= 12:
        raise ValueError("Audio gain must be between -24 dB and 12 dB.")
    audio_filter = f"[{len(shots)}:a]atrim=duration={duration:.9f},asetpts=PTS-STARTPTS"
    if gain:
        audio_filter += f",volume={gain}dB,alimiter=limit=0.84:level=0:latency=1"
    filters.append(audio_filter + "[a]")
    video_label = "v"
    for index, overlay in enumerate(plan.get("overlays", [])):
        start, end, fade = (float(overlay[k]) for k in ("start_s", "end_s", "fade_s"))
        if not 0 <= start < end <= duration or not 0 < fade <= (end - start) / 2:
            raise ValueError("Overlay timing must fit the timeline with non-overlapping fades.")
        image = source_file(base, overlay["source"])
        command += ["-framerate", str(fps), "-loop", "1", "-i", str(image)]
        overlay_stream = len(shots) + 1 + index
        if overlay.get("fit_to_canvas", False):
            overlay_size = f"scale={width}:{height}:flags=lanczos,"
        else:
            overlay_size = ""
        filters.append(
            f"[{overlay_stream}:v]{overlay_size}format=yuva420p,fade=t=in:st={start}:d={fade}:alpha=1,"
            f"fade=t=out:st={end - fade}:d={fade}:alpha=1[title{index}]"
        )
        next_label = f"titled{index}"
        filters.append(
            f"[{video_label}][title{index}]overlay=0:0:shortest=1:"
            f"enable='between(t,{start},{end})'[{next_label}]"
        )
        video_label = next_label
    if output.is_symlink():raise ValueError("Do not use a symbolic link as output")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        candidate = Path(temporary) / "render.mp4"
        subprocess.run(command + [
            "-filter_complex", ";".join(filters), "-map", f"[{video_label}]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-threads:v", "4",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-ar", "48000",
            "-b:a", "320k", "-movflags", "+faststart", str(candidate),
        ], check=True)
        info = probe(candidate, count=True)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        if int(video["nb_read_frames"]) != previous_end or video["avg_frame_rate"] != f"{fps}/1":
            raise ValueError("Encoded frame count or frame rate differs from the timeline.")
        # Verify each source range independently since concat alone can mask a short input.
        for shot, source in zip(shots, source_info):
            last_frame = shot["source_start_frame"] + shot["to_frame"] - shot["from_frame"]
            clip = source_file(base, shot["source"])
            result = subprocess.check_output([
                "ffmpeg", "-nostdin", "-v", "error", "-i", str(clip), "-an", "-vf",
                f"fps={fps},trim=start_frame={last_frame - 1}:end_frame={last_frame}",
                "-f", "framemd5", "pipe:1",
            ], text=True)
            if not any(line and not line.startswith("#") for line in result.splitlines()):
                raise ValueError(f"Source excerpt is too short: {source['file']}")
        audio = next(s for s in info["streams"] if s["codec_type"]=="audio")
        if abs(float(audio["duration"])-duration)>1/fps:
            raise ValueError("Audio out of sync")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(candidate),"-f","null","-"],check=True)
        os.link(candidate, output)
    return {"sources": source_info, "expected_frames": previous_end, "probe": info}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(render(args.plan, args.output), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""给已锁定的画面母版加地名字幕、片尾落款和独立混音，输出有字成片。

用法示例：
    python -X utf8 finish_master.py 画面母版.mp4 混音.wav 片尾落款.png 地名.ass \
        输出_有字版.mp4 --size 1080 --frames 870 --title "一弧见三门峡" --artist "玉哥"

硬校验：
- 画面母版帧数与帧率必须等于 --frames 和 30 fps，否则拒绝输出。
- 输出文件必须不存在，绝不覆盖。
- 编码后重新数帧并完整解码，任何一项不过就报错。
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from render_cut import probe


def picture_frames(file):
    stream = next(s for s in probe(file, count=True)["streams"] if s["codec_type"] == "video")
    return int(stream["nb_read_frames"]), stream["avg_frame_rate"]


def finish_video(picture, music, overlay, places, output, width, height, expected,
                 title, artist, tail_seconds):
    actual, rate = picture_frames(picture)
    if actual != expected or rate != "30/1":
        raise ValueError(f"画面母版为 {actual} 帧、{rate}，预期 {expected} 帧、30 fps。")
    output = output.resolve()
    if output.exists():
        raise ValueError(f"输出已存在，请换一个文件名：{output}")

    duration = expected / 30
    title_start = duration - tail_seconds + .12
    filtergraph = (
        f"[0:v]setsar=1,scale={width}:{height}:flags=lanczos,ass=filename=places.ass[main];"
        f"[1:v]scale={width}:{height}:flags=lanczos,format=yuva420p,"
        f"fade=t=in:st={title_start:.4f}:d=0.26:alpha=1[title];"
        f"[main][title]overlay=0:0:shortest=1:enable='gte(t,{title_start:.4f})'[video];"
        f"[2:a]atrim=duration={duration:.9f},asetpts=PTS-STARTPTS[audio]"
    )
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        temp = Path(temp)
        (temp / "places.ass").write_bytes(places.read_bytes())
        candidate = temp / "final.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-filter_complex_threads", "2",
            "-i", str(picture.resolve(strict=True)),
            "-loop", "1", "-framerate", "30", "-i", str(overlay.resolve(strict=True)),
            "-i", str(music.resolve(strict=True)),
            "-filter_complex", filtergraph, "-map", "[video]", "-map", "[audio]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-threads:v", "6",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
            "-metadata", f"title={title}", "-metadata", f"artist={artist}",
            "-movflags", "+faststart", str(candidate),
        ], cwd=temp, check=True)
        if picture_frames(candidate) != (expected, "30/1"):
            raise ValueError("编码后的帧数或帧率与母版不一致。")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                        "-i", str(candidate), "-f", "null", "-"], check=True)
        candidate.rename(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("picture", "music", "title_image", "places", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--size", choices=("720", "1080", "2160"), required=True)
    parser.add_argument("--frames", type=int, required=True)
    parser.add_argument("--title", default="")
    parser.add_argument("--artist", default="")
    parser.add_argument("--tail-seconds", type=float, default=3.5)
    args = parser.parse_args()
    dimensions = {"720": (1280, 720), "1080": (1920, 1080), "2160": (3840, 2160)}[args.size]
    print(finish_video(args.picture, args.music, args.title_image, args.places,
                       args.output, *dimensions, args.frames,
                       args.title, args.artist, args.tail_seconds))

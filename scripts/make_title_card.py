"""生成片尾落款用的透明标题板（PNG），供 finish_master.py 叠加。

用法示例：
    python -X utf8 make_title_card.py --out-dir 字幕 --height 1080 \
        --title "一弧见三门峡" --subtitle "一眼千年 · 一见三门峡" --credit "玉哥 · 宣传老家河南"

输出 closing-1080.png（透明底）。标题放在画面上部留白区，不压弧线与主体。
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FALLBACK_SERIF = [
    r"C:\Windows\Fonts\NotoSerifSC-VF.ttf",
    r"C:\Windows\Fonts\SourceHanSerifSC-Regular.otf",
    r"C:\Windows\Fonts\simsun.ttc",
]
FALLBACK_SANS = [
    r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
    r"C:\Windows\Fonts\SourceHanSansSC-Regular.otf",
    r"C:\Windows\Fonts\msyh.ttc",
]


def pick(requested, fallbacks):
    for item in ([requested] if requested else fallbacks):
        if item and Path(item).is_file():
            return Path(item)
    raise SystemExit("找不到可用字体，请用 --serif 或 --sans 指定字体文件。")


def weighted_font(path, size, weight):
    font = ImageFont.truetype(str(path), size)
    try:
        axes = font.get_variation_axes()
        font.set_variation_by_axes([
            weight if axis["name"] in (b"Weight", "Weight") else axis["default"]
            for axis in axes
        ])
    except Exception:
        pass
    return font


def centered_line(draw, width, y, message, font, tracking, color):
    advances = [draw.textlength(char, font=font) for char in message]
    x = (width - sum(advances) - (len(message) - 1) * tracking) / 2
    for char, advance in zip(message, advances):
        draw.text((x, y), char, fill=color, font=font, anchor="ls")
        x += advance + tracking


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out-dir", type=Path, required=True)
    cli.add_argument("--height", type=int, choices=(1080, 2160), default=1080)
    cli.add_argument("--title", required=True)
    cli.add_argument("--subtitle", default="")
    cli.add_argument("--credit", default="")
    cli.add_argument("--serif", default="")
    cli.add_argument("--sans", default="")
    cli.add_argument("--ink", default="31,29,25")
    cli.add_argument("--accent", default="86,61,42")
    args = cli.parse_args()

    serif = pick(args.serif, FALLBACK_SERIF)
    sans = pick(args.sans, FALLBACK_SANS)
    height = args.height
    width = height * 16 // 9
    scale = height // 1080
    ink = tuple(int(value) for value in args.ink.split(",")) + (255,)
    accent = tuple(int(value) for value in args.accent.split(",")) + (255,)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    target = args.out_dir / f"closing-{height}.png"
    if target.exists():
        raise SystemExit(f"输出已存在，拒绝覆盖：{target}")

    plate = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(plate)
    centered_line(draw, width, round(height * .235), args.title,
                  weighted_font(serif, 90 * scale, 570), 6 * scale, ink)
    if args.subtitle:
        centered_line(draw, width, round(height * .330), args.subtitle,
                      weighted_font(serif, 46 * scale, 530), 3 * scale, ink)
    if args.credit:
        centered_line(draw, width, round(height * .405), args.credit,
                      weighted_font(sans, 26 * scale, 480), 3 * scale, accent)
    plate.save(target)
    print(f"{target}  {width}x{height}")


if __name__ == "__main__":
    main()

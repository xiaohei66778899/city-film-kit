"""从一张画面生成 16:9 与 3:4 两张封面，并做尺寸自检。

用法示例：
    python -X utf8 make_covers.py --frame 封面源.png --title-cn "一弧见三门峡" \
        --title-en "一眼千年 · 一见三门峡" --eyebrow "玉哥 / 宣传老家河南" \
        --footer "三门峡 · AI 影像创作" --align left --out-dir 输出目录 --basename 封面

规则：
- 输出文件必须不存在，绝不覆盖已有封面。
- 16:9 封面把标题放在弧线以上的留白区，左对齐时主标题默认不超过画面 38% 宽度，不压中线附近的主体。
- 3:4 封面默认 fit 模式：整幅画面等比缩放不裁切，标题区在画面下方，弧线与主体都不会被切到。
- crop 模式铺满画面，只在画面上部约 30% 是干净留白时使用，否则标题会压到主体。
- 画面为 AI 生成时，默认在右下角加“AI生成”角标，符合《人工智能生成合成内容标识办法》。
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

FALLBACK_FONTS = [
    r"C:\Windows\Fonts\NotoSerifSC-VF.ttf",
    r"C:\Windows\Fonts\SourceHanSerifSC-Regular.otf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
]
INK = (14, 19, 28)
PAPER = (249, 240, 223)
SOFT = (214, 205, 188)


def pick_font(requested):
    for item in ([requested] if requested else FALLBACK_FONTS):
        if item and Path(item).is_file():
            return Path(item)
    raise SystemExit("找不到可用的中文字体，请用 --font 指定字体文件路径。")


def load_font(path, size, weight="Regular"):
    font = ImageFont.truetype(str(path), size)
    try:
        names = [entry.decode() if isinstance(entry, bytes) else entry
                 for entry in font.get_variation_names()]
    except Exception:
        names = []
    for candidate in (weight, "Regular", "Medium"):
        if candidate in names:
            try:
                font.set_variation_by_name(candidate)
                break
            except Exception:
                continue
    return font


def text_width(draw, text, font, spacing):
    if not text:
        return 0
    return sum(draw.textlength(char, font=font) for char in text) + spacing * (len(text) - 1)


def draw_line(draw, x, y, text, font, fill, spacing, stroke=0, stroke_fill=None):
    for char in text:
        draw.text((x, y), char, font=font, fill=fill,
                  stroke_width=stroke, stroke_fill=stroke_fill)
        x += draw.textlength(char, font=font) + spacing
    return x


def draw_block(draw, args, fonts, anchor_x, top, align, stroke):
    """画眉题、细线、主标题、副标题，返回块高度。"""
    y = top
    if args.eyebrow:
        draw_line(draw, anchor_x, y, args.eyebrow, fonts["eyebrow"], SOFT, 6, stroke, INK)
        y += fonts["eyebrow"].size + 26
        draw.line([(anchor_x, y), (anchor_x + 100, y)], fill=SOFT, width=3)
        y += 30
    if align == "center":
        width = text_width(draw, args.title_cn, fonts["title"], fonts["title_spacing"])
        draw_line(draw, anchor_x - width / 2, y, args.title_cn, fonts["title"], PAPER,
                  fonts["title_spacing"], stroke, INK)
    else:
        draw_line(draw, anchor_x, y, args.title_cn, fonts["title"], PAPER,
                  fonts["title_spacing"], stroke, INK)
    y += fonts["title"].size + 34
    if args.title_en:
        if align == "center":
            width = text_width(draw, args.title_en, fonts["sub"], 10)
            draw_line(draw, anchor_x - width / 2, y, args.title_en, fonts["sub"], SOFT, 10, stroke, INK)
        else:
            draw_line(draw, anchor_x, y, args.title_en, fonts["sub"], SOFT, 10, stroke, INK)
        y += fonts["sub"].size + 20
    return y


def add_ai_label(image, text, font_path):
    if not text:
        return
    draw = ImageDraw.Draw(image, "RGBA")
    font = load_font(font_path, max(20, image.height // 45))
    width = text_width(draw, text, font, 2)
    pad = max(8, image.height // 90)
    box = (image.width - width - pad * 3, image.height - font.size - pad * 3,
           image.width - pad, image.height - pad)
    draw.rectangle(box, fill=(0, 0, 0, 150))
    draw_line(draw, box[0] + pad, box[1] + pad / 2, text, font, (255, 255, 255, 235), 2)


def add_footer(image, text, font_path, align):
    if not text:
        return
    draw = ImageDraw.Draw(image, "RGBA")
    font = load_font(font_path, max(22, image.height // 42))
    margin = max(40, image.width // 22)
    y = image.height - margin - font.size
    if align == "center":
        width = text_width(draw, text, font, 6)
        draw_line(draw, image.width / 2 - width / 2, y, text, font, SOFT, 6, 2, INK)
    else:
        draw_line(draw, margin, y, text, font, SOFT, 6, 2, INK)


def source_image(frame, frame_index):
    frame = frame.resolve(strict=True)
    if frame.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return Image.open(frame).convert("RGB")
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp) / "frame.png"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(frame),
            "-vf", f"select=eq(n\\,{frame_index})", "-frames:v", "1", str(target),
        ], check=True)
        if not target.is_file():
            raise SystemExit(f"无法从视频取出第 {frame_index} 帧：{frame}")
        return Image.open(target).convert("RGB")


def fit_cover(image, size, anchor="center"):
    width, height = size
    scale = max(width / image.width, height / image.height)
    resized = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    left = (resized.width - width) // 2
    if anchor == "top":
        top = 0
    elif anchor == "bottom":
        top = resized.height - height
    else:
        top = (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def top_shade(canvas, rows, strength):
    shade = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shade)
    for row in range(rows):
        alpha = int(strength * (1 - row / rows) ** 1.6)
        draw.line([(0, row), (canvas.width, row)], fill=(0, 0, 0, alpha))
    return Image.alpha_composite(canvas.convert("RGBA"), shade)


def cover_fill(image):
    strip = image.crop((0, 0, image.width, max(1, image.height // 12))).resize((1, 1))
    red, green, blue = strip.getpixel((0, 0))[:3]
    return tuple(int(value * 0.35) for value in (red, green, blue))


def font_set(font_path, args, scale, max_width):
    """主标题按可用宽度自动缩字号，保证不压到画面中线附近的主体。"""
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    size = max(24, round((args.title_size or 150) * scale))
    while True:
        font = load_font(font_path, size, args.weight)
        spacing = max(2, round(size * args.title_spacing / 150))
        if text_width(probe, args.title_cn, font, spacing) <= max_width or size <= 28:
            break
        size -= 4
    return {
        "eyebrow": load_font(font_path, max(20, round(30 * scale))),
        "title": font,
        "title_spacing": spacing,
        "sub": load_font(font_path, max(20, round((args.sub_size or 44) * scale))),
    }


def build_landscape(image, args, font_path):
    canvas = top_shade(fit_cover(image, (1920, 1080)), 430, 150)
    draw = ImageDraw.Draw(canvas)
    limit = args.title_max_width or (0.38 if args.align == "left" else 0.80)
    fonts = font_set(font_path, args, 1.0, 1920 * limit)
    margin = 88
    anchor = 960 if args.align == "center" else margin
    draw_block(draw, args, fonts, anchor, 96 if args.align == "center" else 88, args.align, 2)
    add_footer(canvas, args.footer, font_path, args.align)
    add_ai_label(canvas, args.ai_label, font_path)
    return canvas.convert("RGB")


def build_portrait_fit(image, args, font_path):
    width, height = 1080, 1440
    canvas = Image.new("RGB", (width, height), cover_fill(image))
    scaled = image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)
    top = 190
    canvas.paste(scaled, (0, top))
    draw = ImageDraw.Draw(canvas)
    limit = args.title_max_width or (0.80 if args.align == "left" else 0.86)
    fonts = font_set(font_path, args, 0.78, width * limit)
    margin = 72
    anchor = width / 2 if args.align == "center" else margin
    draw_block(draw, args, fonts, anchor, top + scaled.height + 110, args.align, 0)
    add_footer(canvas, args.footer, font_path, args.align)
    add_ai_label(canvas, args.ai_label, font_path)
    return canvas


def build_portrait_crop(image, args, font_path):
    width, height = 1080, 1440
    canvas = top_shade(fit_cover(image, (width, height), args.crop_anchor), 620, 175)
    draw = ImageDraw.Draw(canvas)
    limit = args.title_max_width or (0.80 if args.align == "left" else 0.86)
    fonts = font_set(font_path, args, 0.80, width * limit)
    margin = 72
    anchor = width / 2 if args.align == "center" else margin
    draw_block(draw, args, fonts, anchor, 120, args.align, 2)
    add_footer(canvas, args.footer, font_path, args.align)
    add_ai_label(canvas, args.ai_label, font_path)
    return canvas.convert("RGB")


def save(image, path, quality):
    if path.exists():
        raise SystemExit(f"输出已存在，拒绝覆盖：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, quality=quality, subsampling=0)
    with Image.open(path) as check:
        if check.size != image.size:
            raise SystemExit(f"写出的封面尺寸与预期不符：{path}")
    return {"file": str(path), "width": image.size[0], "height": image.size[1],
            "bytes": path.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame", type=Path, required=True, help="封面源图或视频")
    parser.add_argument("--frame-index", type=int, default=0, help="源为视频时取第几帧")
    parser.add_argument("--title-cn", required=True)
    parser.add_argument("--title-en", default="")
    parser.add_argument("--eyebrow", default="", help="眉题，例如 玉哥 / 宣传老家河南")
    parser.add_argument("--footer", default="", help="左下或居中落款")
    parser.add_argument("--align", choices=("left", "center"), default="left")
    parser.add_argument("--weight", default="Regular", help="可变字体的字重名")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--basename", default="封面")
    parser.add_argument("--font", default="")
    parser.add_argument("--portrait-mode", choices=("fit", "crop"), default="fit")
    parser.add_argument("--crop-anchor", choices=("center", "top", "bottom"), default="center")
    parser.add_argument("--title-max-width", type=float, default=0.0,
                        help="主标题可用宽度占画面宽度的比例，0 表示按对齐方式取默认值")
    parser.add_argument("--title-size", type=int, default=0)
    parser.add_argument("--sub-size", type=int, default=0)
    parser.add_argument("--title-spacing", type=int, default=18)
    parser.add_argument("--ai-label", default="AI生成")
    parser.add_argument("--quality", type=int, default=95)
    args = parser.parse_args()

    font_path = pick_font(args.font)
    image = source_image(args.frame, args.frame_index)
    portrait = (build_portrait_fit if args.portrait_mode == "fit" else build_portrait_crop)
    results = [
        save(build_landscape(image, args, font_path),
             args.out_dir / f"{args.basename}_16x9_1920x1080.jpg", args.quality),
        save(portrait(image, args, font_path),
             args.out_dir / f"{args.basename}_3x4_1080x1440.jpg", args.quality),
    ]
    print(json.dumps({"font": str(font_path), "source": str(args.frame),
                      "align": args.align, "portrait_mode": args.portrait_mode,
                      "covers": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

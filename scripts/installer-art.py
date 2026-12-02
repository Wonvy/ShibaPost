#!/usr/bin/env python3
"""安装包的图片和图标：Windows 安装程序（NSIS、MSI）的侧边图、页眉图，以及安装程序图标。

基于 src-tauri/app-icon.png 生成 24 位 RGB BMP（NSIS/WiX 仅支持 24 位 BMP）。
默认只生成四张安装界面配图；传入 `--ico` 时才会按当前应用图标重新生成 `setup.ico`。

    py scripts/installer-art.py
    py scripts/installer-art.py --ico
"""

import argparse
import math
import os
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(__file__), "..")
ICON_SRC = os.path.join(ROOT, "src-tauri", "app-icon.png")
OUT = os.path.join(ROOT, "src-tauri", "installer")
SS = 4  # 超采样倍数

# 与柴犬暖橙色应用图标呼应的配色
TOP = (0xFF, 0xA7, 0x3B)
BOTTOM = (0xDC, 0x5C, 0x14)
WHITE = (255, 255, 255)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(round(lerp(x, y, t)) for x, y in zip(c1, c2))


def load_trimmed_icon():
    """读取应用图标并按有效透明边界裁剪，避免外围透明留白导致缩放后偏小。"""
    im = Image.open(ICON_SRC).convert("RGBA")
    alpha = im.split()[3]
    bbox = alpha.point(lambda a: 255 if a >= 8 else 0).getbbox()
    return im.crop(bbox) if bbox else im


def fit_icon(icon_rgba, box_size, padding_ratio=0.0):
    """把裁剪后的图标等比居中放进 box_size×box_size 的透明画布。"""
    pad = box_size * padding_ratio
    avail = max(1, round(box_size - 2 * pad))
    w, h = icon_rgba.size
    scale = min(avail / w, avail / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    resized = icon_rgba.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (box_size, box_size), (0, 0, 0, 0))
    canvas.paste(resized, ((box_size - nw) // 2, (box_size - nh) // 2), resized)
    return canvas


def gradient_bg(w, h, c1=TOP, c2=BOTTOM, glow=(0.2, 0.05, 1.0, 0.32)):
    """生成斜向渐变背景，左上角叠加一层柔光。"""
    img = Image.new("RGBA", (w, h), (*c1, 255))
    px = img.load()
    x0, y0, x1, y1 = 0.15 * w, 0.0, 0.85 * w, float(h)
    dx, dy = x1 - x0, y1 - y0
    length = dx * dx + dy * dy
    gx, gy, gr, ga = glow
    for j in range(h):
        for i in range(w):
            t = min(1.0, max(0.0, ((i - x0) * dx + (j - y0) * dy) / length))
            c = mix(c1, c2, t)
            d = math.hypot(i / w - gx, j / h - gy) / gr
            if d < 0.6:
                a = ga * max(0.0, 1.0 - d / 0.6)
                c = mix(c, WHITE, a)
            px[i, j] = (*c, 255)
    return img


def draw_rounded_lines(canvas, lines):
    """按 SS 倍超采样抗锯齿绘制圆头横线：lines = [(x0, x1, y, width, color, alpha), ...]。"""
    w, h = canvas.size
    overlay = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for x0, x1, y, width, color, alpha in lines:
        r = (width * SS) / 2
        fill = (*color, round(255 * alpha))
        lx0, lx1, ly = x0 * SS, x1 * SS, y * SS
        draw.rectangle([lx0, ly - r, lx1, ly + r], fill=fill)
        draw.ellipse([lx0 - r, ly - r, lx0 + r, ly + r], fill=fill)
        draw.ellipse([lx1 - r, ly - r, lx1 + r, ly + r], fill=fill)
    down = overlay.resize((w, h), Image.Resampling.LANCZOS)
    return Image.alpha_composite(canvas, down)


def build_side_panel(w, h, icon_rgba):
    """暖橙渐变的侧边图：上方居中白色圆角卡片内嵌图标，下方三条白色装饰线。"""
    bg = gradient_bg(w, h)
    size = min(w * 0.50, 88)
    lx, ly = (w - size) / 2, h * 0.22
    radius = size * 0.23

    # 柔和阴影 + 白色圆角卡片（超采样绘制后缩小）
    card = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    shadow = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle(
        [lx * SS, (ly + 4) * SS, (lx + size) * SS, (ly + size + 4) * SS],
        radius=radius * SS,
        fill=(110, 35, 0, 95),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=5 * SS))
    card = Image.alpha_composite(card, shadow)
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        [lx * SS, ly * SS, (lx + size) * SS, (ly + size) * SS],
        radius=radius * SS,
        fill=(*WHITE, 255),
    )
    card_small = card.resize((w, h), Image.Resampling.LANCZOS)
    bg = Image.alpha_composite(bg, card_small)

    # 卡片内嵌入新图标
    icon_box = max(1, round(size * 0.80))
    fitted = fit_icon(icon_rgba, icon_box, padding_ratio=0.02)
    ix = round(lx + (size - icon_box) / 2)
    iy = round(ly + (size - icon_box) / 2)
    bg.paste(fitted, (ix, iy), fitted)

    # 下方三条装饰线
    y_start = ly + size + h * 0.13
    lines = []
    for i, (frac, alpha) in enumerate(((0.62, 0.34), (0.46, 0.24), (0.30, 0.16))):
        lw = w * frac
        lines.append(((w - lw) / 2, (w + lw) / 2, y_start + i * 14, 5.0, WHITE, alpha))
    bg = draw_rounded_lines(bg, lines)
    return bg.convert("RGB")


def build_header(w, h, logo_size, icon_rgba):
    """白底页眉/横幅：右侧放置图标，左侧是三条淡暖橙色装饰线。"""
    canvas = Image.new("RGBA", (w, h), (*WHITE, 255))
    pad = (h - logo_size) / 2
    fitted = fit_icon(icon_rgba, logo_size, padding_ratio=0.02)
    ix = round(w - logo_size - pad)
    iy = round(pad)
    canvas.paste(fitted, (ix, iy), fitted)

    y0 = h / 2 - 9
    lines = []
    for i, (frac, alpha) in enumerate(((0.42, 0.24), (0.30, 0.17), (0.18, 0.11))):
        lw = (w - logo_size - pad * 3) * frac / 0.42
        x1 = w - logo_size - pad * 2
        lines.append((x1 - lw, x1, y0 + i * 9, 3.2, BOTTOM, alpha))
    canvas = draw_rounded_lines(canvas, lines)
    return canvas.convert("RGB")


def build_setup_ico(path, icon_rgba):
    """可选：从 app-icon.png 重新生成多尺寸 setup.ico。"""
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base = fit_icon(icon_rgba, 512, padding_ratio=0.06)
    base.save(path, format="ICO", sizes=sizes)


def main():
    parser = argparse.ArgumentParser(description="Generate ShibaPost Windows installer images.")
    parser.add_argument("--ico", action="store_true", help="Also regenerate setup.ico from app-icon.png")
    args = parser.parse_args()

    os.makedirs(OUT, exist_ok=True)
    icon_rgba = load_trimmed_icon()

    # NSIS：欢迎页和完成页的侧边图 164×314，页眉 150×57
    build_side_panel(164, 314, icon_rgba).save(os.path.join(OUT, "nsis-sidebar.bmp"), format="BMP")
    build_header(150, 57, 44, icon_rgba).save(os.path.join(OUT, "nsis-header.bmp"), format="BMP")

    # MSI：横幅 493×58，对话框背景 493×312（左侧 164 宽暖橙区域，右侧纯白留给文字）
    build_header(493, 58, 44, icon_rgba).save(os.path.join(OUT, "msi-banner.bmp"), format="BMP")
    dialog = Image.new("RGB", (493, 312), WHITE)
    dialog.paste(build_side_panel(164, 312, icon_rgba), (0, 0))
    dialog.save(os.path.join(OUT, "msi-dialog.bmp"), format="BMP")

    if args.ico:
        build_setup_ico(os.path.join(OUT, "setup.ico"), icon_rgba)

    print("written to", os.path.normpath(OUT))


if __name__ == "__main__":
    main()

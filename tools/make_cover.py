#!/usr/bin/env python3
"""Gera as imagens de capa a partir dos tiles (gtadb.org, CC BY 4.0) e dos locais.

assets/cover.jpg: mapa + marcadores, sem texto (card da página inicial).
assets/og.jpg:    igual, com título e crédito (pré-visualização ao compartilhar).

Uso: make_cover.py   (rodar depois de build.py)
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TILES = ROOT / "tiles/day"
OUT_W, OUT_H = 1200, 630
ZOOM = 6
SUPERSAMPLE = 2.333  # recorta em z6 e reduz: mais nítido que usar o z5 direto
CENTER = (-600, 300)  # metros no jogo: Vice City e Vice Beach
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
COLORS = {
    "hotel": "#e8590c", "food": "#f59f00", "shop": "#d6336c", "transport": "#1971c2", "leisure": "#9c36b5",
    "public": "#c92a2a", "landmark": "#2f9e44", "residential": "#495057", "industry": "#795548",
}


def to_px(x: float, y: float, zoom: int) -> tuple:
    scale = 256 * 2 ** zoom / 32768
    return (x + 16384) * scale, (16384 - y) * scale


def render_map() -> tuple:
    crop_w, crop_h = round(OUT_W * SUPERSAMPLE), round(OUT_H * SUPERSAMPLE)
    cx, cy = to_px(*CENTER, ZOOM)
    left, top = round(cx - crop_w / 2), round(cy - crop_h / 2)
    canvas = Image.new("RGB", (crop_w, crop_h), (47, 144, 176))
    for tx in range(left // 256, (left + crop_w) // 256 + 1):
        for ty in range(top // 256, (top + crop_h) // 256 + 1):
            tile = TILES / str(ZOOM) / str(tx) / f"{ty}.jpg"
            if tile.exists():
                canvas.paste(Image.open(tile), (tx * 256 - left, ty * 256 - top))
    return canvas.resize((OUT_W, OUT_H), Image.LANCZOS), left, top


def draw_markers(img: Image.Image, left: int, top: int) -> None:
    places = json.loads((ROOT / "data/places.json").read_text(encoding="utf-8"))["places"]
    draw = ImageDraw.Draw(img)
    for p in places:
        color = COLORS.get(p["cat"])
        if not color:
            continue
        px, py = to_px(p["x"], p["y"], ZOOM)
        x, y = (px - left) / SUPERSAMPLE, (py - top) / SUPERSAMPLE
        if 0 <= x < OUT_W and 0 <= y < OUT_H:
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color, outline="white", width=2)


def add_text(img: Image.Image, total: int) -> Image.Image:
    # Gradiente escuro à esquerda para o texto ficar legível sobre o mapa.
    shade = Image.new("L", (OUT_W, 1))
    for x in range(OUT_W):
        shade.putpixel((x, 0), max(0, int(232 * (1 - x / (OUT_W * 0.72)))))
    overlay = Image.new("RGB", (OUT_W, OUT_H), (8, 20, 32))
    img = Image.composite(overlay, img, shade.resize((OUT_W, OUT_H)))

    draw = ImageDraw.Draw(img)
    title = ImageFont.truetype(FONT_BOLD, 68)
    sub = ImageFont.truetype(FONT_REGULAR, 30)
    small = ImageFont.truetype(FONT_REGULAR, 18)
    draw.text((64, 190), "Mapa interativo", font=title, fill="white")
    draw.text((64, 268), "de GTA VI", font=title, fill="#ffd43b")
    draw.text((66, 372), f"{total:,} locais de Leonida".replace(",", "."), font=sub, fill="#e9ecef")
    draw.text((66, 414), "busca, filtros e lugares da vida real", font=sub, fill="#ced4da")
    draw.text((OUT_W - 16, OUT_H - 14), "Mapa: gtadb.org (CC BY 4.0)", font=small, fill="white", anchor="rs",
              stroke_width=2, stroke_fill="#000000")
    return img


def main() -> None:
    img, left, top = render_map()
    draw_markers(img, left, top)
    img.save(ROOT / "assets/cover.jpg", quality=84, optimize=True, progressive=True)
    total = len(json.loads((ROOT / "data/places.json").read_text(encoding="utf-8"))["places"])
    add_text(img, total).save(ROOT / "assets/og.jpg", quality=84, optimize=True, progressive=True)
    print("assets/cover.jpg e assets/og.jpg gerados")


if __name__ == "__main__":
    main()

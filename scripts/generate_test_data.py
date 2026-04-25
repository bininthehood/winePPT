"""Generate 100-row wine test dataset (xlsx + placeholder images).

Outputs:
  data/wines/test_list.xlsx       — 제품코드 / 와이너리명 / 제품명 / 빈티지 / 와인이미지 / 와이너리로고
  data/images/{wine_code}.png     — 와인 라벨 플레이스홀더
  data/logos/{winery_slug}.png    — 와이너리 로고 플레이스홀더
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WINES_DIR = DATA / "wines"
IMAGES_DIR = DATA / "images"
LOGOS_DIR = DATA / "logos"

# (winery, country_code, [(product_name, [vintages])])
WINERIES: list[tuple[str, str, list[tuple[str, list[int]]]]] = [
    ("Château Margaux", "FR", [
        ("Château Margaux Grand Vin", [2015, 2016, 2018, 2019]),
        ("Pavillon Rouge du Château Margaux", [2017, 2018]),
    ]),
    ("Château Lafite Rothschild", "FR", [
        ("Château Lafite Rothschild", [2014, 2016, 2018]),
        ("Carruades de Lafite", [2017, 2019]),
    ]),
    ("Château Latour", "FR", [
        ("Château Latour Grand Vin", [2014, 2015, 2016]),
        ("Les Forts de Latour", [2016, 2017]),
    ]),
    ("Château Mouton Rothschild", "FR", [
        ("Château Mouton Rothschild", [2015, 2016, 2018]),
        ("Le Petit Mouton", [2017, 2019]),
    ]),
    ("Domaine de la Romanée-Conti", "FR", [
        ("Romanée-Conti Grand Cru", [2017, 2018]),
        ("La Tâche Grand Cru", [2017, 2018, 2019]),
    ]),
    ("Opus One", "US", [
        ("Opus One", [2016, 2017, 2018, 2019]),
        ("Overture", [2020]),
    ]),
    ("Penfolds", "AU", [
        ("Penfolds Grange", [2016, 2017, 2018]),
        ("Penfolds Bin 389", [2019, 2020]),
        ("Penfolds Bin 707 Cabernet", [2018, 2019]),
    ]),
    ("Antinori", "IT", [
        ("Tignanello", [2018, 2019, 2020]),
        ("Solaia", [2018, 2019]),
        ("Antinori Chianti Classico Riserva", [2019, 2020]),
    ]),
    ("Tenuta San Guido", "IT", [
        ("Sassicaia", [2017, 2018, 2019]),
        ("Guidalberto", [2019, 2020]),
    ]),
    ("Ornellaia", "IT", [
        ("Ornellaia Bolgheri Superiore", [2018, 2019]),
        ("Le Serre Nuove dell'Ornellaia", [2019, 2020]),
    ]),
    ("Gaja", "IT", [
        ("Gaja Barbaresco", [2017, 2018, 2019]),
        ("Sperss Barolo", [2017, 2018]),
    ]),
    ("Vega Sicilia", "ES", [
        ("Vega Sicilia Único", [2011, 2012]),
        ("Valbuena 5°", [2017, 2018]),
    ]),
    ("Catena Zapata", "AR", [
        ("Catena Zapata Malbec Argentino", [2018, 2019]),
        ("Nicolás Catena Zapata", [2017, 2018]),
        ("Adrianna Vineyard Mundus Bacillus Terrae", [2018]),
    ]),
    ("Robert Mondavi Winery", "US", [
        ("Robert Mondavi Reserve Cabernet Sauvignon", [2017, 2018, 2019]),
        ("Robert Mondavi Napa Valley Fumé Blanc", [2020, 2021]),
    ]),
    ("Caymus Vineyards", "US", [
        ("Caymus Special Selection Cabernet", [2018, 2019]),
        ("Caymus Napa Valley Cabernet", [2019, 2020, 2021]),
    ]),
    ("Silver Oak", "US", [
        ("Silver Oak Alexander Valley Cabernet", [2017, 2018, 2019]),
        ("Silver Oak Napa Valley Cabernet", [2017, 2018]),
    ]),
    ("Moët & Chandon", "FR", [
        ("Dom Pérignon Vintage", [2012, 2013]),
        ("Moët & Chandon Brut Impérial", [None]),
    ]),
    ("Krug", "FR", [
        ("Krug Grande Cuvée", [None]),
        ("Krug Vintage", [2008, 2011]),
    ]),
    ("Veuve Clicquot", "FR", [
        ("Veuve Clicquot Yellow Label Brut", [None]),
        ("Veuve Clicquot La Grande Dame", [2012, 2015]),
    ]),
    ("Henschke", "AU", [
        ("Henschke Hill of Grace", [2016, 2017]),
        ("Henschke Mount Edelstone", [2018, 2019]),
    ]),
    ("Cloudy Bay", "NZ", [
        ("Cloudy Bay Sauvignon Blanc", [2021, 2022, 2023]),
        ("Cloudy Bay Pinot Noir", [2020, 2021]),
    ]),
    ("Viña Errázuriz", "CL", [
        ("Errázuriz Don Maximiano Founder's Reserve", [2018, 2019]),
        ("Errázuriz KAI", [2018, 2019]),
    ]),
    ("Concha y Toro", "CL", [
        ("Don Melchor Cabernet Sauvignon", [2018, 2019, 2020]),
        ("Almaviva", [2018, 2019]),
    ]),
    ("Marqués de Riscal", "ES", [
        ("Marqués de Riscal Reserva", [2018, 2019]),
        ("Marqués de Riscal Gran Reserva", [2015, 2016]),
        ("Barón de Chirel Reserva", [2017]),
    ]),
    ("Frescobaldi", "IT", [
        ("Frescobaldi Nipozzano Riserva", [2019, 2020]),
        ("Frescobaldi Mormoreto", [2018, 2019]),
        ("Frescobaldi CastelGiocondo Brunello", [2017, 2018]),
    ]),
]

# Stable color palette for placeholder images (deterministic per winery)
PALETTE = [
    ("#7B1E2C", "#F4E5C5"),  # bordeaux red / cream
    ("#1F3A5F", "#F0E6D2"),
    ("#3E5C3A", "#EFE4C8"),
    ("#5A2A82", "#F2E2C5"),
    ("#8B5A2B", "#F5EAD0"),
    ("#A23E48", "#F1E2C0"),
    ("#2E4A3D", "#EDDFC0"),
    ("#3B2C5C", "#F4E8CC"),
    ("#7C3E2A", "#F0E0BE"),
    ("#1E3A4C", "#EFE2C8"),
]


def slugify(name: str) -> str:
    """Make a filesystem-safe slug from a winery name."""
    n = unicodedata.normalize("NFKD", name)
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = n.lower()
    n = re.sub(r"[^a-z0-9]+", "_", n).strip("_")
    return n


def find_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_text(text: str, max_chars: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        candidate = (cur + " " + w).strip() if cur else w
        if len(candidate) <= max_chars:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_centered(draw: ImageDraw.ImageDraw, lines: list[str], font, fill, box: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    # measure
    line_heights = []
    line_widths = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_widths.append(bbox[2] - bbox[0])
        line_heights.append(bbox[3] - bbox[1])
    spacing = 6
    total_h = sum(line_heights) + spacing * (len(lines) - 1)
    y = y0 + (bh - total_h) // 2
    for line, lw, lh in zip(lines, line_widths, line_heights):
        x = x0 + (bw - lw) // 2
        draw.text((x, y), line, font=font, fill=fill)
        y += lh + spacing


def make_wine_image(path: Path, wine_name: str, vintage: int | None, palette_idx: int) -> None:
    bg, label_bg = PALETTE[palette_idx % len(PALETTE)]
    W, H = 600, 900
    img = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(img)
    # bottle silhouette: simple rounded rectangle as label
    label_box = (90, 280, 510, 720)
    draw.rectangle(label_box, fill=label_bg)
    # neck/cap accent
    draw.rectangle((230, 90, 370, 270), fill="#1A1A1A")
    # label content
    title_font = find_font(34)
    vintage_font = find_font(56)
    foot_font = find_font(22)
    name_lines = wrap_text(wine_name, 18)[:4]
    draw_centered(draw, name_lines, title_font, "#1A1A1A", (label_box[0] + 16, label_box[1] + 30, label_box[2] - 16, label_box[1] + 240))
    if vintage:
        draw_centered(draw, [str(vintage)], vintage_font, "#7B1E2C", (label_box[0], label_box[1] + 250, label_box[2], label_box[1] + 330))
    draw_centered(draw, ["TEST SAMPLE"], foot_font, "#777777", (label_box[0], label_box[3] - 60, label_box[2], label_box[3] - 20))
    img.save(path, "PNG", optimize=True)


def make_winery_logo(path: Path, winery_name: str, palette_idx: int) -> None:
    bg, fg = PALETTE[palette_idx % len(PALETTE)]
    W, H = 500, 500
    img = Image.new("RGB", (W, H), fg)
    draw = ImageDraw.Draw(img)
    # circular emblem
    margin = 40
    draw.ellipse((margin, margin, W - margin, H - margin), outline=bg, width=8)
    # inner thin ring
    draw.ellipse((margin + 18, margin + 18, W - margin - 18, H - margin - 18), outline=bg, width=2)
    title_font = find_font(34)
    sub_font = find_font(18)
    lines = wrap_text(winery_name, 14)[:3]
    draw_centered(draw, lines, title_font, bg, (margin + 30, margin + 60, W - margin - 30, H // 2 + 40))
    draw_centered(draw, ["EST. WINERY"], sub_font, bg, (margin, H // 2 + 50, W - margin, H // 2 + 90))
    img.save(path, "PNG", optimize=True)


def main() -> None:
    WINES_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    LOGOS_DIR.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "wines"
    ws.append(["제품코드", "와이너리명", "제품명", "빈티지", "와인이미지", "와이너리로고"])

    rows: list[tuple[str, str, str, int | None, str, str]] = []
    code_seq = 1

    for w_idx, (winery, country, products) in enumerate(WINERIES):
        w_slug = slugify(winery)
        logo_filename = f"{w_slug}.png"
        logo_path = LOGOS_DIR / logo_filename
        make_winery_logo(logo_path, winery, w_idx)

        for prod_name, vintages in products:
            for vintage in vintages:
                if len(rows) >= 100:
                    break
                wine_code = f"{country}{code_seq:04d}"
                code_seq += 1
                wine_filename = f"{wine_code}.png"
                wine_path = IMAGES_DIR / wine_filename
                make_wine_image(wine_path, prod_name, vintage, w_idx + (code_seq % 3))
                rows.append((wine_code, winery, prod_name, vintage, wine_filename, logo_filename))
            if len(rows) >= 100:
                break
        if len(rows) >= 100:
            break

    # If still under 100, top up by adding more vintages from earliest products
    if len(rows) < 100:
        i = 0
        while len(rows) < 100:
            winery, country, products = WINERIES[i % len(WINERIES)]
            w_slug = slugify(winery)
            prod_name, vintages = products[0]
            extra_vintage = (vintages[0] or 2010) - (1 + i // len(WINERIES))
            wine_code = f"{country}{code_seq:04d}"
            code_seq += 1
            wine_filename = f"{wine_code}.png"
            wine_path = IMAGES_DIR / wine_filename
            make_wine_image(wine_path, prod_name, extra_vintage, i)
            rows.append((wine_code, winery, prod_name, extra_vintage, wine_filename, f"{w_slug}.png"))
            i += 1

    rows = rows[:100]
    for r in rows:
        ws.append(list(r))

    # Column widths
    widths = {"A": 12, "B": 28, "C": 42, "D": 10, "E": 20, "F": 22}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    out_xlsx = WINES_DIR / "test_list.xlsx"
    wb.save(out_xlsx)

    print(f"OK: {out_xlsx}  rows={len(rows)}")
    print(f"     wine images : {IMAGES_DIR}  ({len(rows)} files)")
    unique_wineries = sorted({r[1] for r in rows})
    print(f"     winery logos: {LOGOS_DIR}  ({len(unique_wineries)} files)")


if __name__ == "__main__":
    main()

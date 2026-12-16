import io
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from xml.sax.saxutils import escape as _esc

import openpyxl
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

_FONTS_READY = False
_ZH, _KO = "Helvetica", "Helvetica"
_HANGUL = re.compile(r"[\u1100-\u11FF\u3130-\u318F\uAC00-\uD7AF]+")


def _register(name: str, files: List[str], windir: Path) -> str:
    for f in files:
        p = windir / "Fonts" / f
        if p.exists():
            for kwargs in ({"subfontIndex": 0}, {}):
                try:
                    pdfmetrics.registerFont(TTFont(name, str(p), **kwargs))
                    return name
                except Exception:
                    continue
    return "Helvetica"


def _get_cjk_font_name() -> str:
    """Registers Chinese and Korean fonts once. Returns the Chinese/Latin font name."""
    global _FONTS_READY, _ZH, _KO
    if not _FONTS_READY:
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        _ZH = _register("ZHFont", ["msyh.ttc", "simhei.ttf", "simsun.ttc"], windir)
        _KO = _register("KOFont", ["malgun.ttf", "malgunsl.ttf"], windir)
        _FONTS_READY = True
    return _ZH


def _mark(text: str) -> str:
    """Escapes text and wraps Hangul runs in the Korean font."""
    out = _esc(str(text or ""))
    if _KO == "Helvetica":
        return out
    return _HANGUL.sub(lambda m: f'<font name="{_KO}">{m.group(0)}</font>', out)


def _fit_image_dimensions(img_bytes: bytes, max_w: float, max_h: float) -> tuple[float, float]:
    with PILImage.open(io.BytesIO(img_bytes)) as im:
        orig_w, orig_h = im.size
    if orig_w <= 0 or orig_h <= 0:
        return max_w, max_h
    ratio = min(max_w / float(orig_w), max_h / float(orig_h))
    return max(1.0, orig_w * ratio), max(1.0, orig_h * ratio)


def sanitize_filename(name: str, fallback: str = "GrabFood_Menu") -> str:
    cleaned = re.sub(r'[\\/*?:"<>|]+', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("_. ")
    if cleaned.upper() in _RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned[:80] if cleaned else fallback


def generate_menu_pdf(
    restaurant_name: str,
    source_url: str,
    items: List[Dict[str, Any]],
    layout_mode: str = "Catalog Grid (2 per row)",
    notes: str = "",
) -> bytes:
    font_name = _get_cjk_font_name()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "StoreTitle", parent=styles["Heading1"], fontName=font_name, fontSize=16,
        leading=20, alignment=0, textColor=colors.HexColor("#111827"), spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "SubInfo", parent=styles["Normal"], fontName=font_name, fontSize=9,
        leading=12, alignment=0, textColor=colors.HexColor("#4B5563"), spaceAfter=8,
    )
    cat_style = ParagraphStyle(
        "CatHeading", parent=styles["Heading2"], fontName=font_name, fontSize=12,
        leading=16, alignment=0, textColor=colors.HexColor("#D70F64"),
        spaceBefore=10, spaceAfter=6,
    )
    item_title_style = ParagraphStyle(
        "ItemTitle", parent=styles["Normal"], fontName=font_name, fontSize=10,
        leading=13, alignment=0, textColor=colors.HexColor("#111827"),
    )
    desc_style = ParagraphStyle(
        "DescStyle", parent=styles["Normal"], fontName=font_name, fontSize=8.5,
        leading=11.5, alignment=0, textColor=colors.HexColor("#374151"),
    )

    story: List[Any] = [Paragraph(_mark(restaurant_name or "Menu"), title_style)]
    meta_parts = [f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"]
    if notes:
        meta_parts.append(notes)
    if source_url:
        meta_parts.append(source_url)
    story.append(Paragraph(_mark(" | ".join(meta_parts)), sub_style))

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for it in items:
        cat = str(it.get("category", "Menu") or "Menu").strip()
        grouped.setdefault(cat, []).append(it)

    is_grid = "Grid" in (layout_mode or "")

    for cat, cat_items in grouped.items():
        story.append(Paragraph(_mark(cat), cat_style))
        if is_grid:
            cards: List[Any] = []
            col_w = (A4[0] - 28 * mm - 6 * mm) / 2.0
            inner_w = col_w - 12 * mm
            max_photo_h = 36 * mm

            for it in cat_items:
                cell_parts: List[Any] = []
                img_bytes = it.get("image_bytes")
                if img_bytes:
                    try:
                        draw_w, draw_h = _fit_image_dimensions(
                            img_bytes, max_w=inner_w, max_h=max_photo_h
                        )
                        img = RLImage(io.BytesIO(img_bytes), width=draw_w, height=draw_h)
                        img.hAlign = "LEFT"
                        cell_parts.append(img)
                        cell_parts.append(Spacer(1, 3 * mm))
                    except Exception:
                        pass

                name_txt = it.get("food_name", "")
                price_txt = f" — {it.get('price', '')}" if it.get("price") else ""
                cell_parts.append(Paragraph(_mark(name_txt + price_txt), item_title_style))
                if it.get("description"):
                    cell_parts.append(Spacer(1, 1.5 * mm))
                    cell_parts.append(Paragraph(_mark(it["description"]), desc_style))

                card_tbl = Table([[cell_parts]], colWidths=[col_w])
                card_tbl.setStyle(
                    TableStyle(
                        [
                            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#F8C6DA")),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ]
                    )
                )
                cards.append(card_tbl)

            rows = []
            for i in range(0, len(cards), 2):
                left = cards[i]
                right = cards[i + 1] if i + 1 < len(cards) else ""
                rows.append([left, right])
            grid_tbl = Table(rows, colWidths=[col_w, col_w + 6 * mm], hAlign="LEFT")
            grid_tbl.setStyle(
                TableStyle(
                    [
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 2),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(grid_tbl)
        else:
            table_data: List[List[Any]] = [["Category", "Dish Name", "Price", "Description"]]
            for it in cat_items:
                table_data.append(
                    [
                        Paragraph(_mark(it.get("category", "Menu")), desc_style),
                        Paragraph(_mark(it.get("food_name", "")), item_title_style),
                        Paragraph(_mark(it.get("price", "")), desc_style),
                        Paragraph(_mark(it.get("description", "")), desc_style),
                    ]
                )
            list_tbl = Table(
                table_data,
                colWidths=[34 * mm, 62 * mm, 24 * mm, 62 * mm],
                repeatRows=1,
                hAlign="LEFT",
            )
            list_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D70F64")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), font_name),
                        ("FONTSIZE", (0, 0), (-1, 0), 9),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#F8C6DA")),
                        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(list_tbl)

    doc.build(story)
    return buf.getvalue()


def generate_assets_zip(
    restaurant_name: str,
    source_url: str,
    items: List[Dict[str, Any]],
) -> bytes:
    slug = sanitize_filename(restaurant_name, "Store")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Menu"
    ws.append(
        ["Category", "Food Name", "Price", "Description", "Photo File", "Image URL", "Review Note"]
    )

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, it in enumerate(items, start=1):
            photo_name = ""
            img_bytes = it.get("image_bytes")
            if img_bytes:
                item_slug = sanitize_filename(it.get("food_name", f"item_{idx}"), f"item_{idx}")
                photo_name = f"{idx:03d}_{item_slug}.jpg"
                zf.writestr(f"photos/{photo_name}", img_bytes)

            ws.append(
                [
                    it.get("category", "Menu"),
                    it.get("food_name", ""),
                    it.get("price", ""),
                    it.get("description", ""),
                    f"photos/{photo_name}" if photo_name else "",
                    it.get("image_url", ""),
                    it.get("review", ""),
                ]
            )

        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        zf.writestr(f"{slug}_Menu.xlsx", xlsx_buf.getvalue())

    return zip_buf.getvalue()

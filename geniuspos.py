import re
from typing import Any, Dict, List, Set, Tuple
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

RM_RE = re.compile(r"RM\s*\d{1,4}(?:\.\d{1,2})?", re.I)
NUM_RE = re.compile(r"\d{1,4}(?:\.\d{1,2})?")


def _encode_url(u: str, base: str) -> str:
    """Resolves relative URLs and percent-encodes spaces in the path."""
    u = urljoin(base, (u or "").strip())
    p = urlsplit(u)
    if not p.scheme.startswith("http"):
        return ""
    return urlunsplit((p.scheme, p.netloc, quote(p.path, safe="/%"), p.query, ""))


def parse_geniuspos_html(html: str, base_url: str, fallback_name: str):
    soup = BeautifulSoup(html or "", "html.parser")
    name = fallback_name
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        name = re.sub(r"\s+", " ", h1.get_text(" ", strip=True))[:80]

    items: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, str]] = set()

    for card in soup.select("div.main-product"):
        title_el = card.select_one(".main-item-text .item_count_font") or card.select_one(
            ".main-item-text"
        )
        if not title_el:
            continue
        for junk in title_el.select(".item_count_span"):
            junk.decompose()
        food = re.sub(r"\s+", " ", title_el.get_text(" ", strip=True))
        if not food or len(food) > 160:
            continue

        img = card.select_one("img.item-box-img") or card.find("img")
        img_url = ""
        if img:
            img_url = _encode_url(img.get("data-src") or img.get("src") or "", base_url)

        price = ""
        price_el = card.select_one(".main-price-text")
        if price_el:
            m = NUM_RE.search(price_el.get_text(" ", strip=True))
            if m:
                price = f"{float(m.group(0)):.2f}"
            price_el.extract()  # keep it out of the description

        desc_parts: List[str] = []
        for t in card.select(".text .mytext, .text h7"):
            txt = re.sub(r"\s+", " ", t.get_text(" ", strip=True))
            if txt and not RM_RE.fullmatch(txt):
                desc_parts.append(txt)

        if not price:
            m = re.search(r"\b\d{1,4}\.\d{2}\b", card.get_text(" ", strip=True))
            price = m.group(0) if m else ""

        cat = "Menu"
        hd = card.find_previous(
            lambda t: t.name in ("h2", "h3", "h4", "h5")
            or any("categ" in c.lower() for c in (t.get("class") or []))
        )
        if hd:
            ct = re.sub(r"\s+", " ", hd.get_text(" ", strip=True))
            if ct and len(ct) <= 80 and not RM_RE.search(ct):
                cat = ct

        key = (food.lower(), price)
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "include": True,
                "category": cat,
                "food_name": food,
                "price": price,
                "description": " ".join(desc_parts)[:300],
                "image_url": img_url,
                "image_bytes": None,
            }
        )
    return name, items

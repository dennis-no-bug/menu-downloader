import base64
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).resolve().parent / "assets"

# Generic fallback drawings (NOT official artwork).
# Put licensed files in assets\<role>.png (or webp/jpg/gif/svg) to override.
FALLBACK = {
    "runner": """<svg viewBox="0 0 90 64" xmlns="http://www.w3.org/2000/svg">
<rect x="4" y="10" width="26" height="24" rx="4" fill="#D70F64"/><rect x="8" y="14" width="18" height="4" rx="2" fill="#fff" opacity=".7"/>
<circle cx="52" cy="14" r="8" fill="#FFD7B5" stroke="#222" stroke-width="2"/><path d="M44 12 Q52 2 60 12" fill="#D70F64"/>
<path d="M40 24 L56 24 L62 40 L36 40 Z" fill="#2E2E2E"/><path d="M62 40 L80 40 L76 30" stroke="#222" stroke-width="3" fill="none"/>
<circle cx="22" cy="52" r="9" fill="#222"/><circle cx="22" cy="52" r="4" fill="#ccc"/><circle cx="72" cy="52" r="9" fill="#222"/><circle cx="72" cy="52" r="4" fill="#ccc"/>
<rect x="20" y="40" width="54" height="6" rx="3" fill="#D70F64"/></svg>""",
    "hero": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<ellipse cx="32" cy="40" rx="24" ry="18" fill="#fff"/><path d="M32 12 C30 20 34 24 32 30" stroke="#fff" stroke-width="4" fill="none"/>
<path d="M14 36 Q32 22 50 36" stroke="#F4B6D0" stroke-width="3" fill="none"/><circle cx="25" cy="42" r="2.5" fill="#222"/><circle cx="39" cy="42" r="2.5" fill="#222"/>
<path d="M28 48 Q32 52 36 48" stroke="#D70F64" stroke-width="2" fill="none"/></svg>""",
    "background": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<path d="M8 28 H56 Q54 52 32 54 Q10 52 8 28Z" fill="#D70F64"/><ellipse cx="32" cy="28" rx="24" ry="5" fill="#FFC2DA"/>
<path d="M20 24 Q24 10 28 24 M32 24 Q36 6 40 24" stroke="#999" stroke-width="2" fill="none"/>
<path d="M44 6 L58 30 M50 4 L62 26" stroke="#7A4A2B" stroke-width="3"/></svg>""",
    "done": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<rect x="10" y="18" width="44" height="38" rx="6" fill="#D70F64"/><path d="M18 18 Q32 2 46 18" stroke="#B50C53" stroke-width="4" fill="none"/>
<path d="M22 38 L30 46 L44 30" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "error": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<circle cx="32" cy="32" r="26" fill="#FFE3EE" stroke="#D70F64" stroke-width="3"/>
<path d="M22 22 L42 42 M42 22 L22 42" stroke="#D70F64" stroke-width="5" stroke-linecap="round"/></svg>""",
}

_MIMES = (
    ("png", "image/png"), ("webp", "image/webp"), ("jpg", "image/jpeg"),
    ("gif", "image/gif"), ("svg", "image/svg+xml"),
)


def asset_html(role: str, height: int = 56, extra_style: str = "") -> str:
    """<img> for assets/<role>.<ext> if present, else the role's fallback drawing."""
    for ext, mime in _MIMES:
        p = ASSETS / f"{role}.{ext}"
        if p.exists():
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return f'<img src="data:{mime};base64,{b64}" style="height:{height}px;{extra_style}"/>'
    svg = FALLBACK.get(role, FALLBACK["done"])
    return f'<div style="height:{height}px;width:{height * 1.3:.0f}px;{extra_style}">{svg}</div>'


CSS = """
<style>
.stApp {background:#FFF5F9;}
.block-container {padding-top:1.2rem; padding-bottom:2.5rem;}
h2, h3 {color:#D70F64;}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background:#D70F64; border-color:#D70F64; color:#fff; border-radius:999px; font-weight:700;}
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  background:#B50C53; border-color:#B50C53;}
.stButton > button, .stDownloadButton > button {border-radius:999px;}
[data-testid="stSidebar"] {background:#FFE3EE;}
.hero {background:linear-gradient(90deg,#D70F64,#FF4D94); color:#fff; padding:18px 24px;
  border-radius:18px; display:flex; align-items:center; gap:16px; margin-bottom:14px;
  box-shadow:0 6px 18px rgba(215,15,100,.25);}
.hero h1 {color:#fff; margin:0; font-size:1.8rem;}
.track {position:relative; height:72px; background:#fff; border:2px solid #FFC2DA;
  border-radius:999px; overflow:hidden;}
.fill {position:absolute; left:0; top:0; bottom:0; background:#D70F64; opacity:.12; transition:width .4s;}
.runner {position:absolute; top:6px; transition:left .4s; animation:bob .3s infinite alternate;}
.flag {position:absolute; right:14px; top:16px; font-size:30px; transition:transform .3s;}
.track.done .flag {transform:scale(1.35);}
.plabel {margin:4px 0 10px 6px; color:#7A2B4D; font-size:.9rem;}
@keyframes bob {from{transform:translateY(0) rotate(-2deg);} to{transform:translateY(-4px) rotate(2deg);}}
.bgdeco {position:fixed; z-index:0; pointer-events:none; opacity:.10;}
</style>
"""


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="bgdeco" style="right:20px;bottom:10px">{asset_html("background", 260)}</div>',
        unsafe_allow_html=True,
    )


def hero(title: str, sub: str) -> None:
    st.markdown(
        f'<div class="hero">{asset_html("hero", 64)}<div><h1>{title}</h1><div>{sub}</div></div></div>',
        unsafe_allow_html=True,
    )


def panda_progress(slot, frac: float, label: str) -> None:
    """Rider runs toward a home. Used by both the extract and download bars."""
    frac = max(0.0, min(1.0, frac))
    done = " done" if frac >= 1 else ""
    slot.markdown(
        f'<div class="track{done}"><div class="fill" style="width:{frac * 100:.1f}%"></div>'
        f'<div class="runner" style="left:calc((100% - 110px) * {frac:.4f})">'
        f'{asset_html("runner", 58)}</div><div class="flag">🏠</div></div>'
        f'<div class="plabel">{label} — {frac * 100:.0f}%</div>',
        unsafe_allow_html=True,
    )


def banner(role: str, text: str) -> None:
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:10px">{asset_html(role, 36)}<b>{text}</b></div>',
        unsafe_allow_html=True,
    )

import base64
import io
import json
import re
import traceback
import zipfile
from datetime import datetime
from html import escape as html_escape
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import quote_plus

import pandas as pd
import streamlit as st
from PIL import Image

import ui_theme
from pdf_exporter import generate_assets_zip, generate_menu_pdf, sanitize_filename
from scraper import run_grabfood_scrape

APP_DIR = Path(__file__).resolve().parent
CONFIG_FILE = APP_DIR / "user_settings.json"
MAX_LINKS = 10


def rm(price: str) -> str:
    m = re.search(r"\d{1,5}(?:\.\d{1,2})?", price or "")
    return f"RM {float(m.group(0)):.2f}" if m else (price or "")


def load_settings() -> Dict[str, Any]:
    defaults = {
        "pdf_layout": "Catalog Grid (2 per row)",
        "scroll_speed": "Standard (0.6s)",
        "download_images": True,
        "norm_rm": True,
    }
    if CONFIG_FILE.exists():
        try:
            defaults.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return defaults


def save_settings(data: Dict[str, Any]) -> None:
    CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def thumb_uri(item: Dict[str, Any]) -> str:
    """Small preview for the editor only. Cached on the item. Full photo stays untouched."""
    cached = item.get("_thumb")
    if cached is not None:
        return cached
    uri = ""
    raw = item.get("image_bytes")
    if raw:
        try:
            with Image.open(io.BytesIO(raw)) as im:
                im = im.convert("RGB")
                im.thumbnail((160, 160))
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=70)
            uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            uri = ""
    item["_thumb"] = uri
    return uri


def init_link_state() -> None:
    if "grab_links" not in st.session_state:
        st.session_state["grab_links"] = [""]
    for idx, val in enumerate(st.session_state["grab_links"]):
        w_key = f"grab_url_input_{idx}"
        if w_key not in st.session_state:
            st.session_state[w_key] = val


def sync_inputs_to_links(new_links: List[str]) -> None:
    capped = (new_links or [""])[:MAX_LINKS]
    st.session_state["grab_links"] = capped
    for key in list(st.session_state.keys()):
        if key.startswith("grab_url_input_"):
            del st.session_state[key]
    for idx, url_val in enumerate(capped):
        st.session_state[f"grab_url_input_{idx}"] = url_val


def get_store_items(
    store: Dict[str, Any],
    store_idx: int,
    edited_overrides: Dict[str, Dict[str, Any]] | None = None,
    active_categories: set[str] | None = None,
    norm_rm: bool = True,
) -> List[Dict[str, Any]]:
    overrides = edited_overrides or {}
    out: List[Dict[str, Any]] = []
    for i_idx, item in enumerate(store.get("items", [])):
        ov = overrides.get(f"{store_idx}:{i_idx}", {})
        if not ov.get("Include", item.get("include", True)):
            continue
        cat = str(ov.get("Category", item.get("category", "Menu")) or "Menu").strip()
        if active_categories is not None and cat not in active_categories:
            continue
        price_raw = str(ov.get("Price", item.get("price", "")) or "").strip()
        out.append(
            {
                "category": cat,
                "food_name": str(ov.get("Food Name", item.get("food_name", "")) or "").strip(),
                "price": rm(price_raw) if norm_rm else price_raw,
                "description": str(ov.get("Description", item.get("description", "")) or "").strip(),
                "image_bytes": item.get("image_bytes"),
                "image_url": item.get("image_url", ""),
                "review": item.get("review", ""),
            }
        )
    return out


def build_single_store_zip(
    store_name: str,
    source_url: str,
    items: List[Dict[str, Any]],
    pdf_layout: str,
    notes: str,
    date_stamp: str,
) -> bytes:
    store_slug = sanitize_filename(store_name, "Store")
    base_dir = store_slug

    pdf_bytes = generate_menu_pdf(
        restaurant_name=store_name, source_url=source_url,
        items=items, layout_mode=pdf_layout, notes=notes,
    )
    raw_store_zip = generate_assets_zip(
        restaurant_name=store_name, source_url=source_url, items=items,
    )

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as dst_zip:
        dst_zip.writestr(f"{base_dir}/{store_slug}_Menu_{date_stamp}.pdf", pdf_bytes)
        with zipfile.ZipFile(io.BytesIO(raw_store_zip), "r") as src_zip:
            for member in src_zip.infolist():
                if member.is_dir():
                    continue
                name = member.filename
                if name.lower().endswith((".xlsx", ".xls")):
                    dst_zip.writestr(
                        f"{base_dir}/{store_slug}_Menu_{date_stamp}.xlsx", src_zip.read(name)
                    )
                else:
                    rel = name.lstrip("/")
                    if not rel.startswith("photos/"):
                        rel = f"photos/{Path(rel).name}"
                    dst_zip.writestr(f"{base_dir}/{rel}", src_zip.read(name))
    return out_buf.getvalue()


def build_all_separated_zip(per_store_zips: List[tuple[str, bytes]]) -> bytes:
    bundle_buf = io.BytesIO()
    used: Dict[str, int] = {}
    with zipfile.ZipFile(bundle_buf, "w", compression=zipfile.ZIP_DEFLATED) as master:
        for slug, data in per_store_zips:
            count = used.get(slug, 0) + 1
            used[slug] = count
            folder = slug if count == 1 else f"{slug}_{count}"
            with zipfile.ZipFile(io.BytesIO(data), "r") as sz:
                for info in sz.infolist():
                    if info.is_dir():
                        continue
                    rel = info.filename
                    if rel.startswith(f"{slug}/"):
                        rel = rel[len(slug) + 1:]
                    master.writestr(f"{folder}/{rel}", sz.read(info.filename))
    return bundle_buf.getvalue()


st.set_page_config(page_title="Menu & Photo Downloader", page_icon="🍜", layout="wide")
ui_theme.inject()
init_link_state()
settings = load_settings()

# --- SIDEBAR ---
with st.sidebar:
    st.header("⚙️ Export & Scraping Options")
    st.caption(f"Up to {MAX_LINKS} links per batch.")
    st.caption("Each store keeps its own PDF, Excel & photo folder.")

    pdf_layout = st.radio(
        "PDF Layout Style",
        ["Catalog Grid (2 per row)", "Compact Table List"],
        index=0 if "Grid" in settings.get("pdf_layout", "") else 1,
    )
    scroll_options = ["Fast (0.4s)", "Standard (0.6s)", "Thorough for Long Menus (1.0s)"]
    saved_scroll = settings.get("scroll_speed", "Standard (0.6s)")
    scroll_choice = st.selectbox(
        "Menu Scroll Speed",
        scroll_options,
        index=scroll_options.index(saved_scroll) if saved_scroll in scroll_options else 1,
        help="Use 'Thorough' if a store has many categories or lazy-loaded photos.",
    )
    scroll_delay_map = {
        "Fast (0.4s)": 0.4,
        "Standard (0.6s)": 0.6,
        "Thorough for Long Menus (1.0s)": 1.0,
    }
    download_images = st.checkbox(
        "Download food photos (up to 1200px)",
        value=bool(settings.get("download_images", True)),
    )
    norm_rm = st.checkbox("Show prices as RM 12.50", value=bool(settings.get("norm_rm", True)))

    if st.button("💾 Save Preferences", use_container_width=True):
        save_settings(
            {
                "pdf_layout": pdf_layout,
                "scroll_speed": scroll_choice,
                "download_images": download_images,
                "norm_rm": norm_rm,
            }
        )
        st.success("Preferences saved!")

# --- HEADER & STEP 1 ---
ui_theme.hero(
    "Menu & Photo Downloader",
    f"Paste up to {MAX_LINKS} store links. Get a separate PDF, Excel and photos per store.",
)

with st.container(border=True):
    st.subheader(f"1. Add Store Links (Max {MAX_LINKS})")

    with st.expander("📋 Quick Paste Multiple Links (one URL per line)", expanded=True):
        bulk_text = st.text_area(
            "Paste multiple URLs",
            placeholder="https://food.grab.com/my/en/restaurant/...\nhttps://jinju.geniuspos.com.my/",
            height=90,
            key="bulk_paste_textarea",
            label_visibility="collapsed",
        )
        if st.button("Apply Pasted Links", key="apply_pasted_links_btn"):
            pasted = [ln.strip() for ln in bulk_text.splitlines() if ln.strip()][:MAX_LINKS]
            if pasted:
                sync_inputs_to_links(pasted)
                st.rerun()

    links: List[str] = st.session_state["grab_links"]
    updated_links: List[str] = []

    for idx, existing_url in enumerate(links):
        w_key = f"grab_url_input_{idx}"
        if w_key not in st.session_state:
            st.session_state[w_key] = existing_url

        col_num, col_inp, col_rem = st.columns([0.5, 8.5, 1.0], vertical_alignment="center")
        with col_num:
            st.markdown(f"**#{idx + 1}**")
        with col_inp:
            val = st.text_input(
                f"URL {idx + 1}", placeholder="https://...",
                label_visibility="collapsed", key=w_key,
            )
            updated_links.append(val)
        with col_rem:
            if len(links) > 1 and st.button("✖", key=f"remove_link_{idx}", help="Remove this link"):
                current_vals = [
                    st.session_state.get(f"grab_url_input_{j}", "") for j in range(len(links))
                ]
                sync_inputs_to_links([u for j, u in enumerate(current_vals) if j != idx])
                st.rerun()

    st.session_state["grab_links"] = updated_links

    c_add, c_clear, c_spacer, c_go = st.columns([1.6, 1.4, 3.5, 2.2], vertical_alignment="center")
    with c_add:
        if st.button(
            f"➕ Add Link ({len(st.session_state['grab_links'])}/{MAX_LINKS})",
            disabled=len(st.session_state["grab_links"]) >= MAX_LINKS,
            use_container_width=True,
        ):
            current_vals = [
                st.session_state.get(f"grab_url_input_{j}", "")
                for j in range(len(st.session_state["grab_links"]))
            ]
            current_vals.append("")
            sync_inputs_to_links(current_vals)
            st.rerun()
    with c_clear:
        if st.button("↺ Reset Links", use_container_width=True):
            sync_inputs_to_links([""])
            st.rerun()
    with c_go:
        start_btn = st.button("🚀 Extract Menus", type="primary", use_container_width=True)

if start_btn:
    valid_urls: List[str] = []
    invalid_urls: List[str] = []
    for raw in st.session_state["grab_links"]:
        cleaned = raw.strip()
        if not cleaned:
            continue
        if cleaned.startswith(("http://", "https://")):
            if cleaned not in valid_urls:
                valid_urls.append(cleaned)
        else:
            invalid_urls.append(cleaned)
    valid_urls = valid_urls[:MAX_LINKS]

    if invalid_urls:
        st.warning(f"Ignored invalid URL(s) not starting with https://: {', '.join(invalid_urls)}")

    if not valid_urls:
        st.error("Please enter at least one valid link starting with https://")
    else:
        scraped_stores: List[Dict[str, Any]] = []
        total_urls = len(valid_urls)
        progress_slot = st.empty()
        ui_theme.panda_progress(progress_slot, 0.0, "Getting ready")

        with st.status(f"Extracting {total_urls} store(s)...", expanded=True) as status_box:
            for u_idx, target_url in enumerate(valid_urls):
                status_box.write(f"**[{u_idx + 1}/{total_urls}]** Loading `{target_url}`")

                def make_cb(i: int):
                    def _cb(msg: str, frac: float = 0.0) -> None:
                        ui_theme.panda_progress(
                            progress_slot,
                            (i + frac) / total_urls,
                            f"Store {i + 1}/{total_urls}: {html_escape(msg[:120])}",
                        )
                        status_box.write(f"• Store {i + 1}: {msg}")
                    return _cb

                try:
                    store_data = run_grabfood_scrape(
                        url=target_url,
                        scroll_delay=scroll_delay_map[scroll_choice],
                        download_images=download_images,
                        progress_cb=make_cb(u_idx),
                    )
                    scraped_stores.append(store_data)
                except Exception as exc:
                    st.error(f"Store {u_idx + 1} failed ({target_url}) — {type(exc).__name__}: {exc}")
                    with st.expander(f"Traceback for Store {u_idx + 1}"):
                        st.code(traceback.format_exc(), language="python")

            total_dishes = sum(len(s.get("items", [])) for s in scraped_stores)
            st.session_state["scraped_stores"] = scraped_stores
            st.session_state["edited_overrides"] = {}
            st.session_state.pop("packages", None)
            for idx in range(len(scraped_stores)):
                st.session_state[f"store_export_sel_{idx}"] = True

            if scraped_stores:
                ui_theme.panda_progress(progress_slot, 1.0, "All done")
                status_box.update(
                    label=f"Finished {len(scraped_stores)}/{total_urls} store(s) ({total_dishes} dishes).",
                    state="complete",
                    expanded=False,
                )
            else:
                status_box.update(label="No stores were extracted.", state="error", expanded=True)

# --- STEP 2 ---
stores: List[Dict[str, Any]] = st.session_state.get("scraped_stores", [])
if stores:
    st.divider()
    st.subheader("2. Select Stores & Review Menu Items")

    b_all, b_none, _ = st.columns([1.5, 1.5, 5.0])
    with b_all:
        if st.button("✅ Select All Stores", use_container_width=True):
            for i in range(len(stores)):
                st.session_state[f"store_export_sel_{i}"] = True
            st.rerun()
    with b_none:
        if st.button("☐ Clear All Stores", use_container_width=True):
            for i in range(len(stores)):
                st.session_state[f"store_export_sel_{i}"] = False
            st.rerun()

    selected_store_indices: List[int] = []
    for s_idx, st_info in enumerate(stores):
        s_name = st_info.get("restaurant_name", f"Store {s_idx + 1}")
        s_items = st_info.get("items", [])
        s_imgs = sum(1 for x in s_items if x.get("image_bytes"))

        with st.container(border=True):
            c_chk, c_info = st.columns([1.8, 8.2], vertical_alignment="center")
            with c_chk:
                checked = st.checkbox(
                    "Export Store",
                    value=st.session_state.get(f"store_export_sel_{s_idx}", True),
                    key=f"store_export_sel_{s_idx}",
                )
                if checked:
                    selected_store_indices.append(s_idx)
            with c_info:
                st.markdown(f"**{s_name}**")
                st.caption(f"{len(s_items)} dishes • {s_imgs} photos downloaded • {st_info.get('source_url', '')}")

    all_cats = sorted(
        {
            str(it.get("category", "Menu") or "Menu").strip()
            for s_idx in selected_store_indices
            for it in stores[s_idx].get("items", [])
        }
    )

    col_n1, col_n2 = st.columns([2, 2])
    with col_n1:
        pdf_notes = st.text_input(
            "Optional Header Note (applied to each store's PDF)",
            placeholder="e.g., Q4 Menu Check | Delivery",
        )
    with col_n2:
        selected_cats = st.multiselect(
            "Filter Categories", options=all_cats, default=all_cats,
            placeholder="All categories",
        )

    active_cat_set = set(selected_cats) if selected_cats else set(all_cats)
    overrides: Dict[str, Dict[str, Any]] = st.session_state.get("edited_overrides", {})

    for s_idx in selected_store_indices:
        store = stores[s_idx]
        s_name = str(store.get("restaurant_name", f"Store {s_idx + 1}") or f"Store {s_idx + 1}").strip()

        rows: List[Dict[str, Any]] = []
        r_keys: List[str] = []
        for i_idx, it in enumerate(store.get("items", [])):
            rk = f"{s_idx}:{i_idx}"
            ov = overrides.get(rk, {})
            cat_val = str(ov.get("Category", it.get("category", "Menu")) or "Menu").strip()
            if active_cat_set and cat_val not in active_cat_set:
                continue
            r_keys.append(rk)
            food = ov.get("Food Name", it.get("food_name", ""))
            rows.append(
                {
                    "Include": ov.get("Include", it.get("include", True)),
                    "Photo": thumb_uri(it),
                    "Category": cat_val,
                    "Food Name": food,
                    "Price": ov.get("Price", it.get("price", "")),
                    "Description": ov.get("Description", it.get("description", "")),
                    "Review": ("⚠ " + it["review"]) if it.get("review") else "",
                    "Search": "https://www.google.com/search?q="
                    + quote_plus(f"{s_name} {food} RM"),
                }
            )

        n_rev = sum(1 for it in store.get("items", []) if it.get("review"))
        with st.expander(
            f"📋 {s_name} — {len(rows)} item(s) shown",
            expanded=(len(selected_store_indices) == 1),
        ):
            if n_rev:
                st.warning(
                    f"{n_rev} item(s) have no price or photo. "
                    "Check them manually with the 🔎 Search link."
                )
            if not rows:
                st.info("No dishes match the active category filter for this store.")
            else:
                edited_df = st.data_editor(
                    pd.DataFrame(rows),
                    use_container_width=True,
                    hide_index=True,
                    num_rows="fixed",
                    key=f"editor_store_{s_idx}",
                    column_config={
                        "Include": st.column_config.CheckboxColumn("Include", width="small"),
                        "Photo": st.column_config.ImageColumn("Photo", width="small"),
                        "Category": st.column_config.TextColumn("Category", width="medium"),
                        "Food Name": st.column_config.TextColumn("Food Name", width="large"),
                        "Price": st.column_config.TextColumn("Price", width="small"),
                        "Description": st.column_config.TextColumn("Description", width="large"),
                        "Review": st.column_config.TextColumn("⚠ Review", width="medium"),
                        "Search": st.column_config.LinkColumn(
                            "🔎 Search", display_text="Search", width="small"
                        ),
                    },
                )
                for pos, (_, r) in enumerate(edited_df.iterrows()):
                    if pos < len(r_keys):
                        overrides[r_keys[pos]] = {
                            "Include": bool(r.get("Include", True)),
                            "Category": str(r.get("Category", "Menu") or "Menu"),
                            "Food Name": str(r.get("Food Name", "") or ""),
                            "Price": str(r.get("Price", "") or ""),
                            "Description": str(r.get("Description", "") or ""),
                        }

    st.session_state["edited_overrides"] = overrides

    # --- STEP 3: build only on click ---
    st.divider()
    st.subheader("3. Download Separated Store Packages")
    st.caption("Each store gets its own PDF, Excel file and photos/ folder. Edit first, then prepare.")

    date_stamp = datetime.now().strftime("%Y%m%d")
    ready_stores: List[tuple[int, str, List[Dict[str, Any]]]] = []
    for s_idx in selected_store_indices:
        store = stores[s_idx]
        s_name = str(store.get("restaurant_name", f"Store_{s_idx + 1}") or f"Store_{s_idx + 1}").strip()
        s_items = get_store_items(
            store, s_idx, overrides, active_cat_set if all_cats else None, norm_rm
        )
        if s_items:
            ready_stores.append((s_idx, s_name, s_items))

    if not ready_stores:
        st.info("Select at least one store with included items to download.")
    else:
        if st.button("🍜 Prepare Download Packages", type="primary", use_container_width=True):
            prep_slot = st.empty()
            per_store: List[Dict[str, Any]] = []
            for n, (s_idx, s_name, s_items) in enumerate(ready_stores):
                ui_theme.panda_progress(
                    prep_slot, n / len(ready_stores), f"Building {html_escape(s_name)}"
                )
                data = build_single_store_zip(
                    store_name=s_name,
                    source_url=stores[s_idx].get("source_url", ""),
                    items=s_items,
                    pdf_layout=pdf_layout,
                    notes=pdf_notes,
                    date_stamp=date_stamp,
                )
                per_store.append(
                    {
                        "idx": s_idx, "name": s_name, "count": len(s_items),
                        "slug": sanitize_filename(s_name, f"Store_{s_idx + 1}"),
                        "data": data,
                    }
                )
            all_zip = build_all_separated_zip([(p["slug"], p["data"]) for p in per_store])
            ui_theme.panda_progress(prep_slot, 1.0, "Packages ready")
            st.session_state["packages"] = {
                "all": all_zip, "stores": per_store, "date": date_stamp,
            }

        pk = st.session_state.get("packages")
        if pk:
            ui_theme.banner("done", "Packages are ready. If you edit anything above, click Prepare again.")
            st.download_button(
                label=f"📦 Download All Stores (.ZIP) — {len(pk['stores'])} folder(s)",
                data=pk["all"],
                file_name=f"Menus_Separated_Stores_{pk['date']}.zip",
                mime="application/zip",
                type="primary",
                use_container_width=True,
            )
            st.markdown("**Or download one store (PDF + Excel + photos/):**")
            for p in pk["stores"]:
                st.download_button(
                    label=f"📁 {p['name']} ({p['count']} items)",
                    data=p["data"],
                    file_name=f"{p['slug']}_{pk['date']}.zip",
                    mime="application/zip",
                    key=f"dl_single_store_{p['idx']}",
                    use_container_width=True,
                )

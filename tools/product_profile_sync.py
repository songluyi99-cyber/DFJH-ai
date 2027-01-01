# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.5 Product Attribute, Spec & Core-Keyword Profile Ontology Sync
=============================================================================
Solves first-principles P1 root causes reported by operators (2026-12-28):
  1) Recommending opportunity keywords for colors/attributes we DO NOT SELL (e.g., `rose gold` on `B0DBR3248W` silver/gold-only studs).
  2) Tracking rank drops on non-matching product features (e.g., `baoding balls with chime` on non-chime `B0H3ZY61FH`).
  3) Cross-size/cross-carat competitor pricing mismatches (e.g., `1.0ctw` vs `4.0ctw` moissanite Halo studs `B0FJMB6LZ1`).
  4) Missing operator-editable single source of truth for Pinned Core Keywords, Excluded Attributes, Pinned Same-Size Competitors, and 30d Protected No-Negate Keywords.

Architecture:
  - Reads live Batch-1 `asin_gate_snapshots` + `lingxi_v33_online_products_latest.json`.
  - Auto-extracts active colors/materials, hero child specs (carat_ctw, size_mm, gauge_g, length_in, pack_count), and high-precision auto-excluded attributes.
  - Bi-directionally syncs with Feishu Bitable table `🧬 灵犀单品规格与核心词档案` (NEVER overwrites any operator-editable field!).
  - Outputs merged runtime profile JSON `lingxi_product_profiles_latest.json` consumed by Batch-2 and Batch-3.
"""
import argparse
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
BATCH1_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_latest.json")
ONLINE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_online_products_latest.json")
PROFILE_OUT = os.path.join(LINGXI_DATA_DIR, "lingxi_product_profiles_latest.json")
PROTECTED_HISTORICAL_TIDS = {"tbl20oAX4i6bb1n6", "tblX84QR9mFjNbdl", "tblzDYyvU7IlASz3"}
PROFILE_TABLE_NAME = "🧬 灵犀单品规格与核心词档案"

# One-time initial operator-reported pre-seeds (applied ONLY when creating a brand-new row in Feishu or if empty!)
INITIAL_MANUAL_SEEDS = {
    "B0DBR3248W": {
        "人工补充·排除属性/无关词(逗号分隔)": "rose gold, rosegold, lolias",
    },
    "B0H3ZY61FH": {
        "人工补充·排除属性/无关词(逗号分隔)": "chime, with chime, bell",
    },
    "B0FR8WTBR4": {
        "人工标注·产品阶段(清库存打标)": "清库存/停推",
    },
    "B0GQRT2SNY": {
        "人工标注·产品阶段(清库存打标)": "清库存/停推",
    },
}

JEWELRY_HINTS = (
    "earring", "stud", "hoop", "huggie", "flat back", "flatback", "labret", "cartilage",
    "necklace", "chain", "pendant", "ring", "band", "bracelet", "bangle", "anklet",
    "piercing", "nose", "belly", "navel", "耳钉", "耳圈", "耳扣", "项链", "戒指", "手链", "穿刺", "鼻环", "脐环",
)
PIERCED_EARRING_HINTS = (
    "flat back", "flatback", "labret", "stud", "hoop", "huggie", "cartilage", "tragus", "helix",
    "耳钉", "耳圈", "耳扣", "平背", "平扣",
)


def fnum(val, default=0.0):
    if val is None or val == "" or val == "--":
        return default
    try:
        return float(str(val).replace(",", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return default


def split_user_list(val):
    """Parse operator-entered comma / Chinese comma / semicolon / newline list cleanly."""
    if not val:
        return []
    if isinstance(val, list):
        raw = ",".join(str(x) for x in val)
    else:
        raw = str(val)
    parts = re.split(r"[,，;；\n\r]+", raw)
    out = []
    seen = set()
    for p in parts:
        s = re.sub(r"\s+", " ", p.strip())
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def extract_spec_numbers(text):
    """
    Extract structured physical spec dimensions from a product title or variation string.
    Returns dict with optional keys: carat_ctw, size_mm, gauge_g, length_in, pack_count, pack_unit.
    """
    t = (text or "").lower()
    spec = {}

    # 1. Carat weight (prefer explicit total weight ctw / total; handle 'each' -> x2 for earrings/pairs)
    m_ctw = re.search(r"(\d+(?:\.\d+)?)\s*(?:ctw|tw\b|carats?\s*total|ct\s*total)", t)
    if m_ctw:
        v = float(m_ctw.group(1))
        if 0.05 <= v <= 20.0:
            spec["carat_ctw"] = round(v, 2)
    else:
        # Match standalone '2ct', '1.0 ct', '0.5 carat' (avoid '10ct set' count confusion by checking <= 15 and jewelry context)
        m_ct = re.search(r"(\d+(?:\.\d+)?)\s*(?:ct\b|carats?\b)(?!\s*(?:set|pack|box|pcs))", t)
        if m_ct:
            v = float(m_ct.group(1))
            if 0.05 <= v <= 12.0:
                # If text says "0.5ct each" or "each 0.5ct" on earrings, double to total ctw
                ctx_slice = t[max(0, m_ct.start() - 15):min(len(t), m_ct.end() + 20)]
                if "each" in ctx_slice or "per ear" in ctx_slice:
                    v = round(v * 2.0, 2)
                spec["carat_ctw"] = round(v, 2)

    # 2. Millimeter diameter / stone / hoop size (collect all mm in [1.5, 65]; ignore tiny 0.8mm post thickness if bigger diameter exists)
    mm_vals = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*mm\b", t) if 1.0 <= float(x) <= 80.0]
    if mm_vals:
        # Filter out post-wire thickness (<= 1.2mm) when larger stone/hoop diameters exist
        major_mm = [v for v in mm_vals if v >= 2.0] or mm_vals
        spec["size_mm"] = round(major_mm[0], 2)
        if len(major_mm) > 1:
            spec["size_mm_all"] = sorted(set(round(v, 2) for v in major_mm))

    # 3. Piercing Gauge (14G / 16G / 18G / 20G / 22G)
    m_g = re.search(r"\b(14|16|18|20|22)\s*g\b", t)
    if m_g:
        spec["gauge_g"] = int(m_g.group(1))

    # 4. Chain / Necklace / Bracelet length in inches (avoid 1-inch tiny dims unless chain/necklace/bracelet)
    if any(k in t for k in ("necklace", "chain", "choker", "bracelet", "anklet", "pendant", "项链", "手链", "脚链", "链")):
        in_vals = [float(x) for x in re.findall(r"\b(\d{1,2}(?:\.\d+)?)\s*(?:inch(?:es)?|in\b|\")", t) if 5.0 <= float(x) <= 36.0]
        if in_vals:
            spec["length_in"] = round(in_vals[0], 1)

    # 5. Pack / Pair count (EN + EU)
    m_pr = re.search(r"\b(\d{1,2})\s*[- ]?\s*(?:pairs?|paare?|paires?|pares?|paia|对)\b", t)
    if m_pr and 1 <= int(m_pr.group(1)) <= 40:
        spec["pack_count"] = int(m_pr.group(1))
        spec["pack_unit"] = "pair"
    else:
        m_pc = re.search(r"\b(\d{1,2})\s*[- ]?\s*(?:pcs|pieces?|pack|count|stück|stueck|pièces?|piezas?|pezzi)\b", t)
        if m_pc and 1 <= int(m_pc.group(1)) <= 40:
            spec["pack_count"] = int(m_pc.group(1))
            spec["pack_unit"] = "pc"
        else:
            m_set = re.search(r"(?:set\s+of|lot\s+de|pack\s+of)\s+(\d{1,2})\b", t)
            if m_set and 1 <= int(m_set.group(1)) <= 40:
                spec["pack_count"] = int(m_set.group(1))
                spec["pack_unit"] = "pc"
            else:
                spec["pack_count"] = 1
                spec["pack_unit"] = "unit"
    return spec


def detect_colors_and_materials(text):
    """Detect canonical color/finish & material tags from active variation strings and title."""
    t = (text or "").lower()
    colors = []
    # Strip 'rose gold' and 'white gold' before checking generic yellow 'gold'
    has_rose_gold = bool(re.search(r"\b(?:rose[\s-]?gold|ros[eé]gold|or\s+rose|oro\s+rosa|pink\s+gold)\b", t))
    has_white_gold = bool(re.search(r"\b(?:white[\s-]?gold|weißgold|weissgold|or\s+blanc|oro\s+blanco|oro\s+bianco)\b", t))
    t_no_rw_gold = re.sub(r"\b(?:rose[\s-]?gold|ros[eé]gold|white[\s-]?gold|weißgold|weissgold)\b", " ", t)

    if has_rose_gold:
        colors.append("Rose Gold")
    if has_white_gold or re.search(r"\b(?:silver|silber|argent|plata|argento|rhodium|platinum|925)\b", t):
        colors.append("Silver/White Gold")
    if re.search(r"\b(?:yellow\s+gold|gold|vergoldet|dor[eé]|oro|14k\s+gold|18k\s+gold)\b", t_no_rw_gold):
        colors.append("Gold")
    if re.search(r"\b(?:black|schwarz|noir|negro|nero|gunmetal|onyx)\b", t):
        colors.append("Black")
    if re.search(r"\b(?:pink|rosa)\b", t_no_rw_gold):
        colors.append("Pink")
    if re.search(r"\b(?:blue|blau|bleu|azul|blu|turquoise|sapphire|teal)\b", t):
        colors.append("Blue")
    if re.search(r"\b(?:green|grün|gruen|vert|verde|emerald|jade)\b", t):
        colors.append("Green")
    if re.search(r"\b(?:purple|violet|amethyst|lavender)\b", t):
        colors.append("Purple")
    if re.search(r"\b(?:red|rot|rouge|rojo|rosso|ruby)\b", t):
        colors.append("Red")
    if re.search(r"\b(?:pearl|perle|perla)\b", t):
        colors.append("Pearl")
    if re.search(r"\b(?:opal)\b", t):
        colors.append("Opal")
    if re.search(r"\b(?:rainbow|multicolor|colorful)\b", t):
        colors.append("Rainbow")

    mats = []
    if "moissanite" in t or "moissanit" in t:
        mats.append("Moissanite")
    if any(k in t for k in ("g23", "f136", "titanium", "titan")):
        mats.append("Titanium")
    if any(k in t for k in ("925", "sterling silver", "silber 925", "argent 925")):
        mats.append("925 Silver")
    if any(k in t for k in ("316l", "surgical steel", "stainless steel", "edelstahl")):
        mats.append("Steel")
    if any(k in t for k in ("silicone", "tpu", "rubber")):
        mats.append("Silicone")
    if any(k in t for k in ("jade", "stone", "crystal", "quartz", "obsidian")):
        mats.append("Stone/Jade")
    return colors, mats


def build_auto_profile(snap, child_rows):
    """Derive deterministic, high-precision active colors, hero spec, and auto-excluded attributes."""
    short_name = snap.get("short_name") or ""
    live_title = snap.get("live_title") or short_name
    hero_asin = snap.get("hero_asin") or ""

    # Separate active/in-stock variants from inactive/empty ones
    active_rows = []
    for r in child_rows:
        st = str(r.get("onlineStatus") or "").lower()
        im = r.get("inventoryManage") or {}
        qty = int(fnum(im.get("available"))) + int(fnum(im.get("reservedTransfer"))) + int(fnum(im.get("reservedProcessing")))
        if st == "active" or qty > 0:
            active_rows.append(r)
    use_rows = active_rows if active_rows else child_rows

    active_var_text = " | ".join(str(r.get("variationChildStr") or "") for r in use_rows)
    all_title_text = " | ".join([short_name, live_title] + [str(r.get("title") or "") for r in use_rows[:5]])
    full_text = f"{active_var_text} | {all_title_text}"
    full_lower = full_text.lower()

    # Detect active colors primarily from variationChildStr if present, enriched with title
    var_colors, _ = detect_colors_and_materials(active_var_text)
    title_colors, mats = detect_colors_and_materials(all_title_text)
    active_colors = var_colors if var_colors else title_colors
    # Preserve Pearl/Opal if mentioned in title even when variationChildStr only has Size
    for extra in ("Pearl", "Opal"):
        if extra in title_colors and extra not in active_colors:
            active_colors.append(extra)

    is_jewelry = any(k in full_lower for k in JEWELRY_HINTS)
    is_pierced_earring = any(k in full_lower for k in PIERCED_EARRING_HINTS) and not any(
        k in full_lower for k in ("clip on", "clip-on", "magnetic", "ear cuff", "non pierced", "non-pierced", "ear clip")
    )
    is_baoding = any(k in full_lower for k in ("baoding", "保定球", "health ball", "meditation ball"))

    # High-precision auto-excluded attributes (ZERO false positives!)
    auto_excl = []
    if is_jewelry and active_colors:
        if "Rose Gold" not in active_colors and "rose gold" not in full_lower and "rosegold" not in full_lower:
            auto_excl.extend(["rose gold", "rosegold", "rose-gold"])
        if "Gold" not in active_colors and "Silver/White Gold" in active_colors and "yellow gold" not in full_lower:
            auto_excl.append("yellow gold")
        if "Pearl" not in active_colors and "pearl" not in full_lower:
            auto_excl.append("pearl")
        if "Opal" not in active_colors and "opal" not in full_lower:
            auto_excl.append("opal")
    if is_pierced_earring:
        auto_excl.extend(["clip on", "clip-on", "magnetic", "non pierced"])
    if is_baoding and not any(k in full_lower for k in ("chime", "bell", "sound", "hollow")):
        auto_excl.extend(["chime", "with chime", "bell", "bells"])

    # Deduplicate preserving order
    auto_excl = list(dict.fromkeys(auto_excl))

    # Extract hero child spec (prefer exact hero child's variationChildStr + title!)
    hero_row = next((r for r in child_rows if str(r.get("asin") or "").strip() == hero_asin), None)
    if hero_row is None and use_rows:
        hero_row = use_rows[0]
    hero_var_str = str((hero_row or {}).get("variationChildStr") or "")
    hero_title = str((hero_row or {}).get("title") or live_title)

    # Parse variationChildStr FIRST (most authoritative for specific child variant!), fallback to hero_title
    spec_var = extract_spec_numbers(hero_var_str)
    spec_tit = extract_spec_numbers(hero_title)
    hero_spec = dict(spec_tit)
    for k in ("carat_ctw", "size_mm", "gauge_g", "length_in"):
        if k in spec_var:
            hero_spec[k] = spec_var[k]
    if spec_var.get("pack_count", 1) > 1:
        hero_spec["pack_count"] = spec_var["pack_count"]
        hero_spec["pack_unit"] = spec_var["pack_unit"]

    # Collect variant range across all active children (helps operators see multi-size span!)
    all_carats = sorted({extract_spec_numbers(str(r.get("variationChildStr") or "")).get("carat_ctw") for r in use_rows} - {None})
    all_mms = sorted({extract_spec_numbers(str(r.get("variationChildStr") or "")).get("size_mm") for r in use_rows} - {None})

    parts = []
    if hero_spec.get("carat_ctw"):
        parts.append(f"{hero_spec['carat_ctw']}ctw")
    if hero_spec.get("size_mm"):
        parts.append(f"{hero_spec['size_mm']}mm")
    if hero_spec.get("gauge_g"):
        parts.append(f"{hero_spec['gauge_g']}G")
    if hero_spec.get("length_in"):
        parts.append(f"{hero_spec['length_in']}in")
    if hero_spec.get("pack_count", 1) > 1:
        parts.append(f"{hero_spec['pack_count']} {hero_spec.get('pack_unit', 'pc')}")
    if hero_var_str and not parts:
        parts.append(hero_var_str[:40])
    spec_display = " | ".join(parts) if parts else "标准单款"
    span_bits = []
    if len(all_carats) >= 2:
        span_bits.append(f"克拉:{all_carats[0]}–{all_carats[-1]}ctw")
    if len(all_mms) >= 2:
        span_bits.append(f"尺寸:{all_mms[0]}–{all_mms[-1]}mm")
    if span_bits:
        spec_display += f" (全变体: {', '.join(span_bits)})"

    color_mat_parts = []
    if active_colors:
        color_mat_parts.append("色系:" + "/".join(active_colors))
    if mats:
        color_mat_parts.append("材质:" + "/".join(mats))
    color_mat_display = "｜".join(color_mat_parts) if color_mat_parts else "常规"

    return {
        "active_colors": active_colors,
        "materials": mats,
        "color_mat_display": color_mat_display,
        "hero_var_str": hero_var_str,
        "hero_spec": hero_spec,
        "spec_display": spec_display,
        "auto_excluded_attrs": auto_excl,
    }


class FeishuClient:
    def __init__(self):
        self.cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
        self.app_token = self.cfg["bitable_app_token"]
        tok = self._raw(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal", "POST",
            {"app_id": self.cfg["app_id"], "app_secret": self.cfg["app_secret"]},
        )
        assert tok.get("code") == 0, f"Token error: {tok}"
        self.token = tok["tenant_access_token"]

    def _raw(self, url, method="GET", data=None, token=None):
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", errors="ignore")
            try:
                return json.loads(txt)
            except Exception:
                return {"code": e.code, "msg": txt}

    def api(self, path, method="GET", data=None):
        time.sleep(0.14)
        return self._raw(f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.app_token}{path}", method, data, self.token)

    def list_all_records(self, tid):
        out, pt = [], ""
        while True:
            q = f"/tables/{tid}/records?page_size=200"
            if pt:
                q += f"&page_token={pt}"
            res = self.api(q)
            assert res.get("code") == 0, f"list_records failed: {res}"
            out.extend(res["data"].get("items") or [])
            if not res["data"].get("has_more"):
                break
            pt = res["data"]["page_token"]
        return out


def opts(names_colors):
    return {"options": [{"name": n, "color": c} for n, c in names_colors]}


def field_option_map(fields):
    m = {}
    for f in fields:
        omap = {}
        prop = f.get("property") or {}
        if isinstance(prop, dict) and prop.get("options"):
            for o in prop["options"]:
                omap[o["name"]] = o["id"]
        m[f["field_name"]] = (f["field_id"], f["type"], omap)
    return m


def upsert_view(client, tid, existing_views, view_name, prop=None):
    vmap = {v["view_name"]: v["view_id"] for v in existing_views}
    if view_name in vmap:
        vid = vmap[view_name]
    else:
        res = client.api(f"/tables/{tid}/views", "POST", {"view_name": view_name, "view_type": "grid"})
        assert res.get("code") == 0, f"Create view '{view_name}' failed: {res}"
        vid = res["data"]["view"]["view_id"]
    if prop:
        pres = client.api(f"/tables/{tid}/views/{vid}", "PATCH", {"view_name": view_name, "property": prop})
        if pres.get("code") != 0:
            print(f"  WARN patch view '{view_name}': {pres.get('code')} {pres.get('msg')}", flush=True)
    return vid


def parse_shop_parent_from_rec(fd):
    pa = str(fd.get("父ASIN") or "").strip()
    prod_col = str(fd.get("产品与店铺") or "").strip()
    sh = prod_col.split("｜")[0].strip() if "｜" in prod_col else ""
    if not pa and "｜" in prod_col:
        pa = prod_col.split("｜")[-1].strip()
    return sh, pa


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Create/sync Feishu profile table (never overwrites operator columns).")
    ap.add_argument("--anchor-date", default="", help="Override YYYY-MM-DD sync date.")
    args = ap.parse_args()

    anchor = args.anchor_date or os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
    print(f"=== LINGXI v3.5 PRODUCT PROFILE SYNC (anchor={anchor}, apply={args.apply}) ===", flush=True)

    b1 = json.load(open(BATCH1_JSON, encoding="utf-8"))
    snaps = b1.get("asin_gate_snapshots") or []

    online_by_parent = defaultdict(list)
    if os.path.exists(ONLINE_JSON):
        on_data = json.load(open(ONLINE_JSON, encoding="utf-8"))
        for r in on_data.get("rows") or []:
            sh = r.get("shop_label") or ""
            pa = str(r.get("parentAsin") or "").strip()
            ca = str(r.get("asin") or "").strip()
            if sh and pa:
                online_by_parent[(sh, pa)].append(r)
            elif sh and ca:
                online_by_parent[(sh, ca)].append(r)
    print(f"  Loaded {len(snaps)} core parent ASINs | online variant groups={len(online_by_parent)}", flush=True)

    # Read existing Feishu profile table (read-only safe even when --apply is not set!)
    client = FeishuClient()
    tables = client.api("/tables?page_size=50")["data"]["items"]
    profile_tid = next((t["table_id"] for t in tables if t["name"] == PROFILE_TABLE_NAME), None)

    existing_by_key = {}
    if profile_tid:
        assert profile_tid not in PROTECTED_HISTORICAL_TIDS
        for rec in client.list_all_records(profile_tid):
            fd = rec.get("fields") or {}
            sh, pa = parse_shop_parent_from_rec(fd)
            if sh and pa:
                existing_by_key[(sh, pa)] = rec
        print(f"  Found existing Feishu table '{PROFILE_TABLE_NAME}' ({profile_tid}) with {len(existing_by_key)} rows.", flush=True)
    else:
        print(f"  Feishu table '{PROFILE_TABLE_NAME}' does not exist yet (will create when --apply is set).", flush=True)

    # Build merged profiles & prepare Feishu creates/updates (NEVER overwriting operator-editable fields!)
    profiles = {}
    to_create = []
    to_update = []
    for s in snaps:
        sh = s["shop_label"]
        pa = s["parent_asin"]
        key_str = f"{sh}|{pa}"
        child_rows = online_by_parent.get((sh, pa), [])
        auto = build_auto_profile(s, child_rows)

        ex_rec = existing_by_key.get((sh, pa))
        ex_fd = (ex_rec.get("fields") or {}) if ex_rec else {}
        seed = INITIAL_MANUAL_SEEDS.get(pa, {})

        manual_owner_raw = str(ex_fd.get("人工确认·责任运营") or "").strip()
        manual_stage_raw = str(ex_fd.get("人工标注·产品阶段(清库存打标)") or "").strip()
        seed_stage = seed.get("人工标注·产品阶段(清库存打标)") or ""
        effective_stage_raw = manual_stage_raw or seed_stage
        manual_core_raw = str(ex_fd.get("人工确认·核心词(逗号分隔,3-5词)") or (seed.get("人工确认·核心词(逗号分隔,3-5词)") if not ex_rec else "") or "").strip()
        manual_excl_raw = str(ex_fd.get("人工补充·排除属性/无关词(逗号分隔)") or (seed.get("人工补充·排除属性/无关词(逗号分隔)") if not ex_rec else "") or "").strip()
        manual_comp_raw = str(ex_fd.get("人工锚定·同尺寸主竞品ASIN(逗号分隔)") or (seed.get("人工锚定·同尺寸主竞品ASIN(逗号分隔)") if not ex_rec else "") or "").strip()
        manual_prot_raw = str(ex_fd.get("核心词保护(30天禁否词)") or (seed.get("核心词保护(30天禁否词)") if not ex_rec else "") or "").strip()

        pinned_core_kws = [x.lower() for x in split_user_list(manual_core_raw)]
        manual_excl_attrs = [x.lower() for x in split_user_list(manual_excl_raw)]
        pinned_comp_asins = [x.upper() for x in split_user_list(manual_comp_raw) if re.match(r"^B0[A-Z0-9]{8}$", x.upper())]
        protected_no_neg_kws = list(dict.fromkeys([x.lower() for x in split_user_list(manual_prot_raw)] + pinned_core_kws))
        merged_excl_attrs = list(dict.fromkeys(auto["auto_excluded_attrs"] + manual_excl_attrs))

        eff_owner = manual_owner_raw if manual_owner_raw in ("林倩芬", "孙子琴", "肖雨(21EU)", "黄柳怡", "非灵犀/不纳管") else (s.get("owner") or "")
        profiles[key_str] = {
            "shop_label": sh,
            "parent_asin": pa,
            "hero_asin": s.get("hero_asin") or "",
            "short_name": s.get("short_name") or "",
            "owner": eff_owner,
            "confirmed_owner": manual_owner_raw,
            "lifecycle_stage": effective_stage_raw,
            "owner_uncertain": bool(s.get("owner_uncertain")) and not bool(manual_owner_raw),
            "active_colors": auto["active_colors"],
            "materials": auto["materials"],
            "hero_var_str": auto["hero_var_str"],
            "hero_spec": auto["hero_spec"],
            "spec_display": auto["spec_display"],
            "auto_excluded_attrs": auto["auto_excluded_attrs"],
            "manual_excluded_attrs": manual_excl_attrs,
            "excluded_attrs": merged_excl_attrs,
            "pinned_core_kws": pinned_core_kws,
            "pinned_comp_asins": pinned_comp_asins,
            "protected_no_neg_kws": protected_no_neg_kws,
        }

        auto_fields = {
            "产品与店铺": f"{sh}｜{s['short_name']}｜{pa}",
            "责任运营": eff_owner if eff_owner in ("林倩芬", "孙子琴", "肖雨(21EU)", "黄柳怡", "待认领(归属待确认)") else s["owner"],
            "主推子ASIN": s.get("hero_asin") or "",
            "自动提取·在售颜色/材质": auto["color_mat_display"],
            "自动提取·主推规格(尺寸/克拉/件数)": auto["spec_display"],
            "自动排除属性(无此变体)": ", ".join(auto["auto_excluded_attrs"]),
            "档案同步日期": anchor,
            "父ASIN": pa,
        }
        if ex_rec:
            # Update ONLY auto-computed columns; operator-editable columns are 100% preserved!
            # One-time backfill ONLY if `人工标注·产品阶段(清库存打标)` is blank AND has an explicit initial seed (e.g. operator-reported clearance!)
            upd_fields = dict(auto_fields)
            if (not manual_stage_raw) and seed_stage:
                upd_fields["人工标注·产品阶段(清库存打标)"] = seed_stage
            to_update.append({"record_id": ex_rec["record_id"], "fields": upd_fields})
        else:
            row_new = dict(auto_fields)
            if effective_stage_raw:
                row_new["人工标注·产品阶段(清库存打标)"] = effective_stage_raw
            row_new["人工确认·核心词(逗号分隔,3-5词)"] = manual_core_raw
            row_new["人工补充·排除属性/无关词(逗号分隔)"] = manual_excl_raw
            row_new["人工锚定·同尺寸主竞品ASIN(逗号分隔)"] = manual_comp_raw
            row_new["核心词保护(30天禁否词)"] = manual_prot_raw
            to_create.append({"fields": row_new})

    # Always write merged local profile JSON
    out_obj = {
        "meta": {
            "version": "v3.5-ProductProfiles",
            "anchor_date": anchor,
            "total_profiles": len(profiles),
            "with_auto_excluded": sum(1 for p in profiles.values() if p["auto_excluded_attrs"]),
            "with_manual_overrides": sum(
                1 for p in profiles.values()
                if p["pinned_core_kws"] or p["manual_excluded_attrs"] or p["pinned_comp_asins"] or p["protected_no_neg_kws"]
            ),
            "with_hero_carat": sum(1 for p in profiles.values() if p["hero_spec"].get("carat_ctw")),
            "with_hero_mm": sum(1 for p in profiles.values() if p["hero_spec"].get("size_mm")),
        },
        "profiles": profiles,
    }
    with open(PROFILE_OUT, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, ensure_ascii=False, indent=2)
    print(f"  Saved local profiles: {PROFILE_OUT} | stats={out_obj['meta']}", flush=True)

    if not args.apply:
        print(f"  (--apply not set: would create {len(to_create)}, update {len(to_update)} Feishu rows; ZERO Feishu changes made.)", flush=True)
        return

    fields_def = [
        {"field_name": "产品与店铺", "type": 1},
        {"field_name": "责任运营", "type": 3, "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2), ("黄柳怡", 4), ("待认领(归属待确认)", 6)])},
        {"field_name": "人工确认·责任运营", "type": 3, "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2), ("黄柳怡", 4), ("非灵犀/不纳管", 7)])},
        {"field_name": "人工标注·产品阶段(清库存打标)", "type": 3, "property": opts([("正常运营", 3), ("新品冷启动", 0), ("清库存/停推", 6), ("季节脉冲款", 4)])},
        {"field_name": "主推子ASIN", "type": 1},
        {"field_name": "自动提取·在售颜色/材质", "type": 1},
        {"field_name": "自动提取·主推规格(尺寸/克拉/件数)", "type": 1},
        {"field_name": "自动排除属性(无此变体)", "type": 1},
        {"field_name": "人工确认·核心词(逗号分隔,3-5词)", "type": 1},
        {"field_name": "人工补充·排除属性/无关词(逗号分隔)", "type": 1},
        {"field_name": "人工锚定·同尺寸主竞品ASIN(逗号分隔)", "type": 1},
        {"field_name": "核心词保护(30天禁否词)", "type": 1},
        {"field_name": "档案同步日期", "type": 1},
        {"field_name": "父ASIN", "type": 1},
    ]

    if not profile_tid:
        cr = client.api("/tables", "POST", {
            "table": {"name": PROFILE_TABLE_NAME, "default_view_name": "📋 全量在售单品档案", "fields": fields_def}
        })
        assert cr.get("code") == 0, f"Create profile table failed: {cr}"
        profile_tid = cr["data"]["table_id"]
        print(f"  Created Feishu table '{PROFILE_TABLE_NAME}' ({profile_tid}).", flush=True)
    else:
        # v3.6.1 Schema migration on existing table: ensure `待认领(归属待确认)` option & `人工确认·责任运营` column exist!
        cur_flds = client.api(f"/tables/{profile_tid}/fields?page_size=50")["data"]["items"]
        cur_by_name = {f["field_name"]: f for f in cur_flds}
        for fname, req_opts in (
            ("责任运营", [("待认领(归属待确认)", 6), ("黄柳怡", 4)]),
            ("人工确认·责任运营", [("黄柳怡", 4)]),
        ):
            op_f = cur_by_name.get(fname)
            if op_f:
                ex_opts = list((op_f.get("property") or {}).get("options") or [])
                added = []
                for opt_name, opt_color in req_opts:
                    if not any(o.get("name") == opt_name for o in ex_opts):
                        ex_opts.append({"name": opt_name, "color": opt_color})
                        added.append(opt_name)
                if added:
                    ures = client.api(f"/tables/{profile_tid}/fields/{op_f['field_id']}", "PUT", {
                        "field_name": fname, "type": 3, "property": {"options": ex_opts}
                    })
                    assert ures.get("code") == 0, f"Add {added} option to profile {fname} failed: {ures}"
                    print(f"  Migrated profile field `{fname}`: added options {added}.", flush=True)
        if "人工确认·责任运营" not in cur_by_name:
            cres = client.api(f"/tables/{profile_tid}/fields", "POST", {
                "field_name": "人工确认·责任运营", "type": 3,
                "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2), ("黄柳怡", 4), ("非灵犀/不纳管", 7)])
            })
            assert cres.get("code") == 0, f"Create field 人工确认·责任运营 failed: {cres}"
            print("  Created operator-editable field `人工确认·责任运营` in profile table.", flush=True)
        if "人工标注·产品阶段(清库存打标)" not in cur_by_name:
            cres2 = client.api(f"/tables/{profile_tid}/fields", "POST", {
                "field_name": "人工标注·产品阶段(清库存打标)", "type": 3,
                "property": opts([("正常运营", 3), ("新品冷启动", 0), ("清库存/停推", 6), ("季节脉冲款", 4)])
            })
            assert cres2.get("code") == 0, f"Create field 人工标注·产品阶段(清库存打标) failed: {cres2}"
            print("  Created operator-editable field `人工标注·产品阶段(清库存打标)` in profile table.", flush=True)

    # Batch create new rows & batch update auto columns on existing rows
    for i in range(0, len(to_create), 50):
        res = client.api(f"/tables/{profile_tid}/records/batch_create", "POST", {"records": to_create[i:i + 50]})
        assert res.get("code") == 0, f"batch_create profile failed: {res}"
    for i in range(0, len(to_update), 50):
        res = client.api(f"/tables/{profile_tid}/records/batch_update", "POST", {"records": to_update[i:i + 50]})
        assert res.get("code") == 0, f"batch_update profile failed: {res}"
    print(f"  Feishu sync done: created={len(to_create)}, updated_auto_only={len(to_update)}", flush=True)

    # Configure 5 crisp views (including `❓ 待确认责任运营(请填写)`)
    flds = client.api(f"/tables/{profile_tid}/fields?page_size=50")["data"]["items"]
    fmap = field_option_map(flds)
    op_id, _, op_opts = fmap["责任运营"]
    pa_fid = fmap["父ASIN"][0]
    vlist = client.api(f"/tables/{profile_tid}/views?page_size=50")["data"]["items"]
    view_ids = {}

    def_vid = vlist[0]["view_id"]
    client.api(f"/tables/{profile_tid}/views/{def_vid}", "PATCH", {
        "view_name": "📋 全量在售单品档案",
        "property": {"hidden_fields": [pa_fid]},
    })
    view_ids["📋 全量在售单品档案"] = def_vid

    if "待认领(归属待确认)" in op_opts:
        view_ids["❓ 待确认责任运营(请填写)"] = upsert_view(client, profile_tid, vlist, "❓ 待确认责任运营(请填写)", {
            "filter_info": {
                "conjunction": "and",
                "conditions": [{"field_id": op_id, "operator": "is", "value": json.dumps([op_opts["待认领(归属待确认)"]])}],
            },
            "hidden_fields": [pa_fid],
        })

    for vname, owner_val in (
        ("📌 林倩芬单品档案", "林倩芬"),
        ("📌 孙子琴单品档案", "孙子琴"),
        ("📌 黄柳怡单品档案", "黄柳怡"),
        ("📌 肖雨单品档案(21EU)", "肖雨(21EU)"),
    ):
        view_ids[vname] = upsert_view(client, profile_tid, vlist, vname, {
            "filter_info": {
                "conjunction": "and",
                "conditions": [{"field_id": op_id, "operator": "is", "value": json.dumps([op_opts[owner_val]])}],
            },
            "hidden_fields": [op_id, pa_fid],
        })

    client.cfg["v33_profile_table_id"] = profile_tid
    client.cfg["v33_profile_views"] = view_ids
    io.open(CONFIG_PATH, "w", encoding="utf-8").write(json.dumps(client.cfg, ensure_ascii=False, indent=2))
    print(f"LIVE_PROFILE_TABLE: {profile_tid} | VIEWS: {len(view_ids)}", flush=True)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v4.3 — AI + SellerSprite MCP + Ecomtool Keyword & Root Library Engine
====================================================================================
Implements the full team-validated keyword & root methodology (Ecomtool V3 + 林倩芬 + 孙子琴):
  Stage 1: Competitor Discovery (AI + SellerSprite MCP + Human-in-the-Loop Confirmation)
           - Combines: (a) operator seed ASINs + `asin_related_list`,
                       (b) `asin_list` core bestsellers (BSR <= 100,000, bestSellingVariant=True),
                       (c) `asin_list` high-growth new launches (BSR <= 100,000, availableMonth <= 6, sorted by growth).
           - Auto-scores AI relevance vs Product Profile & classifies into `强势同款 / 高潜新品 / 弱势同款`.
           - Supports manual ASIN lookup/addition before locking the pool!
  Stage 2: Full-Scope Multi-Competitor Keyword Matrix & Ecomtool "四黄词 / 二阶四黄词" Grading
           - Batch `keyword_asin_list` on ALL confirmed competitors (up to 20 ASINs, paginated up to 300-400 keywords)
             with `variationScope=BEST_SELLING_VARIATIONS` to solve the "too few words from single-ASIN MCP" gap!
           - Exact Ecomtool 4-Yellow organic-slot counts: Top 3 / Top 8 / Top 16 / Page-1 (Top 48) + 收录占比 (%).
           - 5-Tier Relevance Grading: S四黄核心 / A二阶四黄 / B中度拓展 / C弱相关泛词 / D不相关排除.
  Stage 3: 1-Gram & 2-Gram Root Decomposition, Importance Ranking & Pre-Launch Negation Pack
           - Splits all keywords into roots, computes frequency, summed search volume, high-rel ratio & importance score.
           - Semantic attribute tagging (产品主词 / 材质工艺 / 部位结构 / 尺寸规格 / 人群场景 / 冲突否定).
           - Interactive Human Toggle (`✅ 相关` <-> `🚫 不相关提前否定`) instantaneously re-grades keywords, copy coverage & PPC plan!
  Stage 4: Ecomtool Copy Keyword Coverage Audit (`埋词检测表`) & Placement Order Blueprint
           - Auto-fetches live Title + 5 Bullets via `asin_content_list` / `asin_detail`.
           - Counts Title / ST / Bullets / Description occurrences per root, highlights high-volume missing roots,
             and auto-builds deduplicated <=250-Byte Search Terms suggestion!
  Stage 5: 3-Batch PPC Launch Architecture (Batch 1: 10-20 Exact S/A core terms w/ market CPC & TOS/ROS bid advice;
           Batch 2: Mid-volume Phrase/Broad + Pre-Launch Negative Phrase Pack; Batch 3: Late-stage broad expansion)
           + Zero-dependency 6-sheet `.xlsx` export!

Zero hardcoded secrets; pure Python 3.8+ stdlib + existing `ss_mcp_client.py`.
"""
import io
import json
import math
import os
import re
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape as xml_escape

WORKBENCH_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(WORKBENCH_DIR)
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")
DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
KWLIB_DIR = os.path.join(DATA_DIR, "kw_libraries")

if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from ss_mcp_client import SellerSpriteMCPClient

CST = timezone(timedelta(hours=8))

SHOP_TO_MP = {
    "48-US": "US", "28-US": "US", "29-US": "US",
    "21-EU-DE": "DE", "21-EU-UK": "UK", "21-EU-FR": "FR", "21-EU-ES": "ES", "21-EU-IT": "IT",
}
OWN_BRANDS = {"gemqueen", "musecloud", "bootmoon", "lingxi"}

STOPWORDS = {
    "a", "an", "the", "for", "with", "of", "in", "on", "to", "and", "or", "by", "at", "from", "as", "is", "are",
    "be", "no", "not", "non", "per", "set", "pack", "pcs", "pc", "piece", "pieces", "pair", "pairs", "kit",
    "very", "real", "best", "top", "new", "hot", "cute", "nice", "good", "high", "quality", "fashion", "style",
    "jewelry", "jewellery", "accessories", "accessory", "gift", "gifts", "item", "items",
    # Spanish/EU prepositions that frequently appear in US-ES queries
    "de", "para", "en", "con", "la", "el", "las", "los", "del", "una", "un", "por", "mit", "fur", "und", "pour", "avec",
}
FOREIGN_ROOTS = {
    "aretes", "mujer", "mujeres", "hombre", "hombres", "oro", "plata", "diamante", "diamantes", "joyeria",
    "pendientes", "moisanita", "nina", "ninas", "para", "pequenos", "ohrringe", "damen", "herren", "silber",
    "boucles", "oreilles", "femme", "homme", "orecchini", "donna", "uomo",
}
TYPO_NOISE_ROOTS = {"ringsfor", "aiti", "earings", "dimond", "masonite", "mossanite", "moisanite", "moisannite"}
# Semantic buckets for jewelry / piercing / general Amazon US/EU products
BUCKET_MATERIAL = {
    "moissanite", "titanium", "g23", "f136", "implant", "grade", "surgical", "steel", "316l", "stainless",
    "silver", "925", "sterling", "gold", "14k", "18k", "white", "rose", "plated", "cz", "zirconia", "cubic",
    "diamond", "opal", "pearl", "acrylic", "silicone", "glass", "stone", "crystal", "gem", "brass", "copper",
    "hypoallergenic", "nickel", "free", "real", "solid", "lab", "grown", "created",
}
BUCKET_BODY_STRUCT = {
    "flat", "back", "backs", "backed", "backless", "flatback", "post", "posts", "stick", "labret", "helix",
    "tragus", "conch", "cartilage", "daith", "rook", "lobe", "forward", "nose", "nostril", "septum", "lip",
    "medusa", "monroe", "ashley", "snake", "bites", "belly", "navel", "button", "tongue", "eyebrow", "nipple",
    "industrial", "ear", "ears", "second", "third", "hole", "threadless", "push", "internally", "threaded",
    "screw", "butterfly", "huggie", "hoop", "hoops", "sleeper", "hinged", "clicker", "drop", "dangle", "halo",
    "solitaire", "bezel", "prong", "barbell", "bar", "bars", "curved", "horseshoe", "cuff", "clip", "magnetic",
    "grabber", "taper", "inserter", "tool", "changer", "applicator", "holder", "picker", "piercing", "piercings",
    "stack", "stacking", "stackable", "insole", "insoles", "arch", "heel", "orthotic", "cross", "crucifix",
    "pendant", "chain", "choker", "tennis", "bracelet", "anklet", "ring", "rings", "band", "stud", "studs",
    "earring", "earrings", "necklace", "necklaces",
}
BUCKET_SIZE_SPEC = {
    "14g", "16g", "18g", "20g", "22g", "0g", "00g", "2g", "4g", "6g", "8g", "10g", "12g",
    "2mm", "3mm", "4mm", "5mm", "6mm", "7mm", "8mm", "9mm", "10mm", "11mm", "12mm", "14mm", "16mm",
    "0.5ct", "1ct", "2ct", "3ct", "4ct", "ctw", "carat", "small", "tiny", "mini", "dainty", "big", "large",
    "thick", "thin", "long", "short", "extra", "wide", "narrow", "clear", "black", "blue", "pink", "green",
    "red", "purple", "rainbow", "multicolor", "assorted",
}
BUCKET_AUDIENCE_SCENE = {
    "women", "womens", "woman", "men", "mens", "man", "girls", "girl", "boys", "kids", "teens", "unisex",
    "sensitive", "sleeping", "sleep", "nap", "shower", "waterproof", "everyday", "daily", "wedding", "bridal",
    "prom", "party", "christmas", "valentine", "valentines", "birthday", "anniversary", "mothers", "day",
    "mom", "wife", "girlfriend", "daughter", "sister", "couple", "couples", "his", "hers", "summer", "beach",
    "running", "walking", "standing", "work", "plantar", "fasciitis", "feet", "pain", "relief", "comfy",
}
KNOWN_COMP_BRANDS = {
    "lolias", "pavoi", "limerencia", "limrencia", "fine4u", "tigrade", "sllaiss", "mejuri", "pandora", "swarovski",
    "tiffany", "cartier", "kendra", "milacolato", "cassieca", "yadoca", "fibo", "impala", "oura", "ringconn",
    "ultrahuman", "chriscoco", "fectas", "gojewen", "besyvvin", "scerring", "bodyj4you", "dr", "scholls",
    "superfeet", "powerstep", "vionic", "dupe", "dupes", "fake", "replica",
    "blomdahl", "imolove", "sailimue", "momentwish", "aoksuns", "blingdiary", "krkc", "jstyle",
    "gorjana", "analuisa", "maison", "miru", "comfyearrings", "cicy", "tini", "lux",
    "monnor", "bumblebee", "anujewel", "knbob", "smyoue", "doveggs", "charles", "colvard", "starlandus",
}
ALWAYS_NOISE_ROOTS = {"gun", "guns", "kit", "fake", "dupe", "dupes", "clip", "clipon"}
GENERIC_SAFE_WORDS = (
    STOPWORDS | BUCKET_MATERIAL | BUCKET_BODY_STRUCT | BUCKET_SIZE_SPEC | BUCKET_AUDIENCE_SCENE | OWN_BRANDS
    | {"absolute", "sugar", "tang", "iron", "box", "top", "moment", "wish", "love", "unique", "luxury", "star"}
)


def _is_brand_typo(tok, brand_set):
    """Catch 1-character typos of competitor brands >= 6 chars (e.g. limrencia <-> limerencia)."""
    if len(tok) < 6 or tok in GENERIC_SAFE_WORDS:
        return False
    for b in brand_set:
        if len(b) < 6 or abs(len(b) - len(tok)) > 1:
            continue
        # Quick edit-distance <= 1 check
        i = j = diffs = 0
        while i < len(tok) and j < len(b):
            if tok[i] == b[j]:
                i += 1
                j += 1
            else:
                diffs += 1
                if diffs > 1:
                    break
                if len(tok) > len(b):
                    i += 1
                elif len(b) > len(tok):
                    j += 1
                else:
                    i += 1
                    j += 1
        if diffs + (len(tok) - i) + (len(b) - j) <= 1:
            return True
    return False


def _fnum(v, d=0.0):
    if v is None or v == "" or v == "--":
        return d
    if isinstance(v, dict):
        v = v.get("value", d)
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return d


def _norm_kw(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def _tokenize(text):
    return [t for t in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", (text or "").lower()) if len(t) >= 2 or t.isdigit()]


def _lib_path(shop_label, parent_asin):
    os.makedirs(KWLIB_DIR, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{shop_label}_{parent_asin}")
    return os.path.join(KWLIB_DIR, f"{safe}.json")


def load_kwlib(shop_label, parent_asin):
    p = _lib_path(shop_label, parent_asin)
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding="utf-8"))
        except Exception:
            return None
    return None


def save_kwlib(shop_label, parent_asin, doc):
    p = _lib_path(shop_label, parent_asin)
    doc["updated_at"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return p


def list_saved_kwlibs():
    if not os.path.isdir(KWLIB_DIR):
        return []
    out = []
    for fn in sorted(os.listdir(KWLIB_DIR)):
        if not fn.endswith(".json"):
            continue
        try:
            d = json.load(open(os.path.join(KWLIB_DIR, fn), encoding="utf-8"))
            out.append({
                "shop_label": d.get("shop_label", ""),
                "parent_asin": d.get("parent_asin", ""),
                "hero_asin": d.get("hero_asin", ""),
                "short_name": d.get("short_name", ""),
                "updated_at": d.get("updated_at", ""),
                "comp_count": len([c for c in (d.get("competitors") or []) if c.get("selected")]),
                "kw_count": len(d.get("keywords") or []),
                "s_count": sum(1 for k in (d.get("keywords") or []) if k.get("tier") == "S"),
                "a_count": sum(1 for k in (d.get("keywords") or []) if k.get("tier") == "A"),
                "root_count": len(d.get("roots") or []),
            })
        except Exception:
            pass
    out.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return out


def extract_seed_keywords_from_listing(listing_detail):
    """Auto-suggest 1-3 clean seed attribute queries from Listing title + Product Profile."""
    if not listing_detail:
        return [], []
    s = listing_detail.get("summary") or {}
    m = listing_detail.get("market") or {}
    prof = m.get("profile") or {}
    pinned_kws = list(prof.get("pinned_core_kws") or [])
    ss_kws = [k.get("keyword") for k in (m.get("keywords") or [])[:5] if k.get("keyword")]
    seeds = []
    for kw in pinned_kws + ss_kws:
        k = _norm_kw(kw)
        if k and k not in seeds and not any(b in k.split() for b in OWN_BRANDS | KNOWN_COMP_BRANDS):
            seeds.append(k)
        if len(seeds) >= 3:
            break
    if not seeds:
        # Fallback: extract key nouns from live title (remove brand + pack numbers)
        toks = [t for t in _tokenize(s.get("live_title") or "") if t not in OWN_BRANDS and t not in STOPWORDS and not re.match(r"^\d+(?:pcs|pairs?|mm|g|ct|ctw)?$", t)]
        if toks:
            seeds.append(" ".join(toks[:4]))
    # Also suggest existing related/pinned competitor ASINs
    seed_asins = list(prof.get("pinned_comp_asins") or [])
    for rc in (m.get("competitors") or [])[:5]:
        a = str(rc.get("asin") or "").strip().upper()
        if a and a not in seed_asins:
            seed_asins.append(a)
    return seeds[:3], seed_asins[:5]


def _extract_ss_items(res):
    if not isinstance(res, dict):
        return []
    for k in ("items", "data", "list", "rows"):
        v = res.get(k)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            for k2 in ("items", "list", "rows"):
                if isinstance(v.get(k2), list):
                    return v[k2]
    return []


def _parse_bsr_num(it):
    b = it.get("bsr")
    if isinstance(b, dict):
        b = b.get("rank") or b.get("bsr") or b.get("value")
    elif isinstance(b, list) and b:
        b = b[0].get("rank") if isinstance(b[0], dict) else b[0]
    v = int(_fnum(b, 0))
    return v


def _ai_score_competitor(cand, own_tokens, core_attr_tokens, excluded_attrs, own_price):
    """Deterministic AI-style semantic + spec + market-strength relevance scorer (0..100)."""
    title = str(cand.get("title") or "")
    ctoks = set(_tokenize(title))
    tl = title.lower()

    # Overlap with core attribute words & our own title tokens
    core_hits = [t for t in core_attr_tokens if t in ctoks or t in tl]
    own_hits = [t for t in own_tokens if t in ctoks]
    excl_hits = []
    for ex in (excluded_attrs or []):
        exn = _norm_kw(ex)
        if exn and len(exn) >= 3 and re.search(rf"(?<!\w){re.escape(exn)}(?!\w)", tl):
            excl_hits.append(exn)

    score = 35.0
    if core_attr_tokens:
        score += 40.0 * (len(core_hits) / max(1, len(core_attr_tokens)))
    if own_tokens:
        score += 20.0 * min(1.0, len(own_hits) / max(1, min(6, len(own_tokens))))
    if cand.get("source_seed"):
        score += 22.0
    if cand.get("source_related"):
        score += 8.0
    # Penalize attribute conflicts
    score -= 14.0 * len(excl_hits)
    # Price proximity bonus (within 0.45x .. 2.2x of our price)
    cp = _fnum(cand.get("price"))
    if own_price > 0 and cp > 0:
        ratio = cp / own_price
        if 0.45 <= ratio <= 2.2:
            score += 6.0
        elif ratio < 0.25 or ratio > 3.5:
            score -= 10.0

    # BSR & monthly sales health
    bsr = int(cand.get("bsr") or 0)
    ms = int(cand.get("monthly_sales") or 0)
    if bsr > 0 and bsr <= 30000:
        score += 6.0
    elif bsr > 100000:
        score -= 15.0
    if ms >= 300:
        score += 4.0

    score = max(0, min(100, int(round(score))))

    # Classify into Ecomtool `强弱同款` + 林倩芬 `高潜新品`
    avail_date = str(cand.get("available_date") or "")[:10]
    is_new = False
    if re.match(r"^\d{4}-\d{2}-\d{2}$", avail_date):
        try:
            age_d = (date.today() - date.fromisoformat(avail_date)).days
            is_new = age_d <= 210
        except Exception:
            pass
    growth = _fnum(cand.get("sales_growth"))
    if cand.get("source_new_growth") or (is_new and (growth >= 0.25 or ms >= 200)):
        tier = "高潜新品"
    elif ms >= 500 or (0 < bsr <= 25000):
        tier = "强势同款"
    else:
        tier = "弱势同款"

    reasons = []
    if cand.get("source_seed"):
        reasons.append("人工种子竞品")
    if core_hits:
        reasons.append("命中:" + "/".join(core_hits[:4]))
    if tier == "高潜新品" and growth > 0:
        reasons.append(f"新品增速+{growth*100:.0f}%")
    if excl_hits:
        reasons.append("⚠️含排除词:" + "/".join(excl_hits[:3]))

    return score, tier, " · ".join(reasons) or "类目同款候选"


def discover_competitors(shop_label, parent_asin, listing_detail, seed_asins=None, core_keywords=None,
                         bsr_max=100000, include_new_growth=True, own_title_override=""):
    """Stage 1: AI + SellerSprite MCP 3-way competitor discovery -> returns candidate pool for human confirmation!"""
    mp = SHOP_TO_MP.get(shop_label, "US")
    s = (listing_detail or {}).get("summary") or {}
    m = (listing_detail or {}).get("market") or {}
    prof = m.get("profile") or {}
    hero_asin = s.get("hero_asin") or parent_asin
    own_title = own_title_override or s.get("live_title") or s.get("short_name") or ""
    own_price = _fnum((m.get("our_ss") or {}).get("price"))
    excluded_attrs = list(dict.fromkeys((prof.get("auto_excluded_attrs") or []) + (prof.get("manual_excluded_attrs") or [])))

    # Clean inputs
    seed_asins_clean = []
    for a in (seed_asins or []):
        au = str(a or "").strip().upper()
        if re.match(r"^B[0-9A-Z]{9}$", au) and au != parent_asin and au != hero_asin and au not in seed_asins_clean:
            seed_asins_clean.append(au)

    core_kws_clean = [_norm_kw(k) for k in (core_keywords or []) if _norm_kw(k)]
    if not core_kws_clean:
        auto_kws, _ = extract_seed_keywords_from_listing(listing_detail)
        core_kws_clean = auto_kws[:2]

    core_attr_tokens = []
    for kw in core_kws_clean:
        for t in _tokenize(kw):
            if t not in STOPWORDS and t not in core_attr_tokens:
                core_attr_tokens.append(t)
    own_tokens = [t for t in _tokenize(own_title) if t not in STOPWORDS and t not in OWN_BRANDS][:14]

    cli = SellerSpriteMCPClient("ss_mcp")
    candidates = {}
    own_asins_skip = {parent_asin.upper(), hero_asin.upper()}
    for ch in (listing_detail or {}).get("children") or []:
        if ch.get("asin"):
            own_asins_skip.add(str(ch["asin"]).upper())

    def _upsert_cand(raw, src_flag):
        a = str(raw.get("asin") or "").strip().upper()
        if not a or a in own_asins_skip:
            return
        br = str(raw.get("brand") or "").strip()
        if br.lower() in OWN_BRANDS:
            return
        bsr_val = _parse_bsr_num(raw)
        cur = candidates.get(a) or {
            "asin": a, "parent": str(raw.get("parent") or "").strip().upper(),
            "brand": br or "—", "title": str(raw.get("title") or ""),
            "image_url": str(raw.get("imageUrl") or raw.get("image") or ""),
            "price": round(_fnum(raw.get("price")), 2),
            "bsr": bsr_val,
            "monthly_sales": int(_fnum(raw.get("monthlySales"))),
            "sales_growth": round(_fnum(raw.get("salesGrowth")), 3),
            "rating": round(_fnum(raw.get("rating")), 1),
            "reviews": int(_fnum(raw.get("reviewCount"))),
            "available_date": str(raw.get("availableDate") or "")[:10],
            "badges": raw.get("badges") or [],
            "variations": int(_fnum(raw.get("variations"), 1)) or 1,
            "is_best_variant": bool(raw.get("bestSellingVariant")),
            "source_seed": False, "source_related": False,
            "source_kw_top": False, "source_new_growth": False,
            "sources": [],
        }
        # Fill missing fields if newer response is richer
        if not cur["parent"] and raw.get("parent"):
            cur["parent"] = str(raw["parent"]).strip().upper()
        if not cur["title"] and raw.get("title"):
            cur["title"] = str(raw["title"])
        if not cur["image_url"] and (raw.get("imageUrl") or raw.get("image")):
            cur["image_url"] = str(raw.get("imageUrl") or raw.get("image"))
        if cur["bsr"] <= 0 and bsr_val > 0:
            cur["bsr"] = bsr_val
        if cur["monthly_sales"] <= 0 and _fnum(raw.get("monthlySales")) > 0:
            cur["monthly_sales"] = int(_fnum(raw.get("monthlySales")))
        if cur["price"] <= 0 and _fnum(raw.get("price")) > 0:
            cur["price"] = round(_fnum(raw.get("price")), 2)
        if not cur["available_date"] and raw.get("availableDate"):
            cur["available_date"] = str(raw["availableDate"])[:10]
        if cur["sales_growth"] == 0 and _fnum(raw.get("salesGrowth")) != 0:
            cur["sales_growth"] = round(_fnum(raw.get("salesGrowth")), 3)
        if int(_fnum(raw.get("variations"), 0)) > cur.get("variations", 1):
            cur["variations"] = int(_fnum(raw.get("variations"), 1))
        if raw.get("bestSellingVariant"):
            cur["is_best_variant"] = True
        cur[src_flag] = True
        lbl_map = {
            "source_seed": "人工种子", "source_related": "关联竞品",
            "source_kw_top": "大类Top畅销", "source_new_growth": "高增长新品",
        }
        if lbl_map[src_flag] not in cur["sources"]:
            cur["sources"].append(lbl_map[src_flag])
        candidates[a] = cur

    inc_fields = [
        "asin", "parent", "title", "imageUrl", "brand", "price", "bsr", "rating",
        "reviewCount", "monthlySales", "salesGrowth", "availableDate", "badges",
        "variations", "bestSellingVariant",
    ]

    # Route A1: Enrich human-provided seed ASINs directly via `asin_list`
    if seed_asins_clean:
        r_seed = cli.call_tool("asin_list", {
            "marketplace": mp, "asins": seed_asins_clean[:20],
            "includeFields": inc_fields, "page": {"cursor": 0, "size": 40},
        })
        for it in _extract_ss_items(r_seed):
            _upsert_cand(it, "source_seed")

    # Route A2: Related competitors from hero ASIN (or first seed ASIN)
    rel_target = hero_asin if re.match(r"^B[0-9A-Z]{9}$", hero_asin) else (seed_asins_clean[0] if seed_asins_clean else "")
    if rel_target:
        r_rel = cli.call_tool("asin_related_list", {
            "marketplace": mp, "asin": rel_target,
            "relations": ["MIB", "CSI", "COB", "MIE", "VAV", "BAV", "SP"],
            "page": {"cursor": 0, "size": 30},
        })
        for it in _extract_ss_items(r_rel):
            _upsert_cand(it, "source_related")

    # Route B: Core attribute keyword search with BSR <= bsr_max (default 100,000), bestSellingVariant=True
    for kw in core_kws_clean[:2]:
        r_top = cli.call_tool("asin_list", {
            "marketplace": mp, "keyword": kw, "matchType": "PHRASE",
            "bsr": {"min": 1, "max": int(bsr_max or 100000)},
            "bestSellingVariant": True,
            "orderField": "total_units", "desc": True,
            "includeFields": inc_fields,
            "page": {"cursor": 0, "size": 35},
        })
        items_top = _extract_ss_items(r_top)
        # Fallback to FUZZY if strict PHRASE returned < 8 candidates
        if len(items_top) < 8 and len(kw.split()) >= 3:
            r_top2 = cli.call_tool("asin_list", {
                "marketplace": mp, "keyword": " ".join(kw.split()[:3]), "matchType": "PHRASE",
                "bsr": {"min": 1, "max": int(bsr_max or 100000)},
                "bestSellingVariant": True,
                "orderField": "total_units", "desc": True,
                "includeFields": inc_fields,
                "page": {"cursor": 0, "size": 30},
            })
            items_top.extend(_extract_ss_items(r_top2))
        for it in items_top:
            _upsert_cand(it, "source_kw_top")

    # Route C: Fast-growing New Launches (<= 6 months, BSR <= bsr_max, sorted by total_units_growth)
    if include_new_growth and core_kws_clean:
        r_new = cli.call_tool("asin_list", {
            "marketplace": mp, "keyword": core_kws_clean[0], "matchType": "PHRASE",
            "bsr": {"min": 1, "max": int(bsr_max or 100000)},
            "availableMonth": 6,
            "bestSellingVariant": True,
            "orderField": "total_units_growth", "desc": True,
            "includeFields": inc_fields,
            "page": {"cursor": 0, "size": 20},
        })
        for it in _extract_ss_items(r_new):
            _upsert_cand(it, "source_new_growth")

    # Enrich candidates missing parent/BSR/variations (e.g. from `asin_related_list`) in 1 batch `asin_list` call!
    missing_meta = [a for a, c in candidates.items() if not c.get("parent") or c.get("bsr", 0) <= 0][:40]
    if missing_meta:
        try:
            r_enr = cli.call_tool("asin_list", {
                "marketplace": mp, "asins": missing_meta,
                "includeFields": inc_fields, "page": {"cursor": 0, "size": 40},
            })
            for it in _extract_ss_items(r_enr):
                a_e = str(it.get("asin") or "").strip().upper()
                if a_e in candidates:
                    c = candidates[a_e]
                    if it.get("parent"):
                        c["parent"] = str(it["parent"]).strip().upper()
                    bsr_e = _parse_bsr_num(it)
                    if bsr_e > 0:
                        c["bsr"] = bsr_e
                    if _fnum(it.get("monthlySales")) > c["monthly_sales"]:
                        c["monthly_sales"] = int(_fnum(it.get("monthlySales")))
                    if _fnum(it.get("price")) > 0 and c["price"] <= 0:
                        c["price"] = round(_fnum(it.get("price")), 2)
                    if it.get("availableDate") and not c["available_date"]:
                        c["available_date"] = str(it["availableDate"])[:10]
                    if int(_fnum(it.get("variations"), 0)) > c.get("variations", 1):
                        c["variations"] = int(_fnum(it.get("variations"), 1))
                    if it.get("bestSellingVariant"):
                        c["is_best_variant"] = True
        except Exception:
            pass

    # Score, deduplicate by parent ASIN (preferring best-selling hero variant so sibling variants never waste slots!),
    # and auto-preselect top 15 distinct competitor listings
    scored = []
    for a, c in candidates.items():
        if not c["source_seed"] and c["bsr"] > 0 and c["bsr"] > int(bsr_max or 100000):
            continue
        ai_score, tier, reason = _ai_score_competitor(c, own_tokens, core_attr_tokens, excluded_attrs, own_price)
        c["ai_score"] = ai_score
        c["tier"] = tier
        c["ai_reason"] = reason
        scored.append(c)

    # Prefer best-selling hero variant per parent, then human seed, then AI score & monthly sales
    scored.sort(key=lambda x: (not x.get("is_best_variant"), not x["source_seed"], -x["ai_score"], -x["monthly_sales"]))
    by_parent = {}
    for c in scored:
        pk = c.get("parent") or c["asin"]
        if pk not in by_parent:
            c["sibling_asins"] = []
            by_parent[pk] = c
        else:
            rep = by_parent[pk]
            # Merge source flags/tags onto the parent's hero representative
            if c["source_seed"]:
                rep["source_seed"] = True
            for src in c.get("sources") or []:
                if src not in rep["sources"]:
                    rep["sources"].append(src)
            if c["asin"] not in rep["sibling_asins"]:
                rep["sibling_asins"].append(c["asin"])
            if c["ai_score"] > rep["ai_score"]:
                rep["ai_score"] = c["ai_score"]
    deduped = list(by_parent.values())
    deduped.sort(key=lambda x: (not x["source_seed"], -x["ai_score"], -x["monthly_sales"]))

    # Auto-preselect: all human seeds + top high-relevance bestsellers/new-launches up to 15 (max 20 allowed by MCP)
    sel_cnt = 0
    for c in deduped:
        if c["source_seed"] or (sel_cnt < 15 and c["ai_score"] >= 55):
            c["selected"] = True
            sel_cnt += 1
        else:
            c["selected"] = False

    q_rem = cli.call_tool("quota_remaining", {}).get("remainingUnits")

    # Preserve existing library sections if already built, updating candidate pool
    doc = load_kwlib(shop_label, parent_asin) or {
        "version": "v4.3-KwLib",
        "shop_label": shop_label,
        "marketplace": mp,
        "parent_asin": parent_asin,
        "hero_asin": hero_asin,
        "short_name": s.get("short_name") or parent_asin,
        "own_title": own_title,
        "keywords": [],
        "roots": [],
        "bigrams": [],
        "manual_root_overrides": {},
        "copy_draft": {"title": own_title, "bullets": "", "description": "", "search_terms": ""},
        "ppc_plan": {},
    }
    doc["seed_asins"] = seed_asins_clean
    doc["core_keywords"] = core_kws_clean
    doc["bsr_max"] = int(bsr_max or 100000)
    doc["competitors"] = deduped[:45]
    doc["last_charged_units"] = cli.total_charged
    doc["quota_remaining"] = q_rem
    save_kwlib(shop_label, parent_asin, doc)
    return doc


def lookup_manual_asins(shop_label, parent_asin, listing_detail, asins_to_add):
    """Fetch SellerSprite metadata for operator-pasted manual competitor ASINs and merge into candidate pool."""
    mp = SHOP_TO_MP.get(shop_label, "US")
    clean = []
    for a in (asins_to_add or []):
        au = str(a or "").strip().upper()
        if re.match(r"^B[0-9A-Z]{9}$", au) and au not in clean:
            clean.append(au)
    if not clean:
        raise ValueError("请输入至少一个有效的 10 位 ASIN（如 B0XXXXXXXX）")

    cli = SellerSpriteMCPClient("ss_mcp")
    r = cli.call_tool("asin_list", {
        "marketplace": mp, "asins": clean[:20],
        "includeFields": [
            "asin", "parent", "title", "imageUrl", "brand", "price", "bsr", "rating",
            "reviewCount", "monthlySales", "salesGrowth", "availableDate", "badges",
            "variations", "bestSellingVariant",
        ],
        "page": {"cursor": 0, "size": 40},
    })
    by_a = {str(it.get("asin") or "").upper(): it for it in _extract_ss_items(r)}
    doc = load_kwlib(shop_label, parent_asin)
    s = (listing_detail or {}).get("summary") or {}
    if not doc:
        doc = {
            "version": "v4.3-KwLib", "shop_label": shop_label, "marketplace": mp,
            "parent_asin": parent_asin, "hero_asin": s.get("hero_asin") or parent_asin,
            "short_name": s.get("short_name") or parent_asin,
            "own_title": s.get("live_title") or "",
            "seed_asins": [], "core_keywords": [], "bsr_max": 100000,
            "competitors": [], "keywords": [], "roots": [], "bigrams": [],
            "manual_root_overrides": {}, "copy_draft": {"title": s.get("live_title") or "", "bullets": "", "description": "", "search_terms": ""},
            "ppc_plan": {},
        }

    existing = {c["asin"]: c for c in (doc.get("competitors") or [])}
    added = []
    for a in clean:
        raw = by_a.get(a) or {"asin": a}
        bsr_v = _parse_bsr_num(raw)
        ms = int(_fnum(raw.get("monthlySales")))
        tier = "强势同款" if (ms >= 500 or (0 < bsr_v <= 25000)) else "弱势同款"
        obj = existing.get(a) or {
            "asin": a, "parent": str(raw.get("parent") or "").upper(),
            "brand": str(raw.get("brand") or "—"), "title": str(raw.get("title") or f"人工补录竞品 {a}"),
            "image_url": str(raw.get("imageUrl") or ""),
            "price": round(_fnum(raw.get("price")), 2), "bsr": bsr_v,
            "monthly_sales": ms, "sales_growth": round(_fnum(raw.get("salesGrowth")), 3),
            "rating": round(_fnum(raw.get("rating")), 1), "reviews": int(_fnum(raw.get("reviewCount"))),
            "available_date": str(raw.get("availableDate") or "")[:10],
            "badges": raw.get("badges") or [],
            "variations": int(_fnum(raw.get("variations"), 1)) or 1,
            "is_best_variant": bool(raw.get("bestSellingVariant")),
            "source_seed": True, "sources": ["人工补录"],
            "ai_score": 95, "tier": tier, "ai_reason": "运营人工指定确认竞品",
        }
        obj["selected"] = True
        obj["source_seed"] = True
        if "人工补录" not in obj.get("sources", []):
            obj.setdefault("sources", []).insert(0, "人工补录")
        existing[a] = obj
        added.append(a)

    # Put manually added / selected items at the top
    comps = list(existing.values())
    comps.sort(key=lambda x: (not x.get("selected"), not x.get("source_seed"), -int(x.get("ai_score") or 0), -int(x.get("monthly_sales") or 0)))
    doc["competitors"] = comps
    doc["last_charged_units"] = cli.total_charged
    doc["quota_remaining"] = cli.call_tool("quota_remaining", {}).get("remainingUnits")
    save_kwlib(shop_label, parent_asin, doc)
    return doc, added


def _classify_root_bucket(root, is_irrelevant, comp_brands=None):
    if is_irrelevant:
        return "🚫 不相关/提前否定"
    toks = root.split()
    cb = comp_brands or KNOWN_COMP_BRANDS
    if any(t in cb for t in toks):
        return "🚫 竞品品牌词根"
    if any(t in FOREIGN_ROOTS for t in toks):
        return "🌐 小语种词根"
    if any(t in BUCKET_MATERIAL for t in toks):
        return "💎 材质工艺"
    if any(t in BUCKET_BODY_STRUCT for t in toks):
        return "📍 部位/款式结构"
    if any(t in BUCKET_SIZE_SPEC for t in toks):
        return "📏 尺寸/规格/色系"
    if any(t in BUCKET_AUDIENCE_SCENE for t in toks):
        return "🎁 人群/场景/送礼"
    return "🏷️ 核心产品词根"


def recompute_kwlib_analytics(doc, listing_detail=None):
    """
    Pure-local deterministic recomputation (0 MCP calls!):
      1) Grades every keyword into Ecomtool S(四黄)/A(二阶四黄)/B(中度拓展)/C(弱相关)/D(不相关排除)
      2) Decomposes 1-gram & 2-gram roots, ranks by importance, separates Relevant vs Irrelevant Negative roots
      3) Runs Ecomtool Copy Coverage Audit (`埋词检测表`) & generates <=250B Search Terms suggestion
      4) Generates 3-Batch PPC Launch Architecture + Pre-Launch Negative Phrase Pack
    Called both right after `build_keyword_library` AND instantaneously when an operator toggles any root!
    """
    raw_kws = doc.get("keywords") or []
    confirmed_comps = [c for c in (doc.get("competitors") or []) if c.get("selected")]
    n_comps = max(1, int(doc.get("distinct_comp_parents") or len(confirmed_comps)))
    strong_set = {c["asin"] for c in confirmed_comps if c.get("tier") == "强势同款"}
    m_ov = doc.get("manual_root_overrides") or {}

    # Dynamically harvest ALL competitor brand tokens (excluding generic safe words & our own brands)
    dyn_comp_brands = set(KNOWN_COMP_BRANDS)
    for c in (doc.get("competitors") or []):
        btoks = _tokenize(c.get("brand") or "")
        for bt in btoks:
            if len(bt) >= 4 and bt not in GENERIC_SAFE_WORDS and not bt.isdigit():
                dyn_comp_brands.add(bt)

    # Seed auto-excluded roots from Product Profile (e.g., colors/attributes we do NOT sell)
    prof = ((listing_detail or {}).get("market") or {}).get("profile") or {}
    profile_excl = set()
    for ex in (prof.get("auto_excluded_attrs") or []) + (prof.get("manual_excluded_attrs") or []):
        exn = _norm_kw(ex)
        if exn:
            profile_excl.add(exn)

    # Own product tokens (title + bullets + core keywords — protect real attributes from false auto-negation!)
    cd_init = doc.get("copy_draft") or {}
    own_full_txt = (
        (doc.get("own_title") or "") + " "
        + (cd_init.get("title") or "") + " "
        + (cd_init.get("bullets") or "")[:1200] + " "
        + " ".join(doc.get("core_keywords") or [])
    )
    own_toks = set(_tokenize(own_full_txt))
    # Remove any competitor brand accidentally matching our own tokens
    dyn_comp_brands -= own_toks

    # Derive strict cross-material / cross-category auto-conflicts ONLY when own product clearly declares its class
    auto_material_conflicts = set()
    if "titanium" in own_toks or "f136" in own_toks or "g23" in own_toks:
        for m in ("sterling", "925", "stainless", "surgical", "steel", "brass", "copper", "plastic", "acrylic", "silicone"):
            if m not in own_toks:
                auto_material_conflicts.add(m)
    if "moissanite" in own_toks:
        for g in ("cz", "zirconia", "cubic", "opal", "pearl", "emerald", "ruby", "sapphire", "amethyst", "turquoise"):
            if g not in own_toks:
                auto_material_conflicts.add(g)
    auto_form_conflicts = set()
    if own_toks & {"earring", "earrings", "stud", "studs"}:
        for f in ("nose", "nostril", "septum", "belly", "navel", "nipple", "tongue", "lip",
                  "hoop", "hoops", "huggie", "huggies", "dangle", "drop", "cuff", "clip", "magnetic",
                  "necklace", "necklaces", "bracelet", "bracelets", "anklet", "ring", "rings"):
            if f not in own_toks:
                auto_form_conflicts.add(f)

    # First pass: compute Ecomtool 4-Yellow scores proportionally to confirmed competitor pool size N
    for k in raw_kws:
        t3 = int(k.get("top3_cnt") or 0)
        t8 = int(k.get("top8_cnt") or 0)
        t16 = int(k.get("top16_cnt") or 0)
        tp1 = int(k.get("page1_cnt") or 0)
        cov = float(k.get("coverage_pct") or 0.0)
        # Calibrated Ecomtool 4-Yellow for full-variation parent-level folding: Top3 / Top8 / Top16 / Page-1(Top48)
        y1 = t3 >= 1
        y2 = t8 >= max(2, int(round(n_comps * 0.15)))
        y3 = t16 >= max(2, int(round(n_comps * 0.22)))
        y4 = tp1 >= max(4, int(round(n_comps * 0.35))) or cov >= 65.0
        y_cnt = int(y1) + int(y2) + int(y3) + int(y4)
        k["yellow_flags"] = [y1, y2, y3, y4]
        k["yellow_count"] = y_cnt
        rel = min(100, int(round(cov * 0.55 + y_cnt * 10.0 + min(3, t3) * 4.0 + (5.0 if k.get("strong_hit_cnt", 0) >= 2 else 0.0))))
        k["base_rel_score"] = rel

    # Second pass: 1-gram & 2-gram root extraction & statistical aggregation
    root_stats = defaultdict(lambda: {
        "freq": 0, "sum_vol": 0, "sa_freq": 0, "cov_sum": 0.0, "yellow_sum": 0, "sample_kws": [],
    })
    bigram_stats = defaultdict(lambda: {
        "freq": 0, "sum_vol": 0, "sa_freq": 0, "cov_sum": 0.0, "sample_kws": [],
    })
    for k in raw_kws:
        kw = k["keyword"]
        vol = int(k.get("vol") or 0)
        cov = float(k.get("coverage_pct") or 0.0)
        yc = int(k.get("yellow_count") or 0)
        is_sa = (yc >= 2 or cov >= 40.0)
        toks = [t for t in _tokenize(kw) if t not in STOPWORDS and len(t) >= 2]
        seen_r = set()
        for t in toks:
            if t in seen_r:
                continue
            seen_r.add(t)
            rs = root_stats[t]
            rs["freq"] += 1
            rs["sum_vol"] += vol
            rs["cov_sum"] += cov
            rs["yellow_sum"] += yc
            if is_sa:
                rs["sa_freq"] += 1
            if len(rs["sample_kws"]) < 4:
                rs["sample_kws"].append(kw)
        seen_bg = set()
        for i in range(len(toks) - 1):
            bg = f"{toks[i]} {toks[i+1]}"
            if toks[i] == toks[i + 1] or bg in seen_bg:
                continue
            seen_bg.add(bg)
            bs = bigram_stats[bg]
            bs["freq"] += 1
            bs["sum_vol"] += vol
            bs["cov_sum"] += cov
            if is_sa:
                bs["sa_freq"] += 1
            if len(bs["sample_kws"]) < 3:
                bs["sample_kws"].append(kw)

    # Determine root relevance (AI auto-classification + human override wins 100%!)
    roots_out = []
    irrelevant_root_set = set()
    for r, st in root_stats.items():
        # Always evaluate brand / conflict / profile-excluded / manual-overridden roots even if freq == 1!
        auto_reason = ""
        if r in dyn_comp_brands or _is_brand_typo(r, dyn_comp_brands):
            auto_reason = "竞品品牌词(严禁埋文案/提前否定)"
        elif any(r == ex or (len(r) >= 4 and r in ex.split()) for ex in profile_excl) and r not in own_toks:
            auto_reason = "命中本品档案排除属性"
        elif r in auto_material_conflicts:
            auto_reason = "材质冲突(非本品材质·建议提前否定)"
        elif r in auto_form_conflicts:
            auto_reason = "品类/部位冲突(非本品形态)"
        elif r in ALWAYS_NOISE_ROOTS and r not in own_toks:
            auto_reason = "高频跨类/噪音词根"

        if not auto_reason and r not in m_ov and st["freq"] < 2 and st["sum_vol"] < 1200:
            continue

        avg_cov = round(st["cov_sum"] / st["freq"], 1)
        sa_ratio = round((st["sa_freq"] / st["freq"]) * 100.0, 1)
        if not auto_reason and r not in own_toks and st["freq"] >= 2 and avg_cov < 14.0 and sa_ratio == 0.0:
            auto_reason = "竞品自然位极低(<14%)"

        if r in m_ov:
            status = m_ov[r]  # "relevant" or "irrelevant"
            reason = "人工确认为高相关词根" if status == "relevant" else "人工标为不相关(提前否定)"
        else:
            status = "irrelevant" if auto_reason else "relevant"
            reason = auto_reason or ("高相关核心词根" if sa_ratio >= 50 else "相关拓展词根")

        if status == "irrelevant":
            irrelevant_root_set.add(r)

        imp = round((sa_ratio * 0.45 + avg_cov * 0.55) * math.log10(max(10, st["sum_vol"])) * (1.0 + min(1.0, st["freq"] / 25.0)), 1)
        roots_out.append({
            "root": r,
            "freq": st["freq"],
            "sum_vol": st["sum_vol"],
            "avg_cov": avg_cov,
            "sa_ratio": sa_ratio,
            "importance": imp,
            "status": status,
            "bucket": _classify_root_bucket(r, status == "irrelevant", dyn_comp_brands),
            "reason": reason,
            "manual": r in m_ov,
            "sample_kws": st["sample_kws"],
        })

    roots_out.sort(key=lambda x: (x["status"] == "irrelevant", -x["importance"], -x["sum_vol"]))

    # Bigrams (keep top 45 meaningful multi-word roots with freq >= 2)
    bigrams_out = []
    for bg, st in bigram_stats.items():
        if st["freq"] < 2:
            continue
        b_toks = bg.split()
        is_irr = any(t in irrelevant_root_set for t in b_toks) or any(bg == ex for ex in profile_excl)
        avg_cov = round(st["cov_sum"] / st["freq"], 1)
        sa_ratio = round((st["sa_freq"] / st["freq"]) * 100.0, 1)
        imp = round((sa_ratio * 0.45 + avg_cov * 0.55) * math.log10(max(10, st["sum_vol"])), 1)
        bigrams_out.append({
            "root": bg, "freq": st["freq"], "sum_vol": st["sum_vol"],
            "avg_cov": avg_cov, "sa_ratio": sa_ratio, "importance": imp,
            "status": "irrelevant" if is_irr else "relevant",
            "sample_kws": st["sample_kws"],
        })
    bigrams_out.sort(key=lambda x: (x["status"] == "irrelevant", -x["importance"], -x["sum_vol"]))
    bigrams_out = bigrams_out[:45]

    neg_phrases_extra = [ex for ex in profile_excl if " " in ex]

    # Third pass: finalize keyword 5-tier grading (S / A / B / C / D) incorporating irrelevant roots!
    tier_counts = Counter()
    p1_s_thresh = max(3, int(round(n_comps * 0.25)))
    for k in raw_kws:
        kw = k["keyword"]
        ktoks = _tokenize(kw)
        hit_neg = [t for t in ktoks if t in irrelevant_root_set]
        for ex in neg_phrases_extra:
            if re.search(rf"(?<!\w){re.escape(ex)}(?!\w)", kw):
                hit_neg.append(ex)
        hit_neg = list(dict.fromkeys(hit_neg))
        k["hit_neg_roots"] = hit_neg

        yc = k["yellow_count"]
        cov = float(k.get("coverage_pct") or 0.0)
        tp1 = int(k.get("page1_cnt") or 0)
        vol = int(k.get("vol") or 0)
        if hit_neg:
            tier, tlbl = "D", "🚫 D级·不相关排除"
        elif vol >= 100 and ((yc == 4 and cov >= 50.0) or (yc >= 3 and cov >= 65.0)):
            tier, tlbl = "S", "🟡🟡🟡🟡 S级·四黄核心词"
        elif yc >= 2 or (cov >= 45.0 and tp1 >= 2) or cov >= 55.0:
            tier, tlbl = "A", "🟡🟡 A级·二阶四黄词"
        elif cov >= 20.0 or tp1 >= 2:
            tier, tlbl = "B", "🔵 B级·中度拓展词"
        else:
            tier, tlbl = "C", "⚪ C级·弱相关泛词"
        k["tier"] = tier
        k["tier_label"] = tlbl
        tier_counts[tier] += 1

    tier_ord = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}
    raw_kws.sort(key=lambda x: (tier_ord.get(x["tier"], 9), -x["yellow_count"], -float(x.get("coverage_pct") or 0), -int(x.get("vol") or 0)))

    # Fourth pass: Ecomtool Copy Keyword Coverage Audit (`埋词检测表`, plural/stem-aware) & <=245B ST generator
    cd = doc.get("copy_draft") or {"title": doc.get("own_title") or "", "bullets": "", "description": "", "search_terms": ""}
    t_txt = str(cd.get("title") or "").lower()
    b_txt = str(cd.get("bullets") or "").lower()
    d_txt = str(cd.get("description") or "").lower()
    st_txt = str(cd.get("search_terms") or "").lower()

    def _cnt_occ(hay, needle):
        if not hay or not needle:
            return 0
        # Singular/plural stem awareness matching Amazon A9 indexing (e.g., stud <-> studs, earring <-> earrings)
        forms = {needle}
        if len(needle) >= 4:
            if needle.endswith("s") and not needle.endswith("ss"):
                forms.add(needle[:-1])
            else:
                forms.add(needle + "s")
        pat = "|".join(re.escape(f) for f in forms)
        return len(re.findall(rf"(?<!\w)(?:{pat})(?!\w)", hay))

    rel_roots = [r for r in roots_out if r["status"] == "relevant"]
    clean_en_roots = [r for r in rel_roots if r["root"] not in FOREIGN_ROOTS and r["root"] not in TYPO_NOISE_ROOTS]
    copy_audit_rows = []
    tot_rel_vol = sum(r["sum_vol"] for r in clean_en_roots[:60])
    cov_rel_vol = 0
    missing_roots_for_st = []
    seen_st_stems = set()
    for r in clean_en_roots[:60]:
        rw = r["root"]
        ct = _cnt_occ(t_txt, rw)
        cst = _cnt_occ(st_txt, rw)
        cb = _cnt_occ(b_txt, rw)
        cdesc = _cnt_occ(d_txt, rw)
        tot_c = ct + cst + cb + cdesc
        if tot_c > 0:
            cov_rel_vol += r["sum_vol"]
        else:
            stem = rw[:-1] if len(rw) >= 4 and rw.endswith("s") and not rw.endswith("ss") else rw
            if stem not in seen_st_stems:
                seen_st_stems.add(stem)
                missing_roots_for_st.append(rw)
        copy_audit_rows.append({
            "root": rw, "bucket": r["bucket"], "freq": r["freq"], "sum_vol": r["sum_vol"],
            "importance": r["importance"], "title_cnt": ct, "st_cnt": cst,
            "bullets_cnt": cb, "desc_cnt": cdesc, "total_cnt": tot_c,
        })

    # Build <=245-Byte deduplicated Search Terms suggestion (strictly excluding covered roots & foreign/typos)
    st_suggested_words = []
    st_bytes = 0
    for rw in missing_roots_for_st:
        add_b = len(rw.encode("utf-8")) + (1 if st_suggested_words else 0)
        if st_bytes + add_b <= 245:
            st_suggested_words.append(rw)
            st_bytes += add_b

    # Copywriting Placement Order Blueprint (林倩芬 + 孙子琴)
    s_kws = [k for k in raw_kws if k["tier"] == "S"]
    a_kws = [k for k in raw_kws if k["tier"] == "A"]
    b_kws = [k for k in raw_kws if k["tier"] == "B"]
    clean_title_cands = [
        k["keyword"] for k in (s_kws + a_kws)
        if int(k.get("vol") or 0) >= 200
        and not any(t in FOREIGN_ROOTS or t in TYPO_NOISE_ROOTS for t in _tokenize(k["keyword"]))
    ]
    copy_blueprint = {
        "title_front_80": clean_title_cands[:4] or [k["keyword"] for k in (s_kws + a_kws)[:4]],
        "title_mid_back_roots": [r["root"] for r in clean_en_roots if r["bucket"] in ("💎 材质工艺", "📍 部位/款式结构", "📏 尺寸/规格/色系")][:10],
        "bullets_roots": [r["root"] for r in clean_en_roots if r["bucket"] in ("🎁 人群/场景/送礼", "📍 部位/款式结构", "📏 尺寸/规格/色系")][:14],
        "st_missing_suggestion": " ".join(st_suggested_words),
        "st_missing_bytes": st_bytes,
        "covered_count": sum(1 for x in copy_audit_rows if x["total_cnt"] > 0),
        "total_checked": len(copy_audit_rows),
        "vol_coverage_pct": round((cov_rel_vol / tot_rel_vol * 100.0) if tot_rel_vol > 0 else 0.0, 1),
    }

    # Fifth pass: 3-Batch PPC Launch Architecture (林倩芬 grouping + 孙子琴 Batch-1 Exact 10-20 & ROS 10%/TOS 30%)
    def _kw_group_root(kw):
        toks = [t for t in _tokenize(kw) if t not in STOPWORDS]
        for t in toks:
            if t in BUCKET_MATERIAL or t in BUCKET_BODY_STRUCT:
                return t
        return toks[0] if toks else "core"

    # Batch 1: Top 10-20 S/A core terms prioritized by Relevance FIRST (S > A, yellow_count, coverage_pct) then vol!
    b1_pool = [
        k for k in (s_kws + a_kws)
        if int(k.get("vol") or 0) >= 300
        and not any(t in FOREIGN_ROOTS for t in _tokenize(k["keyword"]))
    ]
    if len(b1_pool) < 12:
        b1_pool = [k for k in (s_kws + a_kws) if int(k.get("vol") or 0) > 0][:20]
    b1_pool = sorted(
        b1_pool,
        key=lambda x: (
            0 if x["tier"] == "S" else 1,
            -int(x.get("yellow_count") or 0),
            -round(float(x.get("coverage_pct") or 0.0) / 10.0),
            -int(x.get("vol") or 0),
        ),
    )[:18]

    b1_groups = defaultdict(list)
    for k in b1_pool:
        vol = int(k.get("vol") or 0)
        v_tier = "大词(≥1万)" if vol >= 10000 else ("中词(2k-1万)" if vol >= 2000 else "精准长尾(<2k)")
        grp = f"{_kw_group_root(k['keyword'])} · {v_tier}"
        cpc = _fnum(k.get("bid"), 0.8)
        b1_groups[grp].append({
            "keyword": k["keyword"], "tier": k["tier"], "vol": vol,
            "coverage_pct": k.get("coverage_pct", 0), "yellow_count": k.get("yellow_count", 0),
            "cpc": round(cpc, 2), "suggest_bid": round(cpc * 0.95, 2) if cpc > 0 else 0.75,
            "purchase_rate": k.get("purchase_rate", 0), "own_rank": k.get("own_rank"),
        })

    # Batch 2: High-relevance mid-volume Phrase/Broad terms (200..8000 vol) + Pre-Launch Negative Phrase Pack
    b1_set = {k["keyword"] for k in b1_pool}
    b2_pool = [
        k for k in (a_kws + s_kws + b_kws)
        if k["keyword"] not in b1_set and 300 <= int(k.get("vol") or 0) <= 12000
    ][:20]

    # Batch 3: Late-stage broad high-volume expansion terms
    b2_set = {k["keyword"] for k in b2_pool}
    b3_pool = [
        k for k in (b_kws + [x for x in raw_kws if x["tier"] == "C"])
        if k["keyword"] not in b1_set and k["keyword"] not in b2_set and int(k.get("vol") or 0) >= 1500
    ][:15]

    neg_roots_list = [r for r in roots_out if r["status"] == "irrelevant"]
    pre_neg_pack = [r["root"] for r in neg_roots_list] + [ex for ex in neg_phrases_extra if ex not in irrelevant_root_set]

    doc["keywords"] = raw_kws
    doc["roots"] = roots_out
    doc["bigrams"] = bigrams_out
    doc["copy_audit"] = copy_audit_rows
    doc["copy_blueprint"] = copy_blueprint
    doc["ppc_plan"] = {
        "batch1_count": len(b1_pool),
        "batch1_strategy": "首批精选 10–20 个 S级四黄 / A级二阶四黄词建【SP精准(Exact)】，按词根与流量层级拆组；初始按市场 CPC×0.95 出价，版位先不加价（或轻加 ROS +10% / TOS +30%），跑出实盘 CPC 与转化后再阶梯加码。",
        "batch1_groups": [{"group": g, "keywords": kws} for g, kws in sorted(b1_groups.items(), key=lambda x: -sum(z["vol"] for z in x[1]))],
        "batch2_strategy": "二批将高相关中等搜索量词建【SP词组/广泛(Phrase/Broad)】，开跑首日即提前挂载右侧「提前否定词根清单(Negative Phrase)」，控预算安全拓词。",
        "batch2_keywords": [
            {"keyword": k["keyword"], "tier": k["tier"], "vol": k["vol"], "coverage_pct": k["coverage_pct"], "cpc": k["bid"]}
            for k in b2_pool
        ],
        "batch3_strategy": "后期自然权重与评论企稳后，再择机放开高搜泛词（B/C级）做广泛拓词放量，冷启动期严禁提前硬打。",
        "batch3_keywords": [
            {"keyword": k["keyword"], "tier": k["tier"], "vol": k["vol"], "coverage_pct": k["coverage_pct"], "cpc": k["bid"]}
            for k in b3_pool
        ],
        "pre_neg_roots": pre_neg_pack,
    }
    doc["stats"] = {
        "confirmed_comps": int(doc.get("distinct_comp_parents") or len(confirmed_comps)),
        "expanded_variants": int(doc.get("expanded_variant_count") or len(confirmed_comps)),
        "strong_comps": len(strong_set),
        "new_growth_comps": sum(1 for c in confirmed_comps if c.get("tier") == "高潜新品"),
        "total_keywords": len(raw_kws),
        "tier_counts": dict(tier_counts),
        "relevant_roots": len(rel_roots),
        "irrelevant_roots": len(neg_roots_list),
        "copy_vol_coverage_pct": copy_blueprint["vol_coverage_pct"],
    }
    return doc


def build_keyword_library(shop_label, parent_asin, listing_detail, confirmed_asins=None,
                          competitor_tiers=None, pages=3, fetch_own_copy=True):
    """
    Stage 2-5 Full Build (ALL_VARIATIONS + Parent-Level Best-Rank Folding!):
      1) Batch `asin_detail(variationList)` on confirmed competitors (<=20 ASINs in 1 call) to map EVERY
         child variation (including best-selling hero variants!) back to its exact Parent Listing.
      2) Batch `keyword_asin_list(variationScope="ALL_VARIATIONS")` across `pages` pages (300-400 keywords)
         so EVERY high-value competitor's full sub-variants are included with zero hero-variant omissions!
      3) Fold `matchedAsins` at Parent Listing level taking `min(rank)` across ALL child variations of each
         competitor (no double-counting siblings, zero missed Top-3/Top-8/Top-16/Page-1 ranks!).
      4) Fetch our OWN listing's `ALL_VARIATIONS` natural rank so `本品自然位` reflects our best child rank!
    """
    t0 = time.time()
    mp = SHOP_TO_MP.get(shop_label, "US")
    s = (listing_detail or {}).get("summary") or {}
    hero_asin = s.get("hero_asin") or parent_asin
    doc = load_kwlib(shop_label, parent_asin)
    if not doc:
        raise ValueError("请先在第 1 步抓取或补录竞品池后再反查词库")

    # Apply human selection & tier confirmations
    if confirmed_asins is not None:
        sel_set = {str(a).strip().upper() for a in confirmed_asins if str(a).strip()}
        for c in doc.get("competitors") or []:
            c["selected"] = c["asin"] in sel_set
    if competitor_tiers:
        for c in doc.get("competitors") or []:
            if c["asin"] in competitor_tiers:
                c["tier"] = competitor_tiers[c["asin"]]

    selected_comps = [c for c in (doc.get("competitors") or []) if c.get("selected")][:20]
    if len(selected_comps) < 2:
        raise ValueError("请至少勾选确认 2 个高相关竞品（推荐 8–18 个）以保证收录占比与四黄词判定准确！")

    comp_asins = [c["asin"] for c in selected_comps]
    cli = SellerSpriteMCPClient("ss_mcp")

    # 0. Collect our own listing's ALL child ASINs (from Sellfox detail + parent/hero)
    own_asin_set = {str(parent_asin).upper(), str(hero_asin).upper()}
    for sku_row in (listing_detail or {}).get("skus") or []:
        sa = str(sku_row.get("asin") or "").strip().upper()
        if sa:
            own_asin_set.add(sa)

    # 1. Batch `asin_detail(variationList)` on all selected competitors (1 call!) -> exact child->parent map!
    child_to_parent = {}
    parent_tier_map = {}
    comp_by_asin = {c["asin"]: c for c in selected_comps}
    try:
        r_det = cli.call_tool("asin_detail", {
            "marketplace": mp,
            "asins": comp_asins,
            "includeFields": ["asin", "parentAsin", "variationList", "bsr", "monthlySales"],
        })
        for it in _extract_ss_items(r_det):
            a = str(it.get("asin") or "").strip().upper()
            p_asin = str(it.get("parentAsin") or "").strip().upper()
            vlist = it.get("variationList") or []
            pk = p_asin or a
            if a in comp_by_asin:
                cobj = comp_by_asin[a]
                if p_asin:
                    cobj["parent"] = p_asin
                cobj["variations"] = max(len(vlist), int(cobj.get("variations") or 1))
            child_to_parent[a] = pk
            if p_asin:
                child_to_parent[p_asin] = pk
            for v in vlist:
                va = str((v.get("asin") if isinstance(v, dict) else v) or "").strip().upper()
                if va:
                    child_to_parent[va] = pk
    except Exception:
        pass

    # Fallback map for any selected competitor missing from `asin_detail`
    distinct_parents = []
    for c in selected_comps:
        a = c["asin"]
        pk = child_to_parent.get(a) or (str(c.get("parent") or "").strip().upper() or a)
        child_to_parent[a] = pk
        if pk not in distinct_parents:
            distinct_parents.append(pk)
        if c.get("tier") == "强势同款" or pk not in parent_tier_map:
            parent_tier_map[pk] = c.get("tier") or "强势同款"

    # Send 1 representative ASIN per distinct parent to `keyword_asin_list(ALL_VARIATIONS)` (cleaner + avoids redundant expansion!)
    rep_asins_by_parent = {}
    for c in selected_comps:
        pk = child_to_parent[c["asin"]]
        if pk not in rep_asins_by_parent or c.get("is_best_variant") or c.get("monthly_sales", 0) > rep_asins_by_parent[pk].get("monthly_sales", 0):
            rep_asins_by_parent[pk] = c
    query_asins = [c["asin"] for c in rep_asins_by_parent.values()][:20]
    distinct_parent_set = set(distinct_parents)
    strong_parent_set = {pk for pk, t in parent_tier_map.items() if t == "强势同款"}
    n_comps = max(1, len(distinct_parents))

    # 2. Batch reverse ALL confirmed competitors with `variationScope="ALL_VARIATIONS"`!
    #    Expands EVERY parent into ALL its child variations so NO hero variant is ever missed!
    inc_kw_fields = [
        "keyword", "searchVolume", "searchesRank", "trafficShare", "trafficWordTypes",
        "purchases", "purchaseRate", "products", "supplyDemandRatio", "bid", "ppc",
        "titleDensity", "spr", "monopolyClickRate", "adProducts", "bestRank", "bestAdRank", "matchedAsins",
    ]
    kw_by_text = {}
    expanded_variant_count = len(child_to_parent)
    pages = max(1, min(4, int(pages or 3)))
    for pg in range(pages):
        res = cli.call_tool("keyword_asin_list", {
            "marketplace": mp,
            "asins": query_asins,
            "dataRange": "LAST_30_DAYS",
            "variationScope": "ALL_VARIATIONS",
            "orderField": "relationAsin",
            "orderDesc": True,
            "includeFields": inc_kw_fields,
            "page": {"cursor": pg * 100, "size": 100},
        })
        if pg == 0 and isinstance(res, dict):
            sm = res.get("summary") or {}
            if int(_fnum(sm.get("analyzedAsinCount"))) > 0:
                expanded_variant_count = int(_fnum(sm.get("analyzedAsinCount")))
        items = _extract_ss_items(res)
        for it in items:
            kw = _norm_kw(it.get("keyword"))
            if kw and kw not in kw_by_text:
                kw_by_text[kw] = it
        if len(items) < 100:
            break

    # 3. Own listing ALL_VARIATIONS natural rank (merge local cache + 1-page live ALL_VARIATIONS query!)
    own_rank_map = {}
    own_ad_map = {}
    for ok in ((listing_detail or {}).get("market") or {}).get("keywords") or []:
        okw = _norm_kw(ok.get("keyword"))
        if okw:
            if ok.get("curr_rank"):
                own_rank_map[okw] = int(ok["curr_rank"])
            if ok.get("ad_rank"):
                own_ad_map[okw] = int(ok["ad_rank"])
    own_already_in_query = any(a in own_asin_set for a in query_asins)
    if re.match(r"^B[0-9A-Z]{9}$", hero_asin) and not own_already_in_query:
        try:
            r_own = cli.call_tool("keyword_asin_list", {
                "marketplace": mp,
                "asins": [hero_asin],
                "dataRange": "LAST_30_DAYS",
                "variationScope": "ALL_VARIATIONS",
                "orderField": "trafficShare",
                "orderDesc": True,
                "includeFields": ["keyword", "bestRank", "bestAdRank"],
                "page": {"cursor": 0, "size": 100},
            })
            for oit in _extract_ss_items(r_own):
                okw = _norm_kw(oit.get("keyword"))
                if not okw:
                    continue
                br = int(_fnum(oit.get("bestRank"), 0))
                ba = int(_fnum(oit.get("bestAdRank"), 0))
                if br > 0 and (okw not in own_rank_map or br < own_rank_map[okw]):
                    own_rank_map[okw] = br
                if ba > 0 and (okw not in own_ad_map or ba < own_ad_map[okw]):
                    own_ad_map[okw] = ba
        except Exception:
            pass

    # Fetch live own Title + 5 Bullets via `asin_content_list` if bullets are currently empty
    cd = doc.get("copy_draft") or {"title": s.get("live_title") or "", "bullets": "", "description": "", "search_terms": ""}
    if fetch_own_copy and not str(cd.get("bullets") or "").strip() and re.match(r"^B[0-9A-Z]{9}$", hero_asin):
        try:
            rc = cli.call_tool("asin_content_list", {"marketplace": mp, "asin": hero_asin})
            if isinstance(rc, dict):
                tit = rc.get("title") or (rc.get("data") or {}).get("title") or ""
                bul = rc.get("bullets") or rc.get("highlight") or (rc.get("data") or {}).get("bullets") or (rc.get("data") or {}).get("highlight") or []
                if tit and not cd.get("title"):
                    cd["title"] = str(tit)
                if isinstance(bul, list) and bul:
                    cd["bullets"] = "\n".join(str(x).strip() for x in bul if str(x).strip())
                elif isinstance(bul, str) and bul.strip():
                    cd["bullets"] = bul.strip()
        except Exception:
            pass
    doc["copy_draft"] = cd

    # 4. Parse EVERY keyword folding ALL expanded child variations into Parent-Level BEST organic rank!
    #    - Never drops expanded child ASINs!
    #    - Never double-counts multiple color/size siblings of the same competitor parent!
    parsed_kws = []
    for kw, it in kw_by_text.items():
        mas = it.get("matchedAsins") or []
        parent_best = {}  # pk -> {"parent": pk, "asin": best_child_asin, "rank": best_rk, "ad_rank": best_ad, "var_hits": int}
        kw_own_rk = own_rank_map.get(kw)
        kw_own_ad = own_ad_map.get(kw)

        for ma in mas:
            a = str(ma.get("asin") or "").strip().upper()
            if not a:
                continue
            rk_i = int(_fnum(ma.get("rank"), 0)) if ma.get("rank") is not None else 0
            ad_i = int(_fnum(ma.get("adRank"), 0)) if ma.get("adRank") is not None else 0

            # Capture our own best rank across ALL our own child variations
            if a in own_asin_set:
                if rk_i > 0 and (kw_own_rk is None or rk_i < kw_own_rk):
                    kw_own_rk = rk_i
                if ad_i > 0 and (kw_own_ad is None or ad_i < kw_own_ad):
                    kw_own_ad = ad_i

            # Map child ASIN back to its parent competitor listing
            pk = child_to_parent.get(a)
            if pk is None:
                # Newly discovered sibling variant not yet in `variationList`: group cleanly by its own ASIN
                pk = a
            rec = parent_best.get(pk)
            if rec is None:
                parent_best[pk] = {
                    "parent": pk, "asin": a,
                    "rank": rk_i if rk_i > 0 else None,
                    "ad_rank": ad_i if ad_i > 0 else None,
                    "var_hits": 1,
                }
            else:
                rec["var_hits"] += 1
                if rk_i > 0 and (rec["rank"] is None or rk_i < rec["rank"]):
                    rec["rank"] = rk_i
                    rec["asin"] = a
                if ad_i > 0 and (rec["ad_rank"] is None or ad_i < rec["ad_rank"]):
                    rec["ad_rank"] = ad_i

        # Count exact Ecomtool 4-Yellow slots at distinct Parent Listing level!
        t3 = t8 = t16 = tp1 = strong_hits = 0
        best_comp_rank = None
        hit_parent_list = list(parent_best.values())
        for rec in hit_parent_list:
            rk_i = rec["rank"] or 0
            if rk_i > 0:
                if best_comp_rank is None or rk_i < best_comp_rank:
                    best_comp_rank = rk_i
                if rk_i <= 3:
                    t3 += 1
                if rk_i <= 8:
                    t8 += 1
                if rk_i <= 16:
                    t16 += 1
                if rk_i <= 48:
                    tp1 += 1
                if rec["parent"] in strong_parent_set and rk_i <= 48:
                    strong_hits += 1

        # Distinct known competitor parents hit (capped at n_comps so coverage <= 100%)
        known_hits = sum(1 for pk in parent_best if pk in distinct_parent_set)
        hit_cnt = min(n_comps, known_hits if known_hits > 0 else len(hit_parent_list))
        cov_pct = round(min(100.0, (hit_cnt / n_comps) * 100.0), 1)
        vol = int(_fnum(it.get("searchVolume")))
        prate = round(_fnum(it.get("purchaseRate")) * 100.0, 2)
        bid = round(_fnum(it.get("bid") or it.get("ppc")), 2)
        parsed_kws.append({
            "keyword": kw,
            "vol": vol,
            "searches_rank": int(_fnum(it.get("searchesRank"))),
            "purchases": int(_fnum(it.get("purchases"))),
            "purchase_rate": prate,
            "bid": bid,
            "spr": int(_fnum(it.get("spr"))),
            "title_density": int(_fnum(it.get("titleDensity"))),
            "supply_demand": round(_fnum(it.get("supplyDemandRatio")), 2),
            "monopoly_pct": round(_fnum(it.get("monopolyClickRate")) * 100.0, 1),
            "ad_products": int(_fnum(it.get("adProducts"))),
            "traffic_share_pct": round(_fnum(it.get("trafficShare")) * 100.0, 2),
            "hit_cnt": hit_cnt,
            "matched_variants_cnt": len(mas),
            "coverage_pct": cov_pct,
            "top3_cnt": t3,
            "top8_cnt": t8,
            "top16_cnt": t16,
            "page1_cnt": tp1,
            "strong_hit_cnt": strong_hits,
            "best_comp_rank": best_comp_rank,
            "own_rank": kw_own_rk,
            "own_ad_rank": kw_own_ad,
            "top_hit_asins": sorted(hit_parent_list, key=lambda x: x["rank"] or 9999)[:5],
        })

    doc["distinct_comp_parents"] = n_comps
    doc["expanded_variant_count"] = expanded_variant_count
    doc["keywords"] = parsed_kws
    doc["built_at"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")
    doc["build_sec"] = round(time.time() - t0, 2)
    doc["last_charged_units"] = cli.total_charged
    doc["quota_remaining"] = cli.call_tool("quota_remaining", {}).get("remainingUnits")
    recompute_kwlib_analytics(doc, listing_detail=listing_detail)
    save_kwlib(shop_label, parent_asin, doc)
    return doc


def toggle_root_relevance(shop_label, parent_asin, listing_detail, root, new_status):
    doc = load_kwlib(shop_label, parent_asin)
    if not doc:
        raise ValueError("尚未生成该产品的词库")
    r = _norm_kw(root)
    if new_status not in ("relevant", "irrelevant"):
        raise ValueError("状态仅支持 relevant 或 irrelevant")
    doc.setdefault("manual_root_overrides", {})[r] = new_status
    recompute_kwlib_analytics(doc, listing_detail=listing_detail)
    save_kwlib(shop_label, parent_asin, doc)
    return doc


def save_copy_draft(shop_label, parent_asin, listing_detail, title, bullets, description, search_terms):
    doc = load_kwlib(shop_label, parent_asin)
    if not doc:
        raise ValueError("尚未生成该产品的词库")
    doc["copy_draft"] = {
        "title": str(title or ""),
        "bullets": str(bullets or ""),
        "description": str(description or ""),
        "search_terms": str(search_terms or ""),
    }
    recompute_kwlib_analytics(doc, listing_detail=listing_detail)
    save_kwlib(shop_label, parent_asin, doc)
    return doc


# ============================================================
# PURE-STDLIB 6-SHEET ECOMTOOL UPGRADE `.xlsx` EXPORTER
# ============================================================
def _col_letter(idx):
    s = ""
    n = idx + 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _make_sheet_xml(rows):
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>',
    ]
    for r_idx, row in enumerate(rows, 1):
        parts.append(f'<row r="{r_idx}">')
        for c_idx, val in enumerate(row):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if val is None or val == "":
                continue
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                parts.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                txt = xml_escape(str(val))
                parts.append(f'<c r="{ref}" t="inlineStr"><is><t>{txt}</t></is></c>')
        parts.append("</row>")
    parts.append("</sheetData></worksheet>")
    return "".join(parts).encode("utf-8")


def export_kwlib_xlsx_bytes(doc):
    """Generates a real multi-sheet .xlsx workbook (pure Python stdlib, zero openpyxl needed!)."""
    sheets = []

    # Sheet 1: 竞品池(强弱同款)
    s1 = [["选中", "竞品ASIN", "强弱分层", "AI匹配分", "品牌", "价格", "大类BSR", "月销量", "增速", "评分", "评数", "上架日期", "来源", "标题"]]
    for c in doc.get("competitors") or []:
        s1.append([
            "YES" if c.get("selected") else "NO", c.get("asin"), c.get("tier"), c.get("ai_score"),
            c.get("brand"), c.get("price"), c.get("bsr"), c.get("monthly_sales"),
            round(float(c.get("sales_growth") or 0) * 100, 1), c.get("rating"), c.get("reviews"),
            c.get("available_date"), "/".join(c.get("sources") or []), c.get("title"),
        ])
    sheets.append(("1_竞品池_强弱同款", s1))

    # Sheet 2: 全量关键词库(四黄分层)
    s2 = [["分级", "四黄命中(0-4)", "关键词", "月搜索量", "收录占比%", "命中竞品数", "Top3占坑", "Top8占坑", "Top16占坑", "首页Top48占坑", "购买率%", "市场CPC", "SPR", "供需比", "本品自然位", "命中排除词根"]]
    for k in doc.get("keywords") or []:
        s2.append([
            k.get("tier_label"), k.get("yellow_count"), k.get("keyword"), k.get("vol"),
            k.get("coverage_pct"), k.get("hit_cnt"), k.get("top3_cnt"), k.get("top8_cnt"),
            k.get("top16_cnt"), k.get("page1_cnt"), k.get("purchase_rate"), k.get("bid"),
            k.get("spr"), k.get("supply_demand"), k.get("own_rank") or "",
            ", ".join(k.get("hit_neg_roots") or []),
        ])
    sheets.append(("2_关键词全库_四黄分层", s2))

    # Sheet 3: 词根分析(相关vs提前否定)
    s3 = [["状态", "词根", "属性分组", "重要性分", "词频", "加总搜索量", "均收录占比%", "S/A词占比%", "判定依据", "代表关键词"]]
    for r in doc.get("roots") or []:
        s3.append([
            "高相关" if r.get("status") == "relevant" else "不相关(提前否定)",
            r.get("root"), r.get("bucket"), r.get("importance"), r.get("freq"),
            r.get("sum_vol"), r.get("avg_cov"), r.get("sa_ratio"), r.get("reason"),
            " / ".join(r.get("sample_kws") or []),
        ])
    sheets.append(("3_词根分析_相关与否词", s3))

    # Sheet 4: 埋词检测表
    s4 = [["词根", "属性分组", "重要性分", "词频", "加总搜索量", "标题次数", "ST次数", "五点次数", "详情次数", "总次数", "埋词状态"]]
    for r in doc.get("copy_audit") or []:
        s4.append([
            r.get("root"), r.get("bucket"), r.get("importance"), r.get("freq"), r.get("sum_vol"),
            r.get("title_cnt"), r.get("st_cnt"), r.get("bullets_cnt"), r.get("desc_cnt"),
            r.get("total_cnt"), "已覆盖" if r.get("total_cnt", 0) > 0 else "漏埋(建议补ST/五点)",
        ])
    sheets.append(("4_埋词检测表", s4))

    # Sheet 5: 广告分批投放架构
    ppc = doc.get("ppc_plan") or {}
    s5 = [["投放批次", "建议分组", "匹配方式", "关键词", "四黄等级", "月搜索量", "收录占比%", "参考CPC", "建议初始Bid", "版位策略"]]
    for g in ppc.get("batch1_groups") or []:
        for k in g.get("keywords") or []:
            s5.append(["第1批(冷启精准验证)", g["group"], "EXACT", k["keyword"], k["tier"], k["vol"], k["coverage_pct"], k["cpc"], k["suggest_bid"], "先不加价或ROS+10%/TOS+30%"])
    for k in ppc.get("batch2_keywords") or []:
        s5.append(["第2批(中流量拓词)", "高相关中流量组", "PHRASE/BROAD", k["keyword"], k["tier"], k["vol"], k["coverage_pct"], k["cpc"], round(_fnum(k["cpc"]) * 0.85, 2), "首日挂提前否定词根包"])
    for k in ppc.get("batch3_keywords") or []:
        s5.append(["第3批(后期泛词扩量)", "后期大词拓词组", "BROAD", k["keyword"], k["tier"], k["vol"], k["coverage_pct"], k["cpc"], round(_fnum(k["cpc"]) * 0.75, 2), "评论与自然位企稳后再开"])
    sheets.append(("5_广告分批架构方案", s5))

    # Sheet 6: 提前否定词根清单
    s6 = [["提前否定词根(Negative Phrase)", "来源/原因", "建议操作"]]
    for r in [x for x in (doc.get("roots") or []) if x.get("status") == "irrelevant"]:
        s6.append([r["root"], r["reason"], "SP自动/广泛活动开跑首日添加词组否定"])
    sheets.append(("6_提前否定词根清单", s6))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        ct_overrides = [
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        ]
        wb_sheets = []
        wb_rels = []
        for idx, (sname, srows) in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{idx}.xml", _make_sheet_xml(srows))
            ct_overrides.append(f'<Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            wb_sheets.append(f'<sheet name="{xml_escape(sname[:31])}" sheetId="{idx}" r:id="rId{idx}"/>')
            wb_rels.append(f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>')

        z.writestr("[Content_Types].xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(ct_overrides) + '</Types>'
        ).encode("utf-8"))
        z.writestr("_rels/.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        ).encode("utf-8"))
        z.writestr("xl/workbook.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>' + "".join(wb_sheets) + '</sheets></workbook>'
        ).encode("utf-8"))
        z.writestr("xl/_rels/workbook.xml.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(wb_rels) + '</Relationships>'
        ).encode("utf-8"))
    return buf.getvalue()

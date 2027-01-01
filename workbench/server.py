# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v4.0 — Single-Listing 360° Professional Operations Workbench Server
================================================================================
Zero-dependency Python 3.8+ ThreadingHTTPServer bound to 0.0.0.0:8765 for instant
company LAN access (`http://<LAN_IP>:8765`).

Endpoints:
  GET  /                           -> Single-Page Application (`static/index.html`)
  GET  /static/<file>              -> CSS / JS static assets
  GET  /api/overview               -> Meta, Portfolio KPIs, Manager Brief + Top-3 Inspirations, 154-Listing Index
  GET  /api/listing/<shop>/<asin>  -> Complete 360° Deep-Dive Payload for ONE Listing (all 4 tabs!)
  POST /api/rebuild                -> Re-aggregates latest local pipeline JSONs in ~0.7s without restarting server
  GET  /api/health                 -> Lightweight liveness check
"""
import argparse
import gzip
import json
import mimetypes
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORKBENCH_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(WORKBENCH_DIR, "static")
if WORKBENCH_DIR not in sys.path:
    sys.path.insert(0, WORKBENCH_DIR)

from data_builder import OUT_CACHE_PATH, _detect_lan_ip, build_workbench_dataset
from kw_library import (
    SellerSpriteMCPClient,
    build_keyword_library,
    discover_competitors,
    export_kwlib_xlsx_bytes,
    extract_seed_keywords_from_listing,
    list_saved_kwlibs,
    load_kwlib,
    lookup_manual_asins,
    save_copy_draft,
    toggle_root_relevance,
)
from wb_actions import (
    load_audit_log,
    submit_card_feedback,
    submit_proactive_adjustment,
    update_product_profile,
)

_LOCK = threading.RLock()
_STATE = {"dataset": None, "overview_bytes": b"{}", "port": 8765}


def _rebuild_overview_bytes(ds):
    overview = {
        "meta": ds["meta"],
        "portfolio": ds["portfolio"],
        "manager_brief": ds["manager_brief"],
        "recent_audit_log": ds.get("recent_audit_log") or [],
        "all_cards": ds.get("all_cards") or [],
        "listings_index": ds["listings_index"],
    }
    _STATE["overview_bytes"] = json.dumps(overview, ensure_ascii=False).encode("utf-8")


def _refresh_state(port=8765, use_cache=False):
    with _LOCK:
        ds = None
        if use_cache and os.path.exists(OUT_CACHE_PATH):
            try:
                ds = json.load(open(OUT_CACHE_PATH, encoding="utf-8"))
            except Exception:
                ds = None
        if ds is None:
            ds = build_workbench_dataset(port=port, save_cache=True)
        _STATE["dataset"] = ds
        _rebuild_overview_bytes(ds)
        _STATE["port"] = port
        return ds["meta"]


class WorkbenchHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # Clean concise access log without spamming static hits
        path = getattr(self, "path", "")
        if path.startswith("/api/"):
            sys.stdout.write(f"[WB] {self.address_string()} {fmt % args}\n")
            sys.stdout.flush()

    def _send_bytes(self, data, content_type, status=200, cache_control="no-cache"):
        accept_enc = self.headers.get("Accept-Encoding", "")
        use_gzip = ("gzip" in accept_enc) and len(data) > 1024
        body = gzip.compress(data, compresslevel=5) if use_gzip else data
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(raw, "application/json; charset=utf-8", status=status)

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)

        if path == "/" or path == "/index.html":
            idx_p = os.path.join(STATIC_DIR, "index.html")
            if not os.path.exists(idx_p):
                self._send_json({"error": "index.html missing"}, status=404)
                return
            with open(idx_p, "rb") as f:
                self._send_bytes(f.read(), "text/html; charset=utf-8")
            return

        if path.startswith("/static/"):
            rel = os.path.normpath(path[len("/static/"):]).lstrip("\\/")
            full_p = os.path.abspath(os.path.join(STATIC_DIR, rel))
            if not full_p.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full_p):
                self._send_json({"error": "not found"}, status=404)
                return
            ctype, _ = mimetypes.guess_type(full_p)
            if not ctype:
                ctype = "application/octet-stream"
            if ctype.startswith("text/") or "javascript" in ctype or "json" in ctype:
                ctype += "; charset=utf-8"
            with open(full_p, "rb") as f:
                self._send_bytes(f.read(), ctype, cache_control="no-cache")
            return

        if path == "/api/health":
            with _LOCK:
                m = (_STATE["dataset"] or {}).get("meta") or {}
            self._send_json({"ok": True, "anchor_date": m.get("anchor_date"), "total_listings": m.get("total_listings")})
            return

        if path == "/api/audit-log":
            self._send_json({"ok": True, "items": load_audit_log(limit=100)})
            return

        if path == "/api/kwlib/list":
            self._send_json({"ok": True, "items": list_saved_kwlibs()})
            return

        if path == "/api/kwlib/quota":
            try:
                cli = SellerSpriteMCPClient("ss_mcp")
                q = cli.call_tool("quota_remaining", {})
                self._send_json({"ok": True, "remainingUnits": q.get("remainingUnits")})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if path.startswith("/api/kwlib/export/"):
            parts = [p for p in path[len("/api/kwlib/export/"):].split("/") if p]
            if len(parts) < 2:
                self._send_json({"error": "Expected /api/kwlib/export/<shop>/<asin>"}, status=400)
                return
            doc = load_kwlib(parts[0], parts[1])
            if not doc:
                self._send_json({"error": "词库尚未构建，请先生成词库后再导出"}, status=404)
                return
            xbytes = export_kwlib_xlsx_bytes(doc)
            fname = f"Lingxi_KwLib_{parts[0]}_{parts[1]}.xlsx"
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(xbytes)))
            self.end_headers()
            self.wfile.write(xbytes)
            return

        if path.startswith("/api/kwlib/"):
            parts = [p for p in path[len("/api/kwlib/"):].split("/") if p]
            if len(parts) < 2:
                self._send_json({"error": "Expected /api/kwlib/<shop>/<asin>"}, status=400)
                return
            sh, pa = parts[0], parts[1]
            with _LOCK:
                ds = _STATE["dataset"] or {}
                detail = (ds.get("listings_detail") or {}).get(f"{sh}|{pa}")
            doc = load_kwlib(sh, pa)
            auto_kws, auto_asins = extract_seed_keywords_from_listing(detail)
            self._send_json({
                "ok": True,
                "exists": doc is not None,
                "doc": doc,
                "suggested_keywords": auto_kws,
                "suggested_asins": auto_asins,
            })
            return

        if path == "/api/overview":
            with _LOCK:
                raw = _STATE["overview_bytes"]
            self._send_bytes(raw, "application/json; charset=utf-8")
            return

        if path.startswith("/api/listing/"):
            parts = [p for p in path[len("/api/listing/"):].split("/") if p]
            if len(parts) < 2:
                self._send_json({"error": "Expected /api/listing/<shop_label>/<parent_asin>"}, status=400)
                return
            key = f"{parts[0]}|{parts[1]}"
            with _LOCK:
                ds = _STATE["dataset"] or {}
                item = (ds.get("listings_detail") or {}).get(key)
                if item is None:
                    # Fallback: match by parent_asin across any shop
                    pa_u = parts[1].upper()
                    for k2, v2 in (ds.get("listings_detail") or {}).items():
                        if k2.endswith(f"|{pa_u}"):
                            item = v2
                            break
            if item is None:
                self._send_json({"error": f"Listing not found: {key}"}, status=404)
                return
            self._send_json(item)
            return

        self._send_json({"error": "Not found"}, status=404)

    def _read_json_body(self):
        ln = int(self.headers.get("Content-Length") or 0)
        if ln <= 0:
            return {}
        raw = self.rfile.read(min(ln, 2 * 1024 * 1024))
        return json.loads(raw.decode("utf-8"))

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/api/rebuild":
            try:
                meta = _refresh_state(port=_STATE["port"], use_cache=False)
                self._send_json({"ok": True, "meta": meta})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/card/feedback":
            try:
                payload = self._read_json_body()
                key = f"{payload.get('shop_label', '')}|{payload.get('parent_asin', '')}"
                with _LOCK:
                    ds = _STATE["dataset"] or {}
                    detail = (ds.get("listings_detail") or {}).get(key)
                    anchor = (ds.get("meta") or {}).get("anchor_date") or ""
                entry = submit_card_feedback(payload, detail, anchor)
                with _LOCK:
                    fb_obj = {
                        "status": entry["status"], "operator": entry["operator"],
                        "action_tags": entry["action_tags"], "before_after": entry["before_after"],
                        "feedback": entry["feedback"], "timestamp": entry["timestamp"],
                        "silence_until": entry["silence_until"], "feishu_synced": entry["feishu_synced"],
                    }
                    for c in ds.get("all_cards") or []:
                        if c.get("silence_key") == entry["silence_key"] or (
                            c.get("shop_label") == entry["shop_label"]
                            and c.get("parent_asin") == entry["parent_asin"]
                            and c.get("card_type") == entry["card_type"]
                            and c.get("target_object") == entry["target_object"]
                        ):
                            c["wb_feedback"] = fb_obj
                    if detail is not None:
                        for c in detail.get("cards") or []:
                            if c.get("silence_key") == entry["silence_key"] or (
                                c.get("card_type") == entry["card_type"] and c.get("target_object") == entry["target_object"]
                            ):
                                c["wb_feedback"] = fb_obj
                        detail.setdefault("timeline", []).insert(0, {
                            "record_id": entry.get("feishu_record_id") or entry["id"],
                            "push_date": entry["date"], "feedback_date": entry["date"], "timestamp": entry["timestamp"],
                            "silence_until": entry["silence_until"], "card_type": entry["card_type"],
                            "card_family": "🖥️ 中台直填", "owner": entry["operator"], "status": entry["status"],
                            "action_tags": entry["action_tags"], "before_after": entry["before_after"],
                            "feedback": entry["formatted_feedback"], "target_object": entry["target_object"],
                            "verified_stage": "T+0中台留痕", "verified_date": entry["date"],
                            "verified_grade": "⏳ 待T+3验真",
                            "verified_summary": f"中台直填留痕（{'已同步飞书' if entry['feishu_synced'] else '本地已存'}）｜{entry['before_after']}",
                            "source": "workbench",
                        })
                        detail["summary"]["history_count"] = len(detail["timeline"])
                    ds.setdefault("recent_audit_log", []).insert(0, entry)
                    ds["recent_audit_log"] = ds["recent_audit_log"][:40]
                    _rebuild_overview_bytes(ds)
                self._send_json({"ok": True, "entry": entry, "listing": detail})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/listing/adjustment":
            try:
                payload = self._read_json_body()
                key = f"{payload.get('shop_label', '')}|{payload.get('parent_asin', '')}"
                with _LOCK:
                    ds = _STATE["dataset"] or {}
                    detail = (ds.get("listings_detail") or {}).get(key)
                    anchor = (ds.get("meta") or {}).get("anchor_date") or ""
                entry = submit_proactive_adjustment(payload, detail, anchor)
                with _LOCK:
                    if detail is not None:
                        detail.setdefault("timeline", []).insert(0, {
                            "record_id": entry.get("feishu_record_id") or entry["id"],
                            "push_date": entry["date"], "feedback_date": entry["date"], "timestamp": entry["timestamp"],
                            "silence_until": entry["silence_until"], "card_type": entry["card_type"],
                            "card_family": "🖥️ 主动调整", "owner": entry["operator"], "status": entry["status"],
                            "action_tags": entry["action_tags"], "before_after": entry["before_after"],
                            "feedback": entry["formatted_feedback"], "target_object": entry["target_object"],
                            "verified_stage": "T+0中台留痕", "verified_date": entry["date"],
                            "verified_grade": "⏳ 待T+3验真",
                            "verified_summary": f"中台主动留痕（{'已同步飞书' if entry['feishu_synced'] else '本地已存'}）｜{entry['before_after']}",
                            "source": "workbench",
                        })
                        detail["summary"]["history_count"] = len(detail["timeline"])
                    ds.setdefault("recent_audit_log", []).insert(0, entry)
                    ds["recent_audit_log"] = ds["recent_audit_log"][:40]
                    _rebuild_overview_bytes(ds)
                self._send_json({"ok": True, "entry": entry, "listing": detail})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/listing/profile":
            try:
                payload = self._read_json_body()
                key = f"{payload.get('shop_label', '')}|{payload.get('parent_asin', '')}"
                with _LOCK:
                    ds = _STATE["dataset"] or {}
                    detail = (ds.get("listings_detail") or {}).get(key)
                    anchor = (ds.get("meta") or {}).get("anchor_date") or ""
                res = update_product_profile(payload, detail, anchor)
                with _LOCK:
                    if detail is not None:
                        detail["market"]["profile"] = res["profile"]
                        if res["effective_owner"]:
                            detail["summary"]["owner"] = res["effective_owner"]
                            detail["summary"]["owner_uncertain"] = False
                        detail["summary"]["is_clearance"] = res["is_clearance"]
                        if res["profile"]["lifecycle_stage"]:
                            detail["summary"]["mission_stage"] = res["profile"]["lifecycle_stage"]
                    ds["recent_audit_log"] = load_audit_log(limit=40)
                    _rebuild_overview_bytes(ds)
                self._send_json({"ok": True, "result": res, "listing": detail})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/kwlib/discover-competitors":
            try:
                payload = self._read_json_body()
                sh = str(payload.get("shop_label") or "48-US").strip()
                pa = str(payload.get("parent_asin") or "CUSTOM").strip().upper()
                with _LOCK:
                    detail = ((_STATE["dataset"] or {}).get("listings_detail") or {}).get(f"{sh}|{pa}")
                doc = discover_competitors(
                    sh, pa, detail,
                    seed_asins=payload.get("seed_asins") or [],
                    core_keywords=payload.get("core_keywords") or [],
                    bsr_max=int(payload.get("bsr_max") or 100000),
                    include_new_growth=bool(payload.get("include_new_growth", True)),
                    own_title_override=str(payload.get("own_title") or ""),
                )
                self._send_json({"ok": True, "doc": doc})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/kwlib/lookup-asins":
            try:
                payload = self._read_json_body()
                sh = str(payload.get("shop_label") or "48-US").strip()
                pa = str(payload.get("parent_asin") or "CUSTOM").strip().upper()
                with _LOCK:
                    detail = ((_STATE["dataset"] or {}).get("listings_detail") or {}).get(f"{sh}|{pa}")
                doc, added = lookup_manual_asins(sh, pa, detail, payload.get("asins") or [])
                self._send_json({"ok": True, "doc": doc, "added": added})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/kwlib/build":
            try:
                payload = self._read_json_body()
                sh = str(payload.get("shop_label") or "48-US").strip()
                pa = str(payload.get("parent_asin") or "CUSTOM").strip().upper()
                with _LOCK:
                    detail = ((_STATE["dataset"] or {}).get("listings_detail") or {}).get(f"{sh}|{pa}")
                doc = build_keyword_library(
                    sh, pa, detail,
                    confirmed_asins=payload.get("confirmed_asins"),
                    competitor_tiers=payload.get("competitor_tiers"),
                    pages=int(payload.get("pages") or 3),
                )
                self._send_json({"ok": True, "doc": doc})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/kwlib/toggle-root":
            try:
                payload = self._read_json_body()
                sh = str(payload.get("shop_label") or "").strip()
                pa = str(payload.get("parent_asin") or "").strip().upper()
                with _LOCK:
                    detail = ((_STATE["dataset"] or {}).get("listings_detail") or {}).get(f"{sh}|{pa}")
                doc = toggle_root_relevance(sh, pa, detail, payload.get("root"), payload.get("status"))
                self._send_json({"ok": True, "doc": doc})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/kwlib/save-copy":
            try:
                payload = self._read_json_body()
                sh = str(payload.get("shop_label") or "").strip()
                pa = str(payload.get("parent_asin") or "").strip().upper()
                with _LOCK:
                    detail = ((_STATE["dataset"] or {}).get("listings_detail") or {}).get(f"{sh}|{pa}")
                doc = save_copy_draft(
                    sh, pa, detail,
                    payload.get("title", ""), payload.get("bullets", ""),
                    payload.get("description", ""), payload.get("search_terms", ""),
                )
                self._send_json({"ok": True, "doc": doc})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/kwlib/sync-profile-negatives":
            try:
                payload = self._read_json_body()
                sh = str(payload.get("shop_label") or "").strip()
                pa = str(payload.get("parent_asin") or "").strip().upper()
                doc = load_kwlib(sh, pa)
                if not doc:
                    raise ValueError("尚未生成该产品词库")
                with _LOCK:
                    ds = _STATE["dataset"] or {}
                    detail = (ds.get("listings_detail") or {}).get(f"{sh}|{pa}")
                    anchor = (ds.get("meta") or {}).get("anchor_date") or ""
                if not detail:
                    raise ValueError("仅在售纳管单品支持同步到飞书单品档案")
                prof = (detail.get("market") or {}).get("profile") or {}
                neg_roots = [r["root"] for r in (doc.get("roots") or []) if r.get("status") == "irrelevant"]
                merged_excl = list(dict.fromkeys((prof.get("manual_excluded_attrs") or []) + neg_roots))
                s_kws = [k["keyword"] for k in (doc.get("keywords") or []) if k.get("tier") == "S"][:5]
                merged_core = list(dict.fromkeys((prof.get("pinned_core_kws") or []) + (s_kws if not prof.get("pinned_core_kws") else [])))
                pinned_comps = [c["asin"] for c in (doc.get("competitors") or []) if c.get("selected") and c.get("tier") == "强势同款"][:5]
                res = update_product_profile({
                    "shop_label": sh, "parent_asin": pa,
                    "operator": str(payload.get("operator") or detail["summary"].get("owner") or "中台用户"),
                    "confirmed_owner": prof.get("confirmed_owner") or "",
                    "lifecycle_stage": prof.get("lifecycle_stage") or "",
                    "pinned_core_kws": ", ".join(merged_core[:5]),
                    "manual_excluded_attrs": ", ".join(merged_excl),
                    "pinned_comp_asins": ", ".join(list(dict.fromkeys((prof.get("pinned_comp_asins") or []) + pinned_comps))[:6]),
                    "protected_no_neg_kws": ", ".join(prof.get("protected_no_neg_kws") or []),
                }, detail, anchor)
                with _LOCK:
                    detail["market"]["profile"] = res["profile"]
                    ds["recent_audit_log"] = load_audit_log(limit=40)
                    _rebuild_overview_bytes(ds)
                self._send_json({"ok": True, "result": res, "synced_neg_count": len(neg_roots)})
            except ValueError as ve:
                self._send_json({"ok": False, "error": str(ve)}, status=400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        self._send_json({"error": "Not found"}, status=404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0", help="Bind address (0.0.0.0 for LAN access).")
    ap.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765).")
    ap.add_argument("--use-cache", action="store_true", help="Load existing workbench cache instead of rebuilding on startup.")
    args = ap.parse_args()

    meta = _refresh_state(port=args.port, use_cache=args.use_cache)
    lan_ip = _detect_lan_ip()
    httpd = ThreadingHTTPServer((args.host, args.port), WorkbenchHandler)
    print(f"=== LINGXI LISTING 360 WORKBENCH v4.0 RUNNING ===", flush=True)
    print(f"  Local URL : http://127.0.0.1:{args.port}", flush=True)
    print(f"  LAN URL   : http://{lan_ip}:{args.port}", flush=True)
    print(f"  Data Date : {meta['anchor_date']} | Listings={meta['total_listings']} | Build={meta['build_sec']}s", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down workbench server...", flush=True)
        httpd.server_close()


if __name__ == "__main__":
    main()

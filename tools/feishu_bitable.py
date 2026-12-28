# -*- coding: utf-8 -*-
"""
飞书多维表格《灵犀每日行动卡台账》免浏览器只读查询与导出工具。
凭证仅从本机私有配置文件 ~/.gemini/config/feishu_lingxi.json 读取，严禁硬编码密钥。
"""
import argparse
import io
import json
import os
import urllib.request
from collections import Counter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
DEFAULT_EXPORT_PATH = os.path.join(REPO_ROOT, "data", "lingxi_exclusive", "feishu_feedback_latest.json")


def _req(url, method="GET", data=None, token=None):
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode("utf-8") if data is not None else None
    r = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(r, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _field_text(val):
    if val is None:
        return ""
    if isinstance(val, list):
        return " ".join(
            x.get("text", x.get("name", str(x))) if isinstance(x, dict) else str(x)
            for x in val
        ).strip()
    if isinstance(val, dict):
        return str(val.get("text", val.get("name", val))).strip()
    return str(val).strip()


def fetch_all():
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(f"Missing private Feishu config: {CONFIG_PATH}")
    cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
    tok_res = _req(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        method="POST",
        data={"app_id": cfg["app_id"], "app_secret": cfg["app_secret"]},
    )
    if tok_res.get("code") != 0:
        raise RuntimeError(f"Feishu token failed: {tok_res}")
    token = tok_res["tenant_access_token"]
    app_token = cfg["bitable_app_token"]

    tables_res = _req(
        f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables?page_size=50",
        token=token,
    )
    if tables_res.get("code") != 0:
        raise RuntimeError(f"Feishu list tables failed: {tables_res}")

    result = {"app_token": app_token, "tables": {}}
    for t in tables_res["data"]["items"]:
        tid, tname = t["table_id"], t["name"]
        fields_res = _req(
            f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{tid}/fields?page_size=100",
            token=token,
        )
        fnames = [f["field_name"] for f in fields_res["data"]["items"]]

        records = []
        pt = ""
        while True:
            u = (
                f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{tid}/records?page_size=200"
                + (f"&page_token={pt}" if pt else "")
            )
            r_res = _req(u, token=token)
            if r_res.get("code") != 0:
                raise RuntimeError(f"Feishu list records failed on {tname}: {r_res}")
            for item in r_res["data"].get("items") or []:
                raw_fields = item.get("fields", {})
                norm = {k: _field_text(v) for k, v in raw_fields.items()}
                records.append({"record_id": item.get("record_id"), "fields": norm})
            if not r_res["data"].get("has_more"):
                break
            pt = r_res["data"]["page_token"]

        result["tables"][tname] = {
            "table_id": tid,
            "fields": fnames,
            "total": len(records),
            "records": records,
        }
    return result


def print_summary(data):
    reason_rules = [
        ("清库存/停广告", ["清库存", "低价清", "无广告", "未开广告", "清部分库存"]),
        ("本地已发货/断货在途", ["本地已发", "已发快递", "发了一批货", "断货中", "待组装"]),
        ("站外/ROS/SB版位诉求", ["站外", "其余位置", "ROS", "SB", "顶部", "TOS", "bid+"]),
        ("预算花不完/调价控量", ["花不出去", "花不完", "调低", "降低竞价", "小预算"]),
        ("活动/关键词级颗粒度", ["表现不好", "不出单", "客搜词", "否词", "精确", "广泛", "自动"]),
        ("品控/差评/节日性退货", ["评分低", "差评", "漏沙", "品控", "节日性", "退货"]),
    ]

    for tname, tdata in data["tables"].items():
        recs = tdata["records"]
        status_cnt = Counter()
        fb_rows = []
        reason_cnt = Counter()
        for r in recs:
            f = r["fields"]
            st = f.get("处理状态") or "未填"
            status_cnt[st] += 1
            detail = f.get("运营执行明细或驳回理由", "")
            if detail or (st != "待处理" and st != "未填"):
                fb_rows.append(f)
                for label, kws in reason_rules:
                    if any(kw.lower() in detail.lower() for kw in kws):
                        reason_cnt[label] += 1

        print(f"=== {tname} ({tdata['table_id']}) ===")
        print(f"总记录数: {tdata['total']} | 有反馈或非待处理记录数: {len(fb_rows)}")
        print("处理状态分布:", dict(status_cnt))
        print("反馈主题聚类:", dict(reason_cnt))


def main():
    parser = argparse.ArgumentParser(description="Read-only Feishu Bitable exporter for Lingxi.")
    parser.add_argument("--export", nargs="?", const=DEFAULT_EXPORT_PATH, help="Export JSON to path")
    parser.add_argument("--summary", action="store_true", help="Print status & feedback summary")
    args = parser.parse_args()

    data = fetch_all()
    if args.export:
        os.makedirs(os.path.dirname(args.export), exist_ok=True)
        io.open(args.export, "w", encoding="utf-8", newline="\n").write(
            json.dumps(data, ensure_ascii=False, indent=2)
        )
        print(f"Exported to: {args.export}")
    if args.summary or not args.export:
        print_summary(data)


if __name__ == "__main__":
    main()

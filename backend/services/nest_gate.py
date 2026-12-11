# -*- coding: utf-8 -*-
"""联读门闩 · 嵌套容器展开对抗。"""
from __future__ import annotations

from importlib import import_module
from typing import Any

from db import connect

BUNDLE_CALLS = [
    ("pack_service", "pack_bundle"),
    ("outersniff_service", "osnf_bundle"),
    ("nest_expand_service", "nest_bundle"),
    ("depth_gate_service", "dpth_bundle"),
    ("inner_verify_service", "innr_bundle"),
    ("expand_report_service", "rprt_bundle"),
    ("seal_stamp_service", "seal_bundle")
]
BAD_STATUS = ('嗅探失败', '外层未闭', '展开失败', '嵌套过深', '深度未过', '内层伪装', '循环嵌套', '核验未过', '报告未过', '阻塞')
TITLES = {'packs': '包册登记', 'outersniffs': '外层嗅探', 'nestjobs': '嵌套展开', 'depthgates': '深度闸', 'inners': '内层对象核验', 'reports': '展开对抗报告', 'seals': '封存放行'}


def snapshot(ref: str = "") -> dict[str, Any]:
    packs = {}
    with connect() as conn:
        packs["packs"] = conn.execute("SELECT * FROM packs ORDER BY id DESC LIMIT 8").fetchall()
        packs["outersniffs"] = conn.execute("SELECT * FROM outer_sniffs ORDER BY id DESC LIMIT 8").fetchall()
        packs["nestjobs"] = conn.execute("SELECT * FROM nest_jobs ORDER BY id DESC LIMIT 8").fetchall()
        packs["depthgates"] = conn.execute("SELECT * FROM depth_gates ORDER BY id DESC LIMIT 8").fetchall()
        packs["inners"] = conn.execute("SELECT * FROM inner_objects ORDER BY id DESC LIMIT 8").fetchall()
        packs["reports"] = conn.execute("SELECT * FROM expand_reports ORDER BY id DESC LIMIT 8").fetchall()
        packs["seals"] = conn.execute("SELECT * FROM seal_stamps ORDER BY id DESC LIMIT 8").fetchall()
    pages = {key: [dict(row) for row in rows] for key, rows in packs.items()}
    checks = []
    for key, rows in pages.items():
        ok = bool(rows)
        detail = ("已有记录" if ok else "尚无记录")
        if ref:
            detail = detail + " · 引用=" + ref
        checks.append({"title": TITLES[key], "ok": ok, "detail": detail})
    from services.rules import rules_bundle
    return {
        "ref": ref,
        "pages": pages,
        "rules": rules_bundle(),
        "readiness": {"summary_zh": "嵌套展开链齐套概览", "checks": checks},
    }


def triage() -> dict[str, Any]:
    items = []
    snap = snapshot()
    for check in snap["readiness"]["checks"]:
        if not check["ok"]:
            items.append({"kind": "缺册", "ref": check["title"], "text": check["detail"]})
    queries = [
        ("packs", "包册登记"),
        ("outer_sniffs", "外层嗅探"),
        ("nest_jobs", "嵌套展开"),
        ("depth_gates", "深度闸"),
        ("inner_objects", "内层对象核验"),
        ("expand_reports", "展开对抗报告"),
        ("seal_stamps", "封存放行"),
    ]
    holders = ",".join("?" for _ in BAD_STATUS)
    for table, title in queries:
        with connect() as conn:
            bad = conn.execute(
                "SELECT count(*) AS c FROM " + table + " WHERE status IN (" + holders + ")",
                BAD_STATUS,
            ).fetchone()["c"]
        if bad:
            items.append({"kind": "未闭合", "ref": title, "text": "有" + str(bad) + "条失败、过深、伪装或未过"})
    from services.rules import all_rule_entries
    for entry in all_rule_entries():
        items.append({"kind": "规则提示", "ref": entry["slug"], "text": entry["hint"]})
    return {"count": len(items), "items": items}


def collect_bundles() -> list[dict[str, Any]]:
    found = []
    for mod_name, fn_name in BUNDLE_CALLS:
        module = import_module("services." + mod_name)
        lines = getattr(module, fn_name)()
        found.append({"module": mod_name, "lines": lines, "count": len(lines)})
    return found


def board() -> dict[str, Any]:
    bundles = collect_bundles()
    from services.rules import rules_bundle
    return {
        "title": "嵌套展开对抗台",
        "chain": "包册登记 → 外层嗅探 → 嵌套展开 → 深度闸 → 内层对象核验 → 展开对抗报告 → 封存放行",
        "triage": triage(),
        "rules": rules_bundle(),
        "bundles": bundles,
        "bundle_count": len(bundles),
    }


def seal_check(rpt_no: str) -> dict[str, Any]:
    key = (rpt_no or "").strip()
    if not key:
        return {"status": "阻塞", "seal_ok": False, "reason": "要先点名一条展开对抗报告"}
    with connect() as conn:
        row = conn.execute("SELECT * FROM expand_reports WHERE rpt_no=?", (key,)).fetchone()
        deep = conn.execute(
            "SELECT gate_no, measured_depth, max_depth, status FROM depth_gates WHERE status IN ('嵌套过深','深度未过')"
        ).fetchall()
        bad_inner = conn.execute(
            "SELECT object_no, status FROM inner_objects WHERE status IN ('内层伪装','循环嵌套','核验未过')"
        ).fetchall()
        sniff_bad = conn.execute(
            "SELECT sniff_no, status FROM outer_sniffs WHERE status IN ('嗅探失败','外层未闭')"
        ).fetchall()
    if not row:
        return {"status": "阻塞", "seal_ok": False, "reason": "找不到报告号 " + key}
    reasons = []
    if row["status"] != "报告通过":
        reasons.append("报告 " + key + " 当前是" + str(row["status"]) + "，不是报告通过")
    if str(row["verdict"] or "") != "可封存":
        reasons.append("报告结论不是可封存")
    if float(row["score"] or 0) < 80:
        reasons.append("对抗分低于 80")
    if deep:
        reasons.append("仍有 " + str(len(deep)) + " 条深度闸未过或嵌套过深")
    if bad_inner:
        reasons.append("仍有 " + str(len(bad_inner)) + " 条内层伪装、循环或核验未过")
    if sniff_bad:
        reasons.append("仍有 " + str(len(sniff_bad)) + " 条外层嗅探失败或未闭")
    if reasons:
        return {
            "status": "阻塞",
            "seal_ok": False,
            "reason": "；".join(reasons),
            "report": dict(row),
            "open_depth": [dict(item) for item in deep],
            "open_inner": [dict(item) for item in bad_inner],
        }
    return {
        "status": "已封存",
        "seal_ok": True,
        "reason": "报告通过且没有未处理的过深、伪装或未闭外层，可以封存",
        "report": dict(row),
    }

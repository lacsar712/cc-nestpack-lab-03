# -*- coding: utf-8 -*-
"""嵌套展开对抗台 · 外层嗅探。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso
from services.depth_gate_service import LOCK_HINT, gate_map_by_job
from services.policy import validate_status

TABLE = "outer_sniffs"
TITLE = "外层嗅探"
FIELDS = ['sniff_no', 'pack_code', 'outer_type', 'closed_flag']
NUMERIC = []


def _jobs_by_sniff() -> dict[str, dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM nest_jobs ORDER BY id DESC LIMIT 500").fetchall()
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row["sniff_no"] or "")
        if key and key not in out:
            out[key] = dict(row)
    return out


def _with_gate(item: dict[str, Any], jobs: dict[str, dict[str, Any]], gates: dict[str, dict[str, Any]]) -> dict[str, Any]:
    job = jobs.get(str(item.get("sniff_no") or ""))
    gate = gates.get(str(job.get("job_no") or "")) if job else None
    item["job_no"] = str(job.get("job_no") or "") if job else ""
    if gate:
        item["gate_no"] = gate.get("gate_no")
        item["gate_max_depth"] = gate.get("max_depth")
        item["gate_locked"] = bool(gate.get("locked"))
        item["gate_hint"] = gate.get("lock_hint") or ""
    else:
        item["gate_no"] = ""
        item["gate_max_depth"] = ""
        item["gate_locked"] = False
        item["gate_hint"] = ""
    return item


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM " + TABLE + " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    jobs = _jobs_by_sniff()
    gates = gate_map_by_job()
    out = []
    for row in rows:
        item = dict(row)
        _with_gate(item, jobs, gates)
        item["brief"] = brief_line(item)
        out.append(item)
    return out


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM " + TABLE + " WHERE id=?", (item_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    _with_gate(item, _jobs_by_sniff(), gate_map_by_job())
    item["brief"] = brief_line(item)
    return item


def brief_line(row: dict[str, Any]) -> str:
    data = {k: row.get(k, "") for k in ['sniff_no', 'pack_code', 'outer_type', 'closed_flag', 'status']}
    line = "嗅探{sniff_no} 包{pack_code} 类型{outer_type} 闭合{closed_flag} 状态{status}".format(**data)
    if row.get("gate_no"):
        line += " · 作业" + str(row.get("job_no")) + " 闸" + str(row.get("gate_no")) + "允许" + str(row.get("gate_max_depth"))
        if row.get("gate_locked"):
            line += " · " + LOCK_HINT
    return line


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", "草稿")
    data.setdefault("note", "")
    for key in FIELDS:
        if data.get(key) in (None, ""):
            raise ValueError(key + "不能为空")
    for key in NUMERIC:
        try:
            data[key] = float(data[key])
        except (TypeError, ValueError) as exc:
            raise ValueError(key + "必须是数字") from exc
    validate_status(TABLE, str(data.get("status") or ""))
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or "system"
    cols = FIELDS + ["status", "note", "actor", "created_at", "updated_at"]
    values = [data.get(col) for col in cols]
    placeholders = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO " + TABLE + " (" + ", ".join(cols) + ") VALUES (" + placeholders + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit(TABLE, item_id, "create", TITLE + "写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    validate_status(TABLE, status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE " + TABLE + " SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit(TABLE, item_id, "status", str(old.get("status")) + " -> " + status, actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by_status: dict[str, int] = {}
    for row in rows:
        key = str(row.get("status") or "未知")
        by_status[key] = by_status.get(key, 0) + 1
    return {
        "title": TITLE,
        "total": len(rows),
        "by_status": by_status,
        "briefs": [row.get("brief") for row in rows[:5]],
    }


def page_bundle() -> dict[str, Any]:
    return {
        "service": "outersniff_service",
        "title": TITLE,
        "table": TABLE,
        "summary": summarize(),
        "note": TITLE + "写口接在嵌套展开主链上，联读走 nest_gate。",
        "key_field": "sniff_no",
    }

def osnf_check_01() -> str:
    """值班核对 1：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(1 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(1 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对1|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_02() -> str:
    """值班核对 2：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(2 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(2 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对2|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_03() -> str:
    """值班核对 3：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(3 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(3 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对3|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_04() -> str:
    """值班核对 4：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(4 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(4 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对4|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_05() -> str:
    """值班核对 5：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(5 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(5 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对5|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_06() -> str:
    """值班核对 6：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(6 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(6 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对6|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_07() -> str:
    """值班核对 7：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(7 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(7 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对7|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_08() -> str:
    """值班核对 8：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(8 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(8 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对8|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_09() -> str:
    """值班核对 9：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(9 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(9 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对9|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_10() -> str:
    """值班核对 10：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(10 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(10 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对10|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_11() -> str:
    """值班核对 11：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(11 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(11 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对11|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_12() -> str:
    """值班核对 12：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(12 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(12 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对12|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_13() -> str:
    """值班核对 13：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(13 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(13 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对13|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_14() -> str:
    """值班核对 14：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(14 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(14 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对14|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_15() -> str:
    """值班核对 15：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(15 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(15 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对15|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_16() -> str:
    """值班核对 16：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(16 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(16 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对16|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_17() -> str:
    """值班核对 17：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(17 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(17 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对17|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_18() -> str:
    """值班核对 18：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(18 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(18 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对18|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_19() -> str:
    """值班核对 19：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(19 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(19 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对19|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_20() -> str:
    """值班核对 20：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(20 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(20 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对20|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_21() -> str:
    """值班核对 21：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(21 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(21 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对21|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_22() -> str:
    """值班核对 22：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(22 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(22 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对22|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_23() -> str:
    """值班核对 23：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(23 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(23 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对23|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_24() -> str:
    """值班核对 24：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(24 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(24 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对24|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_25() -> str:
    """值班核对 25：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(25 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(25 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对25|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_check_26() -> str:
    """值班核对 26：外层嗅探与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(26 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(26 - 1) % len(briefs)] if briefs else "空册"
    return "外层嗅探|核对26|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def osnf_bundle() -> list[str]:
    return [fn() for fn in [osnf_check_01, osnf_check_02, osnf_check_03, osnf_check_04, osnf_check_05, osnf_check_06, osnf_check_07, osnf_check_08, osnf_check_09, osnf_check_10, osnf_check_11, osnf_check_12, osnf_check_13, osnf_check_14, osnf_check_15, osnf_check_16, osnf_check_17, osnf_check_18, osnf_check_19, osnf_check_20, osnf_check_21, osnf_check_22, osnf_check_23, osnf_check_24, osnf_check_25, osnf_check_26]]


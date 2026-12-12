# -*- coding: utf-8 -*-
"""嵌套展开对抗台 · 深度闸。

运行期闸值锁定：关联拆包作业仍在展开中时，允许深度保持开跑原值，
改参提交一律驳回（展开中禁改）；作业完结后改参才生效。
同一闸号的并发改参走互斥锁串行，主行只有一行，账实一致。
"""
from __future__ import annotations

import threading
from typing import Any

from db import audit, connect, now_iso
from services.policy import validate_status

TABLE = "depth_gates"
TITLE = "深度闸"
FIELDS = ['gate_no', 'job_no', 'max_depth', 'measured_depth']
NUMERIC = ['max_depth', 'measured_depth']

# 作业未跑完的状态：展开中。此时闸值锁定，改参一律驳回。
RUNNING_STATUSES = ("展开中",)
LOCK_HINT = "展开中禁改"

# 按闸号互斥：两路并发改参必须串行，主行不得互相覆盖
_GATE_LOCKS: dict[str, threading.RLock] = {}
_GATE_LOCKS_GUARD = threading.Lock()


class GateLockedError(ValueError):
    """作业展开中改参被驳回。current 携带现行主行，便于三处对账。"""

    def __init__(self, message: str, current: dict[str, Any] | None = None):
        super().__init__(message)
        self.locked = True
        self.current = current or {}


def _lock_for(gate_no: str) -> threading.RLock:
    key = str(gate_no or "").strip() or "__default__"
    with _GATE_LOCKS_GUARD:
        lock = _GATE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _GATE_LOCKS[key] = lock
        return lock


def _fmt_depth(value: Any) -> str:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(num)) if num.is_integer() else str(num)


def _main_row(conn, gate_no: str):
    return conn.execute(
        "SELECT * FROM " + TABLE + " WHERE gate_no=? ORDER BY id DESC LIMIT 1",
        (gate_no,),
    ).fetchone()


def _job_row(conn, job_no: str):
    if not job_no:
        return None
    return conn.execute(
        "SELECT * FROM nest_jobs WHERE job_no=? ORDER BY id DESC LIMIT 1",
        (job_no,),
    ).fetchone()


def _locked_job(job_row) -> bool:
    return bool(job_row) and str(job_row["status"] or "") in RUNNING_STATUSES


def _locked_message(job_no: str, max_depth: Any) -> str:
    return (
        LOCK_HINT + "：作业" + str(job_no) + "仍在展开，允许深度保持开跑原值"
        + _fmt_depth(max_depth) + "，改参驳回"
    )


def _enrich(item: dict[str, Any], job: dict[str, Any] | None) -> dict[str, Any]:
    locked = _locked_job(job)
    item["locked"] = locked
    item["lock_hint"] = LOCK_HINT if locked else ""
    item["job_status"] = str(job.get("status") or "") if job else ""
    # 现行闸值唯一来源就是主行本身，影子深度不得冒充
    item["effective_max_depth"] = item.get("max_depth")
    return item


def _jobs_by_no(conn) -> dict[str, dict[str, Any]]:
    rows = conn.execute("SELECT * FROM nest_jobs ORDER BY id DESC LIMIT 500").fetchall()
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row["job_no"] or "")
        if key and key not in out:
            out[key] = dict(row)
    return out


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM " + TABLE + " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        jobs = _jobs_by_no(conn)
    out = []
    for row in rows:
        item = dict(row)
        _enrich(item, jobs.get(str(item.get("job_no") or "")))
        item["brief"] = brief_line(item)
        out.append(item)
    return out


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM " + TABLE + " WHERE id=?", (item_id,)).fetchone()
        jobs = _jobs_by_no(conn) if row else {}
    if not row:
        return None
    item = dict(row)
    _enrich(item, jobs.get(str(item.get("job_no") or "")))
    item["brief"] = brief_line(item)
    return item


def brief_line(row: dict[str, Any]) -> str:
    data = {k: row.get(k, "") for k in ['gate_no', 'job_no', 'max_depth', 'measured_depth', 'status']}
    line = "闸{gate_no} 作业{job_no} 允许{max_depth} 实测{measured_depth} 状态{status}".format(**data)
    if row.get("locked"):
        line += " · " + LOCK_HINT
    return line


def set_params(gate_no: str, max_depth: Any, actor: str, measured_depth: Any = None) -> dict[str, Any]:
    """改参唯一写口：互斥串行；作业展开中一律驳回，闸值保持开跑原值。"""
    gate_no = str(gate_no or "").strip()
    if not gate_no:
        raise ValueError("gate_no不能为空")
    try:
        depth_val = float(max_depth)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_depth必须是数字") from exc
    meas_val = None
    if measured_depth not in (None, ""):
        try:
            meas_val = float(measured_depth)
        except (TypeError, ValueError) as exc:
            raise ValueError("measured_depth必须是数字") from exc
    with _lock_for(gate_no):
        with connect() as conn:
            row = _main_row(conn, gate_no)
            if not row:
                raise ValueError("深度闸不存在: " + gate_no)
            job = _job_row(conn, str(row["job_no"] or ""))
            if _locked_job(job):
                current = _enrich(dict(row), dict(job) if job else None)
                audit(TABLE, int(row["id"]), "reject", _locked_message(row["job_no"], row["max_depth"]), actor)
                raise GateLockedError(_locked_message(row["job_no"], row["max_depth"]), current=current)
            new_meas = meas_val if meas_val is not None else row["measured_depth"]
            conn.execute(
                "UPDATE " + TABLE + " SET max_depth=?, measured_depth=?, updated_at=? WHERE id=?",
                (depth_val, new_meas, now_iso(), int(row["id"])),
            )
            conn.commit()
            item_id = int(row["id"])
            old_depth = row["max_depth"]
    audit(
        TABLE, item_id, "params",
        "改参 允许" + _fmt_depth(old_depth) + "->" + _fmt_depth(depth_val),
        actor,
    )
    item = get_item(item_id)
    if not item:
        raise ValueError("改参后读取失败")
    return item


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
    gate_no = str(data.get("gate_no") or "").strip()
    with _lock_for(gate_no):
        with connect() as conn:
            row = _main_row(conn, gate_no)
            if row:
                # 已有主行：按改参处理，同一互斥锁、同一把展开中禁改闸门
                job = _job_row(conn, str(row["job_no"] or ""))
                if _locked_job(job):
                    current = _enrich(dict(row), dict(job) if job else None)
                    audit(TABLE, int(row["id"]), "reject", _locked_message(row["job_no"], row["max_depth"]), actor)
                    raise GateLockedError(_locked_message(row["job_no"], row["max_depth"]), current=current)
                note = data.get("note") or row["note"]
                conn.execute(
                    "UPDATE " + TABLE + " SET max_depth=?, measured_depth=?, status=?, note=?, updated_at=? WHERE id=?",
                    (data["max_depth"], data["measured_depth"], data["status"], note, now_iso(), int(row["id"])),
                )
                conn.commit()
                item_id = int(row["id"])
                action = "params"
                detail = "改参 允许" + _fmt_depth(row["max_depth"]) + "->" + _fmt_depth(data["max_depth"])
            else:
                cols = FIELDS + ["status", "note", "actor", "created_at", "updated_at"]
                values = [data.get(col) for col in cols]
                placeholders = ", ".join("?" for _ in cols)
                cur = conn.execute(
                    "INSERT INTO " + TABLE + " (" + ", ".join(cols) + ") VALUES (" + placeholders + ")",
                    values,
                )
                conn.commit()
                item_id = int(cur.lastrowid)
                action = "create"
                detail = TITLE + "写入"
    audit(TABLE, item_id, action, detail, actor)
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


def gate_map_by_job() -> dict[str, dict[str, Any]]:
    """job_no -> 现行闸值视图（主行 + 锁定态）。嵌套展开卡片与外层嗅探详情联读都走这里。"""
    with connect() as conn:
        gates = conn.execute("SELECT * FROM " + TABLE + " ORDER BY id DESC LIMIT 500").fetchall()
        jobs = _jobs_by_no(conn)
    out: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    for row in gates:
        gate_no = str(row["gate_no"] or "")
        if gate_no in seen:
            continue
        seen.add(gate_no)
        item = dict(row)
        job = jobs.get(str(item.get("job_no") or ""))
        _enrich(item, job)
        job_no = str(item.get("job_no") or "")
        if job_no and job_no not in out:
            out[job_no] = item
    return out


def effective_view() -> dict[str, Any]:
    """现行闸值联读：深度闸主行 ← 展开作业 ← 外层嗅探，一处数据源供三页对账。"""
    with connect() as conn:
        gates = conn.execute("SELECT * FROM " + TABLE + " ORDER BY id DESC LIMIT 500").fetchall()
        jobs = _jobs_by_no(conn)
        sniff_rows = conn.execute("SELECT * FROM outer_sniffs ORDER BY id DESC LIMIT 500").fetchall()
    sniffs: dict[str, dict[str, Any]] = {}
    for row in sniff_rows:
        key = str(row["sniff_no"] or "")
        if key and key not in sniffs:
            sniffs[key] = dict(row)
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in gates:
        gate_no = str(row["gate_no"] or "")
        if gate_no in seen:
            continue
        seen.add(gate_no)
        item = dict(row)
        job = jobs.get(str(item.get("job_no") or ""))
        _enrich(item, job)
        sniff = sniffs.get(str(job.get("sniff_no") or "")) if job else None
        items.append({
            "gate_no": item.get("gate_no"),
            "job_no": item.get("job_no"),
            "job_status": item.get("job_status") or "",
            "sniff_no": str(sniff.get("sniff_no") or "") if sniff else "",
            "max_depth": item.get("max_depth"),
            "measured_depth": item.get("measured_depth"),
            "locked": bool(item.get("locked")),
            "hint": item.get("lock_hint") or "可改参",
            "updated_at": item.get("updated_at"),
        })
    locked_count = sum(1 for it in items if it["locked"])
    return {
        "title": "现行闸值",
        "policy": "作业展开中禁改：允许深度保持开跑原值，改参一律驳回；作业完结后改参生效，三处同读一行。",
        "lock_hint": LOCK_HINT,
        "locked_count": locked_count,
        "items": items,
    }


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
        "service": "depth_gate_service",
        "title": TITLE,
        "table": TABLE,
        "summary": summarize(),
        "note": TITLE + "写口接在嵌套展开主链上，联读走 nest_gate。",
        "key_field": "gate_no",
    }

def dpth_check_01() -> str:
    """值班核对 1：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(1 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(1 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对1|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_02() -> str:
    """值班核对 2：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(2 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(2 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对2|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_03() -> str:
    """值班核对 3：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(3 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(3 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对3|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_04() -> str:
    """值班核对 4：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(4 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(4 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对4|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_05() -> str:
    """值班核对 5：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(5 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(5 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对5|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_06() -> str:
    """值班核对 6：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(6 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(6 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对6|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_07() -> str:
    """值班核对 7：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(7 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(7 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对7|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_08() -> str:
    """值班核对 8：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(8 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(8 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对8|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_09() -> str:
    """值班核对 9：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(9 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(9 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对9|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_10() -> str:
    """值班核对 10：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(10 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(10 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对10|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_11() -> str:
    """值班核对 11：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(11 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(11 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对11|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_12() -> str:
    """值班核对 12：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(12 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(12 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对12|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_13() -> str:
    """值班核对 13：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(13 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(13 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对13|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_14() -> str:
    """值班核对 14：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(14 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(14 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对14|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_15() -> str:
    """值班核对 15：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(15 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(15 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对15|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_16() -> str:
    """值班核对 16：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(16 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(16 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对16|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_17() -> str:
    """值班核对 17：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(17 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(17 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对17|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_18() -> str:
    """值班核对 18：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(18 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(18 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对18|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_19() -> str:
    """值班核对 19：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(19 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(19 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对19|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_20() -> str:
    """值班核对 20：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(20 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(20 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对20|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_21() -> str:
    """值班核对 21：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(21 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(21 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对21|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_22() -> str:
    """值班核对 22：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(22 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(22 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对22|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_23() -> str:
    """值班核对 23：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(23 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(23 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对23|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_24() -> str:
    """值班核对 24：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(24 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(24 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对24|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_25() -> str:
    """值班核对 25：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(25 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(25 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对25|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_check_26() -> str:
    """值班核对 26：深度闸与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(26 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(26 - 1) % len(briefs)] if briefs else "空册"
    return "深度闸|核对26|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def dpth_bundle() -> list[str]:
    return [fn() for fn in [dpth_check_01, dpth_check_02, dpth_check_03, dpth_check_04, dpth_check_05, dpth_check_06, dpth_check_07, dpth_check_08, dpth_check_09, dpth_check_10, dpth_check_11, dpth_check_12, dpth_check_13, dpth_check_14, dpth_check_15, dpth_check_16, dpth_check_17, dpth_check_18, dpth_check_19, dpth_check_20, dpth_check_21, dpth_check_22, dpth_check_23, dpth_check_24, dpth_check_25, dpth_check_26]]


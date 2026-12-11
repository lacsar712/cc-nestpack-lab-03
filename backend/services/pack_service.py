# -*- coding: utf-8 -*-
"""嵌套展开对抗台 · 包册登记。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso
from services.policy import validate_status

TABLE = "packs"
TITLE = "包册登记"
FIELDS = ['pack_code', 'source_lane', 'byte_len', 'fixture_tag']
NUMERIC = ['byte_len']


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM " + TABLE + " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["brief"] = brief_line(item)
        out.append(item)
    return out


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM " + TABLE + " WHERE id=?", (item_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["brief"] = brief_line(item)
    return item


def brief_line(row: dict[str, Any]) -> str:
    data = {k: row.get(k, "") for k in ['pack_code', 'source_lane', 'byte_len', 'fixture_tag', 'status']}
    return "包{pack_code} 通道{source_lane} 长度{byte_len} 试档{fixture_tag} 状态{status}".format(**data)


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
        "service": "pack_service",
        "title": TITLE,
        "table": TABLE,
        "summary": summarize(),
        "note": TITLE + "写口接在嵌套展开主链上，联读走 nest_gate。",
        "key_field": "pack_code",
    }

def pack_check_01() -> str:
    """值班核对 1：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(1 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(1 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对1|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_02() -> str:
    """值班核对 2：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(2 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(2 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对2|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_03() -> str:
    """值班核对 3：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(3 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(3 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对3|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_04() -> str:
    """值班核对 4：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(4 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(4 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对4|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_05() -> str:
    """值班核对 5：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(5 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(5 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对5|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_06() -> str:
    """值班核对 6：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(6 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(6 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对6|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_07() -> str:
    """值班核对 7：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(7 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(7 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对7|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_08() -> str:
    """值班核对 8：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(8 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(8 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对8|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_09() -> str:
    """值班核对 9：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(9 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(9 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对9|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_10() -> str:
    """值班核对 10：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(10 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(10 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对10|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_11() -> str:
    """值班核对 11：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(11 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(11 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对11|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_12() -> str:
    """值班核对 12：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(12 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(12 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对12|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_13() -> str:
    """值班核对 13：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(13 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(13 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对13|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_14() -> str:
    """值班核对 14：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(14 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(14 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对14|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_15() -> str:
    """值班核对 15：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(15 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(15 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对15|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_16() -> str:
    """值班核对 16：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(16 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(16 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对16|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_17() -> str:
    """值班核对 17：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(17 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(17 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对17|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_18() -> str:
    """值班核对 18：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(18 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(18 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对18|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_19() -> str:
    """值班核对 19：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(19 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(19 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对19|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_20() -> str:
    """值班核对 20：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(20 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(20 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对20|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_21() -> str:
    """值班核对 21：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(21 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(21 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对21|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_22() -> str:
    """值班核对 22：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(22 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(22 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对22|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_23() -> str:
    """值班核对 23：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(23 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(23 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对23|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_24() -> str:
    """值班核对 24：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(24 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(24 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对24|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_25() -> str:
    """值班核对 25：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(25 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(25 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对25|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_check_26() -> str:
    """值班核对 26：包册登记与嵌套展开链对照。"""
    s = summarize()
    keys = sorted((s.get("by_status") or {}).keys())
    focus = keys[(26 - 1) % len(keys)] if keys else "无"
    briefs = s.get("briefs") or []
    tip = briefs[(26 - 1) % len(briefs)] if briefs else "空册"
    return "包册登记|核对26|total=" + str(s.get("total")) + "|focus=" + str(focus) + "|tip=" + str(tip)

def pack_bundle() -> list[str]:
    return [fn() for fn in [pack_check_01, pack_check_02, pack_check_03, pack_check_04, pack_check_05, pack_check_06, pack_check_07, pack_check_08, pack_check_09, pack_check_10, pack_check_11, pack_check_12, pack_check_13, pack_check_14, pack_check_15, pack_check_16, pack_check_17, pack_check_18, pack_check_19, pack_check_20, pack_check_21, pack_check_22, pack_check_23, pack_check_24, pack_check_25, pack_check_26]]


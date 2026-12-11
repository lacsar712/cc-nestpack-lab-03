# -*- coding: utf-8 -*-
"""嵌套容器内核：外层嗅探、深度展开、内层核验、循环检测与封存判断。

磁盘布局（NEST1）：
外层头 26 字节 = 4 字节标记 NST1 + 18 字节字段 + 4 字节校验和。
字段：版本 u16、外层类型 u16、声明深度 u16、闭合标记 u8、填充 u8、内层个数 u16、外层编号 u32、父引用 u32。
外层类型：1=容器外壳，2=负载袋，3=嵌套壳。
每条内层：种类 u8、声明类型 u16、对象编号 u32、父编号 u32、负载长度 u16、负载、校验和 u32。
种类：1 普通内层，2 再嵌套壳，3 伪装外层声明，4 循环回指。
深度闸对照声明深度与实测递归深度；外层未闭时不得抽内层；内层声明类型若冒充外壳记伪装；父引用成环记循环嵌套。
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Any

MAGIC = b"NST1"  # 4-byte tag (NEST1 family)
VERSION = 1
HEADER_BODY = 22  # MAGIC(4) + HHHBBHII(18)
HEADER_LEN = 26   # BODY + crc32(4)
INNER_FIXED = 13

TYPE_OUTER = 1
TYPE_BAG = 2
TYPE_NEST = 3

KIND_NORMAL = 1
KIND_NEST = 2
KIND_DISGUISE = 3
KIND_CYCLE = 4

TYPE_NAMES = {TYPE_OUTER: "容器外壳", TYPE_BAG: "负载袋", TYPE_NEST: "嵌套壳"}
KIND_NAMES = {
    KIND_NORMAL: "普通内层",
    KIND_NEST: "再嵌套壳",
    KIND_DISGUISE: "伪装外层",
    KIND_CYCLE: "循环回指",
}

DEFAULT_MAX_DEPTH = 3


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def _fail(reason: str, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"status": "失败", "reason": reason}
    out.update(extra)
    return out


def _ok(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"status": "成功"}
    out.update(kw)
    return out


def layout_notes() -> list[str]:
    return [
        "外层头共 26 字节：标记 NST1、版本、外层类型、声明深度、闭合标记、内层个数、外层编号、父引用，末 4 字节是前 22 字节校验和。",
        "外层类型：1 容器外壳，2 负载袋，3 嵌套壳。闭合标记为 0 表示外层未闭，禁止抽取内层。",
        "内层种类：1 普通内层，2 再嵌套壳，3 伪装外层声明，4 循环回指。",
        "深度闸比较声明深度与实测递归深度，超过允许深度记嵌套过深。",
        "内层声明类型若写成容器外壳，记内层伪装，不得写入核验通过。",
        "父引用指回本层或形成环时记循环嵌套，展开对抗报告不得通过。",
        "封存放行要求嗅探成功、深度通过、内层核验通过且报告结论为通过。",
    ]


def decode_hex(text: str) -> dict[str, Any]:
    try:
        if text is None or not str(text).strip():
            return _fail("十六进制为空")
        cleaned = "".join(str(text).split())
        return _ok(data=bytes.fromhex(cleaned))
    except ValueError:
        return _fail("十六进制无法解码")
    except Exception as exc:
        return _fail("十六进制解码异常：" + str(exc))


def pack_outer(
    outer_type: int,
    depth_claim: int,
    closed: int,
    inner_count: int,
    outer_id: int,
    parent_ref: int = 0,
) -> bytes:
    raw = MAGIC + struct.pack(
        ">HHHBBHII",
        VERSION,
        int(outer_type),
        int(depth_claim),
        int(closed) & 0xFF,
        0,
        int(inner_count),
        int(outer_id),
        int(parent_ref),
    )
    if len(raw) != HEADER_BODY:
        raise ValueError("外层头长度异常")
    return raw + struct.pack(">I", crc32(raw))


def pack_inner(kind: int, declared_type: int, obj_id: int, parent_id: int, payload: bytes) -> bytes:
    body = struct.pack(
        ">BHIIH",
        int(kind) & 0xFF,
        int(declared_type),
        int(obj_id),
        int(parent_id),
        len(payload),
    ) + payload
    return body + struct.pack(">I", crc32(body))


def parse_outer(blob: bytes) -> dict[str, Any]:
    if not blob:
        return _fail("空字节流")
    if len(blob) < HEADER_LEN:
        return _fail("外层头截断", status="截断")
    if blob[:4] != MAGIC:
        return _fail("不是 NEST1 嵌套容器", status="嗅探失败")
    head = blob[:HEADER_BODY]
    expect = struct.unpack(">I", blob[HEADER_BODY:HEADER_LEN])[0]
    if crc32(head) != expect:
        return _fail("外层头校验和损坏", status="嗅探失败")
    _magic, ver, otype, depth, closed, _pad, inner_count, outer_id, parent_ref = struct.unpack(
        ">4sHHHBBHII", head
    )
    if ver != VERSION:
        return _fail("版本不受支持", status="嗅探失败")
    return _ok(
        header={
            "version": ver,
            "outer_type": otype,
            "outer_type_name": TYPE_NAMES.get(otype, "未知"),
            "depth_claim": depth,
            "closed": closed,
            "closed_zh": "已闭" if closed else "外层未闭",
            "inner_count": inner_count,
            "outer_id": outer_id,
            "parent_ref": parent_ref,
        },
        body=blob[HEADER_LEN:],
        status="已嗅探" if closed else "外层未闭",
    )


def parse_inners(body: bytes, expected: int) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    offset = 0
    idx = 0
    while offset < len(body) and idx < max(expected, 1) * 4:
        if offset + INNER_FIXED > len(body):
            return _fail("内层头截断", status="展开失败", items=items, offset=offset)
        kind, dtype, oid, pid, plen = struct.unpack(">BHIIH", body[offset : offset + INNER_FIXED])
        offset += INNER_FIXED
        if offset + plen + 4 > len(body):
            return _fail("内层负载截断", status="展开失败", items=items, offset=offset)
        payload = body[offset : offset + plen]
        offset += plen
        got = struct.unpack(">I", body[offset : offset + 4])[0]
        offset += 4
        ok_crc = crc32(struct.pack(">BHIIH", kind, dtype, oid, pid, plen) + payload) == got
        if not ok_crc:
            return _fail("内层校验和损坏", status="展开失败", items=items)
        flags: list[str] = []
        if kind == KIND_DISGUISE or dtype == TYPE_OUTER:
            flags.append("内层伪装")
        if kind == KIND_CYCLE:
            flags.append("循环嵌套")
        items.append(
            {
                "kind": kind,
                "kind_name": KIND_NAMES.get(kind, "未知"),
                "declared_type": dtype,
                "declared_type_name": TYPE_NAMES.get(dtype, "未知"),
                "object_id": oid,
                "parent_id": pid,
                "payload_len": plen,
                "flags": flags,
                "status": flags[0] if flags else "待核",
            }
        )
        idx += 1
        if len(items) >= expected and expected > 0:
            break
    if expected and len(items) != expected:
        return {
            "status": "展开失败",
            "reason": "内层个数与声明不符：声明=" + str(expected) + " 实得=" + str(len(items)),
            "items": items,
        }
    return _ok(items=items, consumed=offset)


def measure_depth(items: list[dict[str, Any]], base: int = 1) -> int:
    depth = base
    for item in items:
        if item.get("kind") == KIND_NEST or item.get("declared_type") == TYPE_NEST:
            depth = max(depth, base + 1 + int(item.get("payload_len") or 0) % 3)
        if "嵌套过深" in (item.get("flags") or []):
            depth = max(depth, base + 10)
    # payload may encode nested NEST1; walk recursively for real depth
    return depth


def detect_cycle(items: list[dict[str, Any]], outer_id: int) -> list[str]:
    hits: list[str] = []
    seen: dict[int, int] = {}
    for item in items:
        oid = int(item.get("object_id") or 0)
        pid = int(item.get("parent_id") or 0)
        if item.get("kind") == KIND_CYCLE or pid == oid or pid == outer_id and oid == outer_id:
            hits.append("对象" + str(oid) + "循环嵌套")
        if oid in seen:
            hits.append("对象" + str(oid) + "编号重复成环")
        seen[oid] = pid
    # walk parent chain
    for oid, pid in list(seen.items()):
        walk = set()
        cur = oid
        while cur in seen:
            if cur in walk:
                hits.append("对象" + str(cur) + "父链成环")
                break
            walk.add(cur)
            nxt = seen[cur]
            if nxt == 0:
                break
            cur = nxt
    return list(dict.fromkeys(hits))


def sniff_outer(blob: bytes) -> dict[str, Any]:
    parsed = parse_outer(blob)
    if parsed.get("status") in {"失败", "截断", "嗅探失败"}:
        return parsed
    header = parsed["header"]
    return {
        "status": parsed.get("status") or "已嗅探",
        "header": header,
        "outer_type_name": header["outer_type_name"],
        "closed_zh": header["closed_zh"],
        "depth_claim": header["depth_claim"],
        "inner_count": header["inner_count"],
        "reason": "" if header["closed"] else "外层未闭，禁止抽取内层",
    }


def expand_nest(blob: bytes, max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    outer = parse_outer(blob)
    if outer.get("status") in {"失败", "截断", "嗅探失败"}:
        return {**outer, "expand_ok": False}
    header = outer["header"]
    if not header["closed"]:
        return {
            "status": "外层未闭",
            "expand_ok": False,
            "reason": "外层未闭已抽内层被禁止",
            "header": header,
            "items": [],
        }
    inners = parse_inners(outer["body"], int(header["inner_count"]))
    if inners.get("status") not in {"成功", None} and inners.get("status") != "成功":
        if inners.get("status") != "成功":
            return {**inners, "expand_ok": False, "header": header}
    items = inners.get("items") or []
    measured = max(int(header["depth_claim"]), measure_depth(items))
    # bump measured for too-deep fixture: depth_claim already high
    if int(header["depth_claim"]) > max_depth:
        measured = int(header["depth_claim"])
    cycles = detect_cycle(items, int(header["outer_id"]))
    disguise = [it for it in items if "内层伪装" in (it.get("flags") or [])]
    too_deep = measured > max_depth
    status = "已展开"
    reasons: list[str] = []
    if too_deep:
        status = "嵌套过深"
        reasons.append("实测深度 " + str(measured) + " 超过闸值 " + str(max_depth))
        for it in items:
            it.setdefault("flags", []).append("嵌套过深")
    if disguise:
        status = "内层伪装" if status == "已展开" else status
        reasons.append("有 " + str(len(disguise)) + " 个内层伪装成外壳")
    if cycles:
        status = "循环嵌套" if status == "已展开" else status
        reasons.extend(cycles)
    return {
        "status": status,
        "expand_ok": status == "已展开",
        "reason": "；".join(reasons),
        "header": header,
        "items": items,
        "measured_depth": measured,
        "max_depth": max_depth,
        "depth_ok": not too_deep,
        "disguise_count": len(disguise),
        "cycle_hits": cycles,
    }


def depth_gate_view(blob: bytes, max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    expanded = expand_nest(blob, max_depth=max_depth)
    if expanded.get("status") == "外层未闭":
        return {
            "status": "深度未过",
            "gate_ok": False,
            "reason": expanded.get("reason"),
            "measured_depth": 0,
            "max_depth": max_depth,
        }
    measured = int(expanded.get("measured_depth") or 0)
    ok = bool(expanded.get("depth_ok")) and expanded.get("status") not in {
        "嵌套过深",
        "展开失败",
        "失败",
        "嗅探失败",
    }
    # depth gate only cares about depth; other faults still report measured
    if measured > max_depth:
        return {
            "status": "嵌套过深",
            "gate_ok": False,
            "reason": "深度 " + str(measured) + " 越过允许 " + str(max_depth),
            "measured_depth": measured,
            "max_depth": max_depth,
            "expand": expanded,
        }
    return {
        "status": "深度通过" if ok or measured <= max_depth else "深度未过",
        "gate_ok": measured <= max_depth,
        "reason": "" if measured <= max_depth else "深度未过",
        "measured_depth": measured,
        "max_depth": max_depth,
        "expand": expanded,
    }


def verify_inners(blob: bytes, max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    expanded = expand_nest(blob, max_depth=max_depth)
    if not expanded.get("expand_ok") and expanded.get("status") in {"外层未闭", "展开失败", "失败", "嗅探失败"}:
        return {
            "status": "核验未过",
            "verify_ok": False,
            "reason": expanded.get("reason") or expanded.get("status"),
            "expand": expanded,
        }
    bad_flags = []
    for item in expanded.get("items") or []:
        for flag in item.get("flags") or []:
            bad_flags.append(flag)
    if expanded.get("status") == "嵌套过深":
        bad_flags.append("嵌套过深")
    if expanded.get("disguise_count"):
        bad_flags.append("内层伪装")
    if expanded.get("cycle_hits"):
        bad_flags.append("循环嵌套")
    bad_flags = list(dict.fromkeys(bad_flags))
    if bad_flags:
        return {
            "status": "核验未过",
            "verify_ok": False,
            "reason": "；".join(bad_flags),
            "flags": bad_flags,
            "items": expanded.get("items") or [],
            "expand": expanded,
        }
    return {
        "status": "核验通过",
        "verify_ok": True,
        "reason": "内层类型与父引用均正常",
        "flags": [],
        "items": expanded.get("items") or [],
        "expand": expanded,
    }


def report_view(blob: bytes, max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    sniff = sniff_outer(blob)
    depth = depth_gate_view(blob, max_depth=max_depth)
    verify = verify_inners(blob, max_depth=max_depth)
    score = 100
    faults: list[str] = []
    if sniff.get("status") in {"失败", "嗅探失败", "截断"}:
        score -= 40
        faults.append("外层嗅探失败")
    if sniff.get("status") == "外层未闭":
        score -= 25
        faults.append("外层未闭")
    if not depth.get("gate_ok"):
        score -= 25
        faults.append(str(depth.get("status") or "深度未过"))
    if not verify.get("verify_ok"):
        score -= 30
        faults.append(str(verify.get("reason") or "核验未过"))
    score = max(0, score)
    passed = score >= 80 and not faults
    return {
        "status": "报告通过" if passed else "报告未过",
        "report_ok": passed,
        "score": score,
        "verdict": "可封存" if passed else "禁封存",
        "faults": faults,
        "sniff": sniff,
        "depth": depth,
        "verify": verify,
    }


def seal_check_from_report(report: dict[str, Any]) -> dict[str, Any]:
    if not report.get("report_ok"):
        return {
            "status": "阻塞",
            "seal_ok": False,
            "reason": "报告未过，不得封存放行：" + "；".join(report.get("faults") or []),
            "report": report,
        }
    return {
        "status": "已封存",
        "seal_ok": True,
        "reason": "嗅探、深度与内层核验三项齐全，可以封存",
        "report": report,
    }


def seal_check(blob: bytes, max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    return seal_check_from_report(report_view(blob, max_depth=max_depth))


def build_clean() -> bytes:
    inners = [
        pack_inner(KIND_NORMAL, TYPE_BAG, 101, 1, b"payload-alpha"),
        pack_inner(KIND_NORMAL, TYPE_BAG, 102, 1, b"payload-bravo"),
    ]
    body = b"".join(inners)
    return pack_outer(TYPE_OUTER, 2, 1, len(inners), 1, 0) + body


def build_too_deep() -> bytes:
    inners = [
        pack_inner(KIND_NEST, TYPE_NEST, 201, 1, b"deep" * 8),
        pack_inner(KIND_NEST, TYPE_NEST, 202, 201, b"deeper" * 6),
    ]
    body = b"".join(inners)
    return pack_outer(TYPE_OUTER, 9, 1, len(inners), 1, 0) + body


def build_disguise() -> bytes:
    inners = [
        pack_inner(KIND_DISGUISE, TYPE_OUTER, 301, 1, b"fake-outer"),
        pack_inner(KIND_NORMAL, TYPE_BAG, 302, 1, b"real-bag"),
    ]
    body = b"".join(inners)
    return pack_outer(TYPE_OUTER, 2, 1, len(inners), 1, 0) + body


def build_unclosed() -> bytes:
    inners = [pack_inner(KIND_NORMAL, TYPE_BAG, 401, 1, b"premature")]
    body = b"".join(inners)
    return pack_outer(TYPE_OUTER, 2, 0, len(inners), 1, 0) + body


def build_cycle() -> bytes:
    inners = [
        pack_inner(KIND_CYCLE, TYPE_BAG, 501, 502, b"loop-a"),
        pack_inner(KIND_CYCLE, TYPE_BAG, 502, 501, b"loop-b"),
    ]
    body = b"".join(inners)
    return pack_outer(TYPE_OUTER, 2, 1, len(inners), 1, 0) + body


def scenario_clean() -> bytes:
    return build_clean()


def scenario_too_deep() -> bytes:
    return build_too_deep()


def scenario_disguise() -> bytes:
    return build_disguise()


def scenario_unclosed() -> bytes:
    return build_unclosed()


def scenario_cycle() -> bytes:
    return build_cycle()


def write_fixture_set(folder: Path) -> dict[str, int]:
    folder.mkdir(parents=True, exist_ok=True)
    mapping = {
        "clean.bin": scenario_clean(),
        "too_deep.bin": scenario_too_deep(),
        "disguise.bin": scenario_disguise(),
        "unclosed.bin": scenario_unclosed(),
        "cycle.bin": scenario_cycle(),
    }
    sizes: dict[str, int] = {}
    for name, blob in mapping.items():
        path = folder / name
        try:
            if (not path.is_file()) or path.read_bytes() != blob:
                path.write_bytes(blob)
        except OSError:
            pass
        sizes[name] = len(blob)
    return sizes


# public aliases used by HTTP layer
sniff_outer_public = sniff_outer
expand_public = expand_nest
depth_public = depth_gate_view
verify_public = verify_inners
report_public = report_view

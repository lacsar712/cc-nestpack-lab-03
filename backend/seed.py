# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path

from auth import ensure_users
from db import connect, ensure_db, now_iso

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def ensure_fixtures() -> dict[str, int]:
    from services.nest_core import write_fixture_set
    return write_fixture_set(FIXTURES)


def seed_data() -> None:
    ensure_users()
    ensure_db()
    sizes = ensure_fixtures()
    with connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM packs").fetchone()["c"]
        if count:
            return
        ts = now_iso()
        conn.execute(
            "INSERT INTO packs(pack_code, source_lane, byte_len, fixture_tag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["NPK-CLEAN", "inbox-a", float(sizes["clean.bin"]), "clean", "在册", "seed-clean", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO packs(pack_code, source_lane, byte_len, fixture_tag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["NPK-DEEP", "inbox-b", float(sizes["too_deep.bin"]), "too_deep", "在册", "seed-too-deep", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO packs(pack_code, source_lane, byte_len, fixture_tag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["NPK-MASK", "inbox-b", float(sizes["disguise.bin"]), "disguise", "草稿", "seed-disguise", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO packs(pack_code, source_lane, byte_len, fixture_tag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["NPK-OPEN", "inbox-c", float(sizes["unclosed.bin"]), "unclosed", "在册", "seed-unclosed", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO packs(pack_code, source_lane, byte_len, fixture_tag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["NPK-LOOP", "inbox-c", float(sizes["cycle.bin"]), "cycle", "在册", "seed-cycle", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO outer_sniffs(sniff_no, pack_code, outer_type, closed_flag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["SNF-01", "NPK-CLEAN", "容器外壳", "已闭", "已嗅探", "seed-ok-sniff", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO outer_sniffs(sniff_no, pack_code, outer_type, closed_flag, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["SNF-OPEN", "NPK-OPEN", "容器外壳", "外层未闭", "外层未闭", "seed-open-outer", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO nest_jobs(job_no, sniff_no, claimed_depth, inner_count, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["JOB-01", "SNF-01", 2.0, 2.0, "已展开", "seed-expand-ok", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO nest_jobs(job_no, sniff_no, claimed_depth, inner_count, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["JOB-DEEP", "SNF-01", 9.0, 2.0, "嵌套过深", "seed-too-deep-job", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO depth_gates(gate_no, job_no, max_depth, measured_depth, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["GAT-01", "JOB-01", 3.0, 2.0, "深度通过", "seed-gate-ok", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO depth_gates(gate_no, job_no, max_depth, measured_depth, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["GAT-DEEP", "JOB-DEEP", 3.0, 9.0, "嵌套过深", "seed-gate-deep", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO inner_objects(object_no, job_no, declared_type, parent_ref, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["OBJ-101", "JOB-01", "负载袋", "1", "核验通过", "seed-inner-ok", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO inner_objects(object_no, job_no, declared_type, parent_ref, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["OBJ-MASK", "JOB-01", "容器外壳", "1", "内层伪装", "seed-disguise-obj", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO inner_objects(object_no, job_no, declared_type, parent_ref, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["OBJ-LOOP", "JOB-01", "负载袋", "502", "循环嵌套", "seed-cycle-obj", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO expand_reports(rpt_no, gate_no, score, verdict, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["RPT-01", "GAT-01", 95.0, "可封存", "报告通过", "seed-report-ok", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO expand_reports(rpt_no, gate_no, score, verdict, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["RPT-BAD", "GAT-DEEP", 20.0, "禁封存", "报告未过", "seed-report-bad", "seeder", ts, ts],
        )
        conn.execute(
            "INSERT INTO seal_stamps(seal_no, rpt_no, signer, stamp, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ["SEL-01", "RPT-01", "值班员", "未盖印", "草稿", "seed-hold-seal", "seeder", ts, ts],
        )
        conn.commit()

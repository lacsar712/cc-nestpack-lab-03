# -*- coding: utf-8 -*-
def test_seed_fills_seven_tables(tmp_path, monkeypatch):
    monkeypatch.setenv("NESTPACK_DATA", str(tmp_path))
    from seed import seed_data
    from db import connect

    seed_data()
    with connect() as conn:
        counts = {
            "packs": conn.execute("SELECT COUNT(*) AS c FROM packs").fetchone()["c"],
            "outer_sniffs": conn.execute("SELECT COUNT(*) AS c FROM outer_sniffs").fetchone()["c"],
            "nest_jobs": conn.execute("SELECT COUNT(*) AS c FROM nest_jobs").fetchone()["c"],
            "depth_gates": conn.execute("SELECT COUNT(*) AS c FROM depth_gates").fetchone()["c"],
            "inner_objects": conn.execute("SELECT COUNT(*) AS c FROM inner_objects").fetchone()["c"],
            "expand_reports": conn.execute("SELECT COUNT(*) AS c FROM expand_reports").fetchone()["c"],
            "seal_stamps": conn.execute("SELECT COUNT(*) AS c FROM seal_stamps").fetchone()["c"],
        }
    assert counts["packs"] >= 4
    assert all(value >= 1 for value in counts.values())
    from services.nest_gate import board, seal_check
    desk = board()
    assert desk["bundle_count"] == 7
    assert all(item["count"] == 26 for item in desk["bundles"])
    blocked = seal_check("RPT-01")
    assert blocked["seal_ok"] is False
    assert "嵌套过深" in blocked["reason"] or "伪装" in blocked["reason"] or "循环" in blocked["reason"]

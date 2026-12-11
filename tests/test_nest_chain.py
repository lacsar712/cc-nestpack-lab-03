# -*- coding: utf-8 -*-
from pathlib import Path

from services.nest_core import (
    depth_gate_view,
    expand_nest,
    report_view,
    scenario_clean,
    scenario_cycle,
    scenario_disguise,
    scenario_too_deep,
    scenario_unclosed,
    sniff_outer,
    verify_inners,
)


def test_clean_pack_can_seal_path():
    blob = scenario_clean()
    sniff = sniff_outer(blob)
    assert sniff["status"] == "已嗅探"
    assert sniff["closed_zh"] == "已闭"
    expanded = expand_nest(blob, max_depth=3)
    assert expanded["expand_ok"] is True
    assert expanded["status"] == "已展开"
    depth = depth_gate_view(blob, max_depth=3)
    assert depth["gate_ok"] is True
    verify = verify_inners(blob, max_depth=3)
    assert verify["verify_ok"] is True
    report = report_view(blob, max_depth=3)
    assert report["report_ok"] is True
    assert report["verdict"] == "可封存"


def test_too_deep_blocks_gate():
    blob = scenario_too_deep()
    depth = depth_gate_view(blob, max_depth=3)
    assert depth["gate_ok"] is False
    assert depth["status"] == "嵌套过深"
    report = report_view(blob, max_depth=3)
    assert report["report_ok"] is False


def test_disguise_and_cycle_fail_verify():
    mask = verify_inners(scenario_disguise())
    assert mask["verify_ok"] is False
    assert "内层伪装" in (mask.get("reason") or "")
    loop = verify_inners(scenario_cycle())
    assert loop["verify_ok"] is False
    assert "循环" in (loop.get("reason") or "")


def test_unclosed_blocks_expand():
    expanded = expand_nest(scenario_unclosed())
    assert expanded["expand_ok"] is False
    assert expanded["status"] == "外层未闭"
    fixture = Path(__file__).resolve().parents[1] / "backend" / "fixtures" / "clean.bin"
    assert fixture.is_file()
    assert fixture.read_bytes() == scenario_clean()

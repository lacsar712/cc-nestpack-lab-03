# -*- coding: utf-8 -*-
"""运行期闸值锁定：展开中禁改、三处账实一致、并发互斥、热修压测零失败。"""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv("NESTPACK_DATA", str(tmp_path))
    from seed import seed_data
    seed_data()
    from services import depth_gate_service as dgs
    from services import nest_expand_service as nes
    from services import outersniff_service as oss
    return dgs, nes, oss


def _job_id(nes, job_no):
    for item in nes.list_items():
        if item["job_no"] == job_no:
            return item["id"]
    raise AssertionError("作业不存在: " + job_no)


def _gate(dgs, gate_no):
    for item in dgs.list_items():
        if item["gate_no"] == gate_no:
            return item
    raise AssertionError("深度闸不存在: " + gate_no)


def _row_count(dgs, gate_no):
    from db import connect
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM depth_gates WHERE gate_no=?", (gate_no,)
        ).fetchone()["c"]


def _http(token, method, path, body=None):
    from http_core import handle
    from session_util import COOKIE
    st, payload, _ct, _sc, _dc, _redir = handle(method, path, body, {COOKIE: token}, {})
    return st, json.loads(payload.decode("utf-8"))


def _admin_token():
    from auth import login
    token = login("admin", "123456")
    assert token
    return token


# 失败测甲：展开卡片仍显展开中，深度闸主行允许层数却被改成十二 —— 必须驳回
def test_running_job_rejects_param_change(desk):
    dgs, nes, _oss = desk
    nes.update_status(_job_id(nes, "JOB-DEEP"), "展开中", "tester")
    with pytest.raises(dgs.GateLockedError) as err:
        dgs.set_params("GAT-DEEP", 12, "tester")
    assert "展开中禁改" in str(err.value)
    gate = _gate(dgs, "GAT-DEEP")
    assert gate["max_depth"] == 3.0
    assert gate["locked"] is True
    # 表单新建同闸号也走同一闸门，不得绕过
    with pytest.raises(dgs.GateLockedError) as err2:
        dgs.create_item(
            {"gate_no": "GAT-DEEP", "job_no": "JOB-DEEP", "max_depth": 12,
             "measured_depth": 9, "status": "嵌套过深"},
            "tester",
        )
    assert "展开中禁改" in str(err2.value)
    assert _gate(dgs, "GAT-DEEP")["max_depth"] == 3.0
    assert _row_count(dgs, "GAT-DEEP") == 1


def test_http_rejects_with_409_while_running(desk):
    dgs, nes, _oss = desk
    token = _admin_token()
    nes.update_status(_job_id(nes, "JOB-DEEP"), "展开中", "tester")
    st, data = _http(token, "POST", "/api/depthgates/set", {"gate_no": "GAT-DEEP", "max_depth": 12})
    assert st == 409
    assert data["locked"] is True
    assert "展开中禁改" in data["error"]
    assert data["item"]["max_depth"] == 3.0
    st, data = _http(
        token, "POST", "/api/depthgates",
        {"gate_no": "GAT-DEEP", "job_no": "JOB-DEEP", "max_depth": 12,
         "measured_depth": 9, "status": "嵌套过深"},
    )
    assert st == 409
    assert "展开中禁改" in data["error"]
    assert _gate(dgs, "GAT-DEEP")["max_depth"] == 3.0


# 失败测乙：外层嗅探详情不得把未获准的新层数认作已经生效，三处只认现行闸值
def test_three_views_stay_on_original_depth(desk):
    dgs, nes, oss = desk
    nes.update_status(_job_id(nes, "JOB-DEEP"), "展开中", "tester")
    with pytest.raises(dgs.GateLockedError):
        dgs.set_params("GAT-DEEP", 12, "tester")
    gate = _gate(dgs, "GAT-DEEP")
    job = [r for r in nes.list_items() if r["job_no"] == "JOB-DEEP"][0]
    sniff = [r for r in oss.list_items() if r["sniff_no"] == "SNF-01"][0]
    view = dgs.effective_view()
    row = [i for i in view["items"] if i["gate_no"] == "GAT-DEEP"][0]
    # 三处层数分毫不差，都守开跑原值 3
    assert gate["max_depth"] == 3.0 and gate["locked"] is True
    assert job["gate_max_depth"] == 3.0 and job["gate_locked"] is True
    assert sniff["gate_max_depth"] == 3.0 and sniff["gate_locked"] is True
    assert row["max_depth"] == 3.0 and row["locked"] is True
    assert row["hint"] == "展开中禁改"
    # 影子深度不得冒充现行闸值：任何视图都不许出现未获准的 12
    assert job["gate_max_depth"] != 12
    assert sniff["gate_max_depth"] != 12
    assert all(i["max_depth"] != 12 for i in view["items"])
    assert "展开中禁改" in gate["brief"] and "展开中禁改" in job["brief"] and "展开中禁改" in sniff["brief"]


# 争用失败测：双端同时抢改 GAT-DEEP 允许深度 —— 互斥串行，主行不互相覆盖
def test_concurrent_param_changes_serialized(desk):
    dgs, _nes, _oss = desk
    values = [4, 5, 6, 7, 8, 9, 10, 12]
    errors = []

    def push(v):
        try:
            dgs.set_params("GAT-DEEP", v, "race")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(push, values * 3))
    assert not errors
    final = _gate(dgs, "GAT-DEEP")["max_depth"]
    assert final in {float(v) for v in values}
    assert _row_count(dgs, "GAT-DEEP") == 1


def test_concurrent_create_and_set_no_duplicate(desk):
    dgs, _nes, _oss = desk
    errors = []

    def push(i):
        try:
            if i % 2:
                dgs.set_params("GAT-DEEP", 4 + (i % 5), "race")
            else:
                dgs.create_item(
                    {"gate_no": "GAT-DEEP", "job_no": "JOB-DEEP", "max_depth": 4 + (i % 5),
                     "measured_depth": 9, "status": "嵌套过深"},
                    "race",
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(push, range(40)))
    assert not errors
    assert _row_count(dgs, "GAT-DEEP") == 1


# 择边定死：作业彻底完结后改参生效，三处同时放开显示新层数
def test_param_change_applies_after_job_finishes(desk):
    dgs, nes, oss = desk
    job_id = _job_id(nes, "JOB-DEEP")
    nes.update_status(job_id, "展开中", "tester")
    with pytest.raises(dgs.GateLockedError):
        dgs.set_params("GAT-DEEP", 12, "tester")
    nes.update_status(job_id, "已展开", "tester")
    item = dgs.set_params("GAT-DEEP", 12, "tester")
    assert item["max_depth"] == 12.0
    assert item["locked"] is False
    job = [r for r in nes.list_items() if r["job_no"] == "JOB-DEEP"][0]
    sniff = [r for r in oss.list_items() if r["sniff_no"] == "SNF-01"][0]
    row = [i for i in dgs.effective_view()["items"] if i["gate_no"] == "GAT-DEEP"][0]
    assert job["gate_max_depth"] == 12.0 and job["gate_locked"] is False
    assert sniff["gate_max_depth"] == 12.0 and sniff["gate_locked"] is False
    assert row["max_depth"] == 12.0 and row["locked"] is False


# 热修压测：运行中混合读写打满，只允许 409 拒改，不许掉单报错
def test_hotfix_stress_zero_failure(desk):
    dgs, nes, _oss = desk
    token = _admin_token()
    job_id = _job_id(nes, "JOB-DEEP")
    nes.update_status(job_id, "展开中", "tester")
    failures = []

    def hammer(i):
        try:
            if i % 3 == 0:
                st, data = _http(token, "POST", "/api/depthgates/set", {"gate_no": "GAT-DEEP", "max_depth": 12})
                if st != 409 or "展开中禁改" not in str(data.get("error")):
                    failures.append(("set", st, data))
            elif i % 3 == 1:
                st, data = _http(token, "GET", "/api/depthgates/effective")
                row = [r for r in data["items"] if r["gate_no"] == "GAT-DEEP"][0]
                if st != 200 or row["max_depth"] != 3.0 or not row["locked"]:
                    failures.append(("effective", st, data))
            else:
                st, data = _http(token, "GET", "/api/depthgates")
                gate = [r for r in data["items"] if r["gate_no"] == "GAT-DEEP"][0]
                if st != 200 or gate["max_depth"] != 3.0:
                    failures.append(("list", st, data))
        except Exception as exc:  # noqa: BLE001
            failures.append(exc)

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(hammer, range(150)))
    assert not failures
    assert _gate(dgs, "GAT-DEEP")["max_depth"] == 3.0

    # 热修后作业完结：改参洪峰全部生效且零失败，最终只剩一种现行结局
    nes.update_status(job_id, "已展开", "tester")

    def hammer2(i):
        try:
            st, data = _http(token, "POST", "/api/depthgates/set", {"gate_no": "GAT-DEEP", "max_depth": 4 + (i % 6)})
            if st != 200:
                failures.append(("set2", st, data))
        except Exception as exc:  # noqa: BLE001
            failures.append(exc)

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(hammer2, range(90)))
    assert not failures
    final = _gate(dgs, "GAT-DEEP")["max_depth"]
    assert final in {float(4 + (i % 6)) for i in range(90)}
    assert _row_count(dgs, "GAT-DEEP") == 1

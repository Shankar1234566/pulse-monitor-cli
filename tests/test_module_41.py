from src.modules.module_41 import monitorProcessor41, run_monitor_rule_41


def test_module_41_accepts_valid_payload():
    proc = monitorProcessor41()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_41_rejects_negative_value():
    proc = monitorProcessor41()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_41_batch_summary():
    out = run_monitor_rule_41([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
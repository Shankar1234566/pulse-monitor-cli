from src.modules.module_21 import monitorProcessor21, run_monitor_rule_21


def test_module_21_accepts_valid_payload():
    proc = monitorProcessor21()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_21_rejects_negative_value():
    proc = monitorProcessor21()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_21_batch_summary():
    out = run_monitor_rule_21([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
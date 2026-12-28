from src.modules.module_18 import monitorProcessor18, run_monitor_rule_18


def test_module_18_accepts_valid_payload():
    proc = monitorProcessor18()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_18_rejects_negative_value():
    proc = monitorProcessor18()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_18_batch_summary():
    out = run_monitor_rule_18([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
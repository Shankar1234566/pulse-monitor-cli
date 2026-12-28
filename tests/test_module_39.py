from src.modules.module_39 import monitorProcessor39, run_monitor_rule_39


def test_module_39_accepts_valid_payload():
    proc = monitorProcessor39()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_39_rejects_negative_value():
    proc = monitorProcessor39()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_39_batch_summary():
    out = run_monitor_rule_39([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
from src.modules.module_75 import monitorProcessor75, run_monitor_rule_75


def test_module_75_accepts_valid_payload():
    proc = monitorProcessor75()
    res = proc.evaluate({"value": 10})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_75_rejects_negative_value():
    proc = monitorProcessor75()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_75_batch_summary():
    out = run_monitor_rule_75([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
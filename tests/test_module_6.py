from src.modules.module_6 import monitorProcessor6, run_monitor_rule_6


def test_module_6_accepts_valid_payload():
    proc = monitorProcessor6()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_6_rejects_negative_value():
    proc = monitorProcessor6()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_6_batch_summary():
    out = run_monitor_rule_6([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
from src.modules.module_14 import monitorProcessor14, run_monitor_rule_14


def test_module_14_accepts_valid_payload():
    proc = monitorProcessor14()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_14_rejects_negative_value():
    proc = monitorProcessor14()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_14_batch_summary():
    out = run_monitor_rule_14([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
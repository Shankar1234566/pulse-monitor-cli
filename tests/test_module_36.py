from src.modules.module_36 import monitorProcessor36, run_monitor_rule_36


def test_module_36_accepts_valid_payload():
    proc = monitorProcessor36()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_36_rejects_negative_value():
    proc = monitorProcessor36()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_36_batch_summary():
    out = run_monitor_rule_36([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
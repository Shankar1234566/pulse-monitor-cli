from src.modules.module_31 import monitorProcessor31, run_monitor_rule_31


def test_module_31_accepts_valid_payload():
    proc = monitorProcessor31()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_31_rejects_negative_value():
    proc = monitorProcessor31()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_31_batch_summary():
    out = run_monitor_rule_31([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
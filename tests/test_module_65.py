from src.modules.module_65 import monitorProcessor65, run_monitor_rule_65


def test_module_65_accepts_valid_payload():
    proc = monitorProcessor65()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_65_rejects_negative_value():
    proc = monitorProcessor65()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_65_batch_summary():
    out = run_monitor_rule_65([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
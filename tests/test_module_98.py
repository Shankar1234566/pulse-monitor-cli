from src.modules.module_98 import monitorProcessor98, run_monitor_rule_98


def test_module_98_accepts_valid_payload():
    proc = monitorProcessor98()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_98_rejects_negative_value():
    proc = monitorProcessor98()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_98_batch_summary():
    out = run_monitor_rule_98([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
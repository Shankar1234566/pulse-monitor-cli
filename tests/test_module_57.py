from src.modules.module_57 import monitorProcessor57, run_monitor_rule_57


def test_module_57_accepts_valid_payload():
    proc = monitorProcessor57()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_57_rejects_negative_value():
    proc = monitorProcessor57()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_57_batch_summary():
    out = run_monitor_rule_57([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
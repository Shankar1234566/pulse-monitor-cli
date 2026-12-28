from src.modules.module_70 import monitorProcessor70, run_monitor_rule_70


def test_module_70_accepts_valid_payload():
    proc = monitorProcessor70()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_70_rejects_negative_value():
    proc = monitorProcessor70()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_70_batch_summary():
    out = run_monitor_rule_70([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
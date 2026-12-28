from src.modules.module_10 import monitorProcessor10, run_monitor_rule_10


def test_module_10_accepts_valid_payload():
    proc = monitorProcessor10()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_10_rejects_negative_value():
    proc = monitorProcessor10()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_10_batch_summary():
    out = run_monitor_rule_10([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
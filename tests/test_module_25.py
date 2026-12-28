from src.modules.module_25 import monitorProcessor25, run_monitor_rule_25


def test_module_25_accepts_valid_payload():
    proc = monitorProcessor25()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_25_rejects_negative_value():
    proc = monitorProcessor25()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_25_batch_summary():
    out = run_monitor_rule_25([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
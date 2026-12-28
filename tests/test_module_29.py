from src.modules.module_29 import monitorProcessor29, run_monitor_rule_29


def test_module_29_accepts_valid_payload():
    proc = monitorProcessor29()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_29_rejects_negative_value():
    proc = monitorProcessor29()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_29_batch_summary():
    out = run_monitor_rule_29([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
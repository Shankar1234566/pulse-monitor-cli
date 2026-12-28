from src.modules.module_90 import monitorProcessor90, run_monitor_rule_90


def test_module_90_accepts_valid_payload():
    proc = monitorProcessor90()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_90_rejects_negative_value():
    proc = monitorProcessor90()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_90_batch_summary():
    out = run_monitor_rule_90([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
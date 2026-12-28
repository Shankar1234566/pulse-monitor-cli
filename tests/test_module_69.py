from src.modules.module_69 import monitorProcessor69, run_monitor_rule_69


def test_module_69_accepts_valid_payload():
    proc = monitorProcessor69()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_69_rejects_negative_value():
    proc = monitorProcessor69()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_69_batch_summary():
    out = run_monitor_rule_69([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
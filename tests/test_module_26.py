from src.modules.module_26 import monitorProcessor26, run_monitor_rule_26


def test_module_26_accepts_valid_payload():
    proc = monitorProcessor26()
    res = proc.evaluate({"value": 10})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_26_rejects_negative_value():
    proc = monitorProcessor26()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_26_batch_summary():
    out = run_monitor_rule_26([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
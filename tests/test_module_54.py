from src.modules.module_54 import monitorProcessor54, run_monitor_rule_54


def test_module_54_accepts_valid_payload():
    proc = monitorProcessor54()
    res = proc.evaluate({"value": 10})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_54_rejects_negative_value():
    proc = monitorProcessor54()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_54_batch_summary():
    out = run_monitor_rule_54([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
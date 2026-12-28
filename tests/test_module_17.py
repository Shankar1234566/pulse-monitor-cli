from src.modules.module_17 import monitorProcessor17, run_monitor_rule_17


def test_module_17_accepts_valid_payload():
    proc = monitorProcessor17()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_17_rejects_negative_value():
    proc = monitorProcessor17()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_17_batch_summary():
    out = run_monitor_rule_17([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
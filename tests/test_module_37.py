from src.modules.module_37 import monitorProcessor37, run_monitor_rule_37


def test_module_37_accepts_valid_payload():
    proc = monitorProcessor37()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_37_rejects_negative_value():
    proc = monitorProcessor37()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_37_batch_summary():
    out = run_monitor_rule_37([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
from src.modules.module_58 import monitorProcessor58, run_monitor_rule_58


def test_module_58_accepts_valid_payload():
    proc = monitorProcessor58()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_58_rejects_negative_value():
    proc = monitorProcessor58()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_58_batch_summary():
    out = run_monitor_rule_58([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
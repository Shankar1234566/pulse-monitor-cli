from src.modules.module_80 import monitorProcessor80, run_monitor_rule_80


def test_module_80_accepts_valid_payload():
    proc = monitorProcessor80()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_80_rejects_negative_value():
    proc = monitorProcessor80()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_80_batch_summary():
    out = run_monitor_rule_80([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
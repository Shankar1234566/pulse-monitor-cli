from src.modules.module_46 import monitorProcessor46, run_monitor_rule_46


def test_module_46_accepts_valid_payload():
    proc = monitorProcessor46()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_46_rejects_negative_value():
    proc = monitorProcessor46()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_46_batch_summary():
    out = run_monitor_rule_46([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
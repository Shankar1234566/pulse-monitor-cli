from src.modules.module_81 import monitorProcessor81, run_monitor_rule_81


def test_module_81_accepts_valid_payload():
    proc = monitorProcessor81()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_81_rejects_negative_value():
    proc = monitorProcessor81()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_81_batch_summary():
    out = run_monitor_rule_81([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
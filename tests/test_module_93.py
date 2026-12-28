from src.modules.module_93 import monitorProcessor93, run_monitor_rule_93


def test_module_93_accepts_valid_payload():
    proc = monitorProcessor93()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_93_rejects_negative_value():
    proc = monitorProcessor93()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_93_batch_summary():
    out = run_monitor_rule_93([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
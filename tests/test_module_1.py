from src.modules.module_1 import monitorProcessor1, run_monitor_rule_1


def test_module_1_accepts_valid_payload():
    proc = monitorProcessor1()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_1_rejects_negative_value():
    proc = monitorProcessor1()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_1_batch_summary():
    out = run_monitor_rule_1([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
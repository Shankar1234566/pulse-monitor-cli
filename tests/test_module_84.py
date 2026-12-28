from src.modules.module_84 import monitorProcessor84, run_monitor_rule_84


def test_module_84_accepts_valid_payload():
    proc = monitorProcessor84()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_84_rejects_negative_value():
    proc = monitorProcessor84()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_84_batch_summary():
    out = run_monitor_rule_84([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
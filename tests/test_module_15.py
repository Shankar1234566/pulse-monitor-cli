from src.modules.module_15 import monitorProcessor15, run_monitor_rule_15


def test_module_15_accepts_valid_payload():
    proc = monitorProcessor15()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_15_rejects_negative_value():
    proc = monitorProcessor15()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_15_batch_summary():
    out = run_monitor_rule_15([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
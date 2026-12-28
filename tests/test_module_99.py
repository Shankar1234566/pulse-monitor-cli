from src.modules.module_99 import monitorProcessor99, run_monitor_rule_99


def test_module_99_accepts_valid_payload():
    proc = monitorProcessor99()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_99_rejects_negative_value():
    proc = monitorProcessor99()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_99_batch_summary():
    out = run_monitor_rule_99([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
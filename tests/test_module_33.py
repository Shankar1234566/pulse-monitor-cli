from src.modules.module_33 import monitorProcessor33, run_monitor_rule_33


def test_module_33_accepts_valid_payload():
    proc = monitorProcessor33()
    res = proc.evaluate({"value": 10})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_33_rejects_negative_value():
    proc = monitorProcessor33()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_33_batch_summary():
    out = run_monitor_rule_33([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
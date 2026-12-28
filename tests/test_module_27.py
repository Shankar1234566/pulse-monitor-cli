from src.modules.module_27 import monitorProcessor27, run_monitor_rule_27


def test_module_27_accepts_valid_payload():
    proc = monitorProcessor27()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_27_rejects_negative_value():
    proc = monitorProcessor27()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_27_batch_summary():
    out = run_monitor_rule_27([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
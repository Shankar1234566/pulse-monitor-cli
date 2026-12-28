from src.modules.module_11 import monitorProcessor11, run_monitor_rule_11


def test_module_11_accepts_valid_payload():
    proc = monitorProcessor11()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_11_rejects_negative_value():
    proc = monitorProcessor11()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_11_batch_summary():
    out = run_monitor_rule_11([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
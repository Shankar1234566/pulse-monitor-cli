from src.modules.module_79 import monitorProcessor79, run_monitor_rule_79


def test_module_79_accepts_valid_payload():
    proc = monitorProcessor79()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_79_rejects_negative_value():
    proc = monitorProcessor79()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_79_batch_summary():
    out = run_monitor_rule_79([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
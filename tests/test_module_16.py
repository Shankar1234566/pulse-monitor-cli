from src.modules.module_16 import monitorProcessor16, run_monitor_rule_16


def test_module_16_accepts_valid_payload():
    proc = monitorProcessor16()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_16_rejects_negative_value():
    proc = monitorProcessor16()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_16_batch_summary():
    out = run_monitor_rule_16([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
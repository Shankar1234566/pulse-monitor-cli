from src.modules.module_22 import monitorProcessor22, run_monitor_rule_22


def test_module_22_accepts_valid_payload():
    proc = monitorProcessor22()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_22_rejects_negative_value():
    proc = monitorProcessor22()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_22_batch_summary():
    out = run_monitor_rule_22([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
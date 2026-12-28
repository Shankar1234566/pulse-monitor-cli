from src.modules.module_94 import monitorProcessor94, run_monitor_rule_94


def test_module_94_accepts_valid_payload():
    proc = monitorProcessor94()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_94_rejects_negative_value():
    proc = monitorProcessor94()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_94_batch_summary():
    out = run_monitor_rule_94([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
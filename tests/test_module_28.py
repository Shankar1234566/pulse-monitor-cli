from src.modules.module_28 import monitorProcessor28, run_monitor_rule_28


def test_module_28_accepts_valid_payload():
    proc = monitorProcessor28()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_28_rejects_negative_value():
    proc = monitorProcessor28()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_28_batch_summary():
    out = run_monitor_rule_28([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
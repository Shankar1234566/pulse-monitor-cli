from src.modules.module_67 import monitorProcessor67, run_monitor_rule_67


def test_module_67_accepts_valid_payload():
    proc = monitorProcessor67()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_67_rejects_negative_value():
    proc = monitorProcessor67()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_67_batch_summary():
    out = run_monitor_rule_67([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
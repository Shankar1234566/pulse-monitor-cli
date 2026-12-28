from src.modules.module_87 import monitorProcessor87, run_monitor_rule_87


def test_module_87_accepts_valid_payload():
    proc = monitorProcessor87()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_87_rejects_negative_value():
    proc = monitorProcessor87()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_87_batch_summary():
    out = run_monitor_rule_87([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
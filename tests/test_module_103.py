from src.modules.module_103 import monitorProcessor103, run_monitor_rule_103


def test_module_103_accepts_valid_payload():
    proc = monitorProcessor103()
    res = proc.evaluate({"value": 10})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_103_rejects_negative_value():
    proc = monitorProcessor103()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_103_batch_summary():
    out = run_monitor_rule_103([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
from src.modules.module_102 import monitorProcessor102, run_monitor_rule_102


def test_module_102_accepts_valid_payload():
    proc = monitorProcessor102()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_102_rejects_negative_value():
    proc = monitorProcessor102()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_102_batch_summary():
    out = run_monitor_rule_102([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
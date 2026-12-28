from src.modules.module_49 import monitorProcessor49, run_monitor_rule_49


def test_module_49_accepts_valid_payload():
    proc = monitorProcessor49()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_49_rejects_negative_value():
    proc = monitorProcessor49()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_49_batch_summary():
    out = run_monitor_rule_49([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
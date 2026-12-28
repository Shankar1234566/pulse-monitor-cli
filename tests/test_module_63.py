from src.modules.module_63 import monitorProcessor63, run_monitor_rule_63


def test_module_63_accepts_valid_payload():
    proc = monitorProcessor63()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_63_rejects_negative_value():
    proc = monitorProcessor63()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_63_batch_summary():
    out = run_monitor_rule_63([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
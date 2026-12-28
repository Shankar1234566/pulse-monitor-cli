from src.modules.module_38 import monitorProcessor38, run_monitor_rule_38


def test_module_38_accepts_valid_payload():
    proc = monitorProcessor38()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_38_rejects_negative_value():
    proc = monitorProcessor38()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_38_batch_summary():
    out = run_monitor_rule_38([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
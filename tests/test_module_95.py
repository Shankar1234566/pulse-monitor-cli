from src.modules.module_95 import monitorProcessor95, run_monitor_rule_95


def test_module_95_accepts_valid_payload():
    proc = monitorProcessor95()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_95_rejects_negative_value():
    proc = monitorProcessor95()
    res = proc.evaluate({"value": -4})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_95_batch_summary():
    out = run_monitor_rule_95([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
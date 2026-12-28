from src.modules.module_34 import monitorProcessor34, run_monitor_rule_34


def test_module_34_accepts_valid_payload():
    proc = monitorProcessor34()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_34_rejects_negative_value():
    proc = monitorProcessor34()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_34_batch_summary():
    out = run_monitor_rule_34([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
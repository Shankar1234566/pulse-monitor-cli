from src.modules.module_92 import monitorProcessor92, run_monitor_rule_92


def test_module_92_accepts_valid_payload():
    proc = monitorProcessor92()
    res = proc.evaluate({"value": 6})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_92_rejects_negative_value():
    proc = monitorProcessor92()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_92_batch_summary():
    out = run_monitor_rule_92([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
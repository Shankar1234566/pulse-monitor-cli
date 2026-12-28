from src.modules.module_24 import monitorProcessor24, run_monitor_rule_24


def test_module_24_accepts_valid_payload():
    proc = monitorProcessor24()
    res = proc.evaluate({"value": 8})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_24_rejects_negative_value():
    proc = monitorProcessor24()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_24_batch_summary():
    out = run_monitor_rule_24([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
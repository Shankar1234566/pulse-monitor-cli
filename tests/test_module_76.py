from src.modules.module_76 import monitorProcessor76, run_monitor_rule_76


def test_module_76_accepts_valid_payload():
    proc = monitorProcessor76()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_76_rejects_negative_value():
    proc = monitorProcessor76()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_76_batch_summary():
    out = run_monitor_rule_76([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
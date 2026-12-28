from src.modules.module_104 import monitorProcessor104, run_monitor_rule_104


def test_module_104_accepts_valid_payload():
    proc = monitorProcessor104()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_104_rejects_negative_value():
    proc = monitorProcessor104()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_104_batch_summary():
    out = run_monitor_rule_104([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
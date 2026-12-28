from src.modules.module_74 import monitorProcessor74, run_monitor_rule_74


def test_module_74_accepts_valid_payload():
    proc = monitorProcessor74()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_74_rejects_negative_value():
    proc = monitorProcessor74()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_74_batch_summary():
    out = run_monitor_rule_74([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
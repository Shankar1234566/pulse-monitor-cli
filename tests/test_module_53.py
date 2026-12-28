from src.modules.module_53 import monitorProcessor53, run_monitor_rule_53


def test_module_53_accepts_valid_payload():
    proc = monitorProcessor53()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_53_rejects_negative_value():
    proc = monitorProcessor53()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_53_batch_summary():
    out = run_monitor_rule_53([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
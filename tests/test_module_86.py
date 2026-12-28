from src.modules.module_86 import monitorProcessor86, run_monitor_rule_86


def test_module_86_accepts_valid_payload():
    proc = monitorProcessor86()
    res = proc.evaluate({"value": 7})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_86_rejects_negative_value():
    proc = monitorProcessor86()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_86_batch_summary():
    out = run_monitor_rule_86([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
from src.modules.module_60 import monitorProcessor60, run_monitor_rule_60


def test_module_60_accepts_valid_payload():
    proc = monitorProcessor60()
    res = proc.evaluate({"value": 9})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_60_rejects_negative_value():
    proc = monitorProcessor60()
    res = proc.evaluate({"value": -1})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_60_batch_summary():
    out = run_monitor_rule_60([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
from src.modules.module_62 import monitorProcessor62, run_monitor_rule_62


def test_module_62_accepts_valid_payload():
    proc = monitorProcessor62()
    res = proc.evaluate({"value": 11})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_62_rejects_negative_value():
    proc = monitorProcessor62()
    res = proc.evaluate({"value": -3})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_62_batch_summary():
    out = run_monitor_rule_62([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
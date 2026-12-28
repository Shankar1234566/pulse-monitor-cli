from src.modules.module_77 import monitorProcessor77, run_monitor_rule_77


def test_module_77_accepts_valid_payload():
    proc = monitorProcessor77()
    res = proc.evaluate({"value": 5})
    assert res["valid"] is True
    assert res["status"] == "accepted"


def test_module_77_rejects_negative_value():
    proc = monitorProcessor77()
    res = proc.evaluate({"value": -2})
    assert res["valid"] is False
    assert res["status"] == "rejected"


def test_module_77_batch_summary():
    out = run_monitor_rule_77([{"value": 10}, {"value": -5}, {"value": 20}])
    assert out["summary"]["total"] == 3
    assert out["summary"]["accepted"] == 2
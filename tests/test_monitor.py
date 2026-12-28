from src.aggregator import RollingWindow
from src.alerts import AlertRule, evaluate_rules

def test_rolling_window():
    w = RollingWindow(size=3)
    for v in [10, 20, 30, 40]: w.push(v)
    assert w.average() == 30.0
    assert w.peak() == 40.0

def test_alerts():
    rules = [AlertRule('cpu', 80.0, 'gt'), AlertRule('disk', 10.0, 'lt')]
    fired = evaluate_rules(rules, {'cpu': 92.5, 'disk': 25.0})
    assert len(fired) == 1

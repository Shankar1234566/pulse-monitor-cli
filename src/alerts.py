from dataclasses import dataclass
from typing import List

@dataclass
class AlertRule:
    metric: str
    threshold: float
    operator: str = 'gt'
    def triggered(self, value: float) -> bool:
        if self.operator == 'gt': return value > self.threshold
        if self.operator == 'lt': return value < self.threshold
        return value == self.threshold

def evaluate_rules(rules: List[AlertRule], metrics: dict) -> List[str]:
    return [f'{r.metric} breached {r.operator} {r.threshold}' for r in rules if r.metric in metrics and r.triggered(metrics[r.metric])]

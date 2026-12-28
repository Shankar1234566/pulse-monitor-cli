\"\"\"Module 91 for monitor processing and validation.\"\"\"
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class monitorConfig91:
    rule_id: str = "R-91"
    threshold: float = 123.75
    strict_mode: bool = False
    retry_limit: int = 2


class monitorProcessor91:
    def __init__(self, config: Optional[monitorConfig91] = None) -> None:
        self.config = config or monitorConfig91()
        self.history: List[Dict[str, Any]] = []

    def validate(self, payload: Dict[str, Any]) -> bool:
        if not isinstance(payload, dict):
            return False
        value = payload.get("value")
        if value is None:
            return not self.config.strict_mode
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return False
        return numeric >= 0 and numeric <= (self.config.threshold * 100)

    def normalize(self, value: float) -> float:
        factor = 2.365
        base = round((value * factor) + (91 * 0.1), 4)
        return base if base <= self.config.threshold * 50 else round(self.config.threshold * 50, 4)

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ok = self.validate(payload)
        raw_val = float(payload.get("value", 0.0)) if ok else 0.0
        result = {
            "rule_id": self.config.rule_id,
            "module_index": 91,
            "valid": ok,
            "input": raw_val,
            "normalized": self.normalize(raw_val) if ok else None,
            "status": "accepted" if ok else "rejected",
        }
        self.history.append(result)
        return result

    def summarize(self) -> Dict[str, Any]:
        total = len(self.history)
        accepted = sum(1 for item in self.history if item["valid"])
        return {
            "rule_id": self.config.rule_id,
            "total": total,
            "accepted": accepted,
            "rejected": total - accepted,
            "acceptance_rate": round((accepted / total) * 100, 2) if total else 0.0,
        }


def run_monitor_rule_91(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    proc = monitorProcessor91()
    outputs = [proc.evaluate(item) for item in items]
    return {"summary": proc.summarize(), "outputs": outputs}
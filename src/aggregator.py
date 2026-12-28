from collections import deque
from typing import Deque

class RollingWindow:
    def __init__(self, size: int = 10) -> None:
        if size <= 0:
            raise ValueError('Window size must be positive')
        self.values: Deque[float] = deque(maxlen=size)
    def push(self, value: float) -> None:
        self.values.append(float(value))
    def average(self) -> float:
        return sum(self.values) / len(self.values) if self.values else 0.0
    def peak(self) -> float:
        return max(self.values) if self.values else 0.0

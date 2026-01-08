"""Reliability metrics (durations, timeouts, error rates).

Tracks execution reliability and failure modes.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator


@dataclass
class ExecutionTimer:
    """Timer for tracking execution duration."""

    start_time: float = field(default_factory=time.time)
    end_time: float | None = None
    timeout_seconds: float | None = None
    timed_out: bool = False

    def stop(self) -> float:
        """Stop the timer and return duration."""
        self.end_time = time.time()
        return self.duration

    @property
    def duration(self) -> float:
        """Get duration in seconds."""
        end = self.end_time if self.end_time else time.time()
        return end - self.start_time

    def check_timeout(self) -> bool:
        """Check if timeout has been exceeded."""
        if self.timeout_seconds is None:
            return False
        if self.duration > self.timeout_seconds:
            self.timed_out = True
            return True
        return False


@contextmanager
def timed_execution(timeout_seconds: float | None = None) -> Iterator[ExecutionTimer]:
    """Context manager for timing execution.

    Args:
        timeout_seconds: Optional timeout threshold

    Yields:
        ExecutionTimer for tracking

    Example:
        with timed_execution(timeout_seconds=30) as timer:
            # do work
            if timer.check_timeout():
                break
        print(f"Duration: {timer.duration}")
    """
    timer = ExecutionTimer(timeout_seconds=timeout_seconds)
    try:
        yield timer
    finally:
        timer.stop()


@dataclass
class ReliabilityTracker:
    """Tracks reliability metrics across multiple runs."""

    total_runs: int = 0
    successful_runs: int = 0
    failed_runs: int = 0
    timeout_count: int = 0
    error_count: int = 0
    total_duration: float = 0.0

    def record_success(self, duration: float) -> None:
        """Record a successful run."""
        self.total_runs += 1
        self.successful_runs += 1
        self.total_duration += duration

    def record_failure(self, duration: float, is_timeout: bool = False) -> None:
        """Record a failed run."""
        self.total_runs += 1
        self.failed_runs += 1
        self.total_duration += duration
        if is_timeout:
            self.timeout_count += 1
        else:
            self.error_count += 1

    @property
    def success_rate(self) -> float:
        """Get success rate as a fraction."""
        if self.total_runs == 0:
            return 1.0
        return self.successful_runs / self.total_runs

    @property
    def average_duration(self) -> float:
        """Get average run duration."""
        if self.total_runs == 0:
            return 0.0
        return self.total_duration / self.total_runs

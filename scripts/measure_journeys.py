"""Synthetic handler time, including fixture setup. No typing or human measurements."""
import io
import statistics
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout


TRIALS = [
    "Stewardship.test_timer_status",
    "GuidedJourney.test_repair_and_collect",
    "GuidedJourney.test_add_then_stop",
    "GuidedMaintenance.test_approval_and_cancellation",
    "Intentions.test_private_follow_up_without_shell_history",
    "Intentions.test_reopen_by_recognition",
    "Collection.test_duplicate_after_resume",
]


def measure(name):
    times = []
    for _ in range(3):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            suite = unittest.defaultTestLoader.loadTestsFromName("tests.test_m6." + name)
            start = time.perf_counter()
            result = unittest.TestResult()
            suite.run(result)
            times.append((time.perf_counter() - start)*1000)
        if not result.wasSuccessful() or result.testsRun != 1 or result.skipped:
            raise RuntimeError("Check failed. Run tests.test_m6 directly.")
    print(f"| {name} | {statistics.median(times):.1f} |")


if __name__ == "__main__":
    for trial in TRIALS:
        measure(trial)

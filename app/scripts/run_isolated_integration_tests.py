"""Run each desktop integration test in its own killable process.

The parent discovers test IDs once, then launches one child per test. This
keeps Qt state isolated and makes a hung test identifiable in CI output.
"""
import argparse
import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
PATTERN = "test_app_integration.py"


def iter_test_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_test_cases(item)
        else:
            yield item


def discover_test_ids():
    sys.path.insert(0, str(TESTS))
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(TESTS),
        pattern=PATTERN,
        top_level_dir=str(TESTS),
    )
    return [case.id() for case in iter_test_cases(suite)]


def run_child(test_id):
    sys.path.insert(0, str(TESTS))
    suite = unittest.defaultTestLoader.loadTestsFromName(test_id)
    if suite.countTestCases() != 1:
        print(
            f"ERROR: expected exactly one test for {test_id}; "
            f"resolved {suite.countTestCases()}",
            file=sys.stderr,
            flush=True,
        )
        return 2
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_parent(timeout):
    test_ids = discover_test_ids()
    if not test_ids:
        print("ERROR: no desktop integration tests were discovered.", flush=True)
        return 2

    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONUNBUFFERED"] = "1"
    # Ensure child unittest failures containing Persian text can be printed on Windows.
    env["PYTHONIOENCODING"] = "utf-8"
    failures = []

    print(
        f"Discovered {len(test_ids)} desktop integration tests; "
        f"per-test timeout: {timeout:g}s.",
        flush=True,
    )
    for index, test_id in enumerate(test_ids, 1):
        command = [
            sys.executable, "-u", str(Path(__file__).resolve()),
            "--child", test_id,
        ]
        print(
            f"\n[{index}/{len(test_ids)}] START {test_id}",
            flush=True,
        )
        try:
            completed = subprocess.run(
                command,
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            if stdout:
                print(stdout, end="" if stdout.endswith("\n") else "\n", flush=True)
            if stderr:
                print(stderr, end="" if stderr.endswith("\n") else "\n",
                      file=sys.stderr, flush=True)
            print(
                f"TIMEOUT after {timeout:g}s: {test_id} "
                "(child process terminated)",
                flush=True,
            )
            failures.append((test_id, "timeout"))
            continue

        if completed.stdout:
            print(completed.stdout, end="" if completed.stdout.endswith("\n") else "\n",
                  flush=True)
        if completed.stderr:
            print(completed.stderr, end="" if completed.stderr.endswith("\n") else "\n",
                  file=sys.stderr, flush=True)
        if completed.returncode:
            print(
                f"FAIL (exit {completed.returncode}): {test_id}",
                flush=True,
            )
            failures.append((test_id, f"exit {completed.returncode}"))
        else:
            print(f"PASS: {test_id}", flush=True)

    if failures:
        print("\nFAILED DESKTOP INTEGRATION TESTS:", flush=True)
        for test_id, reason in failures:
            print(f"  {reason}: {test_id}", flush=True)
        return 1

    print(f"\nAll {len(test_ids)} desktop integration tests passed.", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--child", metavar="TEST_ID")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")
    if args.child:
        return run_child(args.child)
    return run_parent(args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())

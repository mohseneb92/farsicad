"""Run capability-mapped unittest cases in isolated child processes.

Usage:
    python scripts/run_feature_tests.py --all
    python scripts/run_feature_tests.py --feature FC-A029
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests" / "feature_test_manifest.json"


def run_feature(feature_id):
    with MANIFEST.open(encoding="utf-8") as stream:
        manifest = json.load(stream)
    tests = manifest.get(feature_id)
    if not tests:
        print(f"ERROR: no tests registered for {feature_id}", file=sys.stderr)
        return 2

    # A fresh Python process per capability prevents module globals, Qt state,
    # and accidental shared test fixtures from leaking between feature groups.
    command = [
        sys.executable, str(Path(__file__).resolve()),
        "--feature", feature_id, "--child",
    ]
    if "--child" not in sys.argv:
        return subprocess.call(command, cwd=ROOT)

    import importlib
    import unittest

    sys.path.insert(0, str(ROOT / "tests"))
    suite = unittest.TestSuite()
    for entry in tests:
        module_name, test_name = entry.split(":", 1)
        module = importlib.import_module(module_name)
        case = unittest.defaultTestLoader.loadTestsFromName(test_name, module)
        if case.countTestCases() == 0:
            print(f"ERROR: unresolved test mapping: {entry}", file=sys.stderr)
            return 2
        suite.addTests(case)

    print(f"===== {feature_id}: {suite.countTestCases()} isolated test(s) =====")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true")
    group.add_argument("--feature")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    with MANIFEST.open(encoding="utf-8") as stream:
        manifest = json.load(stream)

    if args.feature:
        if args.child:
            return run_feature_child(args.feature, manifest)
        return run_feature(args.feature)

    failures = []
    for feature_id in manifest:
        print(f"\n===== FEATURE GROUP {feature_id} =====", flush=True)
        command = [
            sys.executable, str(Path(__file__).resolve()),
            "--feature", feature_id, "--child",
        ]
        completed = subprocess.run(command, cwd=ROOT)
        if completed.returncode:
            failures.append((feature_id, completed.returncode))

    if failures:
        print("\nFAILED FEATURE GROUPS:")
        for feature_id, code in failures:
            print(f"  {feature_id}: exit {code}")
        return 1
    print(f"\nAll {len(manifest)} feature groups passed.")
    return 0


def run_feature_child(feature_id, manifest):
    import importlib
    import unittest

    tests = manifest.get(feature_id)
    if not tests:
        print(f"ERROR: no tests registered for {feature_id}", file=sys.stderr)
        return 2
    sys.path.insert(0, str(ROOT / "tests"))
    suite = unittest.TestSuite()
    for entry in tests:
        module_name, test_name = entry.split(":", 1)
        module = importlib.import_module(module_name)
        case = unittest.defaultTestLoader.loadTestsFromName(test_name, module)
        if case.countTestCases() == 0:
            print(f"ERROR: unresolved test mapping: {entry}", file=sys.stderr)
            return 2
        suite.addTests(case)
    print(f"===== {feature_id}: {suite.countTestCases()} isolated test(s) =====")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())

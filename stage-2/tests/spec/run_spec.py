#!/usr/bin/env python3
"""Run the verifier's stage 2 spec-derived tests.

Usage: python3 stage-2/tests/spec/run_spec.py [name-substring]

Builds and starts stage-2's Dockerfile when EXPOSURE_BASE_URL is not set.
Prints one unittest line per test; exits non-zero when any test fails.
"""
import os
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

# Ensure Playwright browsers path is set when running with factory/.venv
if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
    pw_dir = REPO_ROOT / "factory" / ".venv" / "ms-playwright"
    if pw_dir.is_dir():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(pw_dir)


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def main(argv):
    import spec_support
    try:
        spec_support.svc()
    except Exception as exc:
        print(f"RUN FAIL: could not start service: {exc}")
        return 2
    loader = unittest.TestLoader()
    suite = loader.discover(str(HERE), pattern="test_*.py")
    if len(argv) > 1:
        pattern = argv[1]
        suite = unittest.TestSuite([t for t in flatten(suite) if pattern in t.id()])
    print(f"RUN {suite.countTestCases()} spec tests", flush=True)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

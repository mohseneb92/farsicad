# Capability-isolated tests

The Windows workflow keeps its four project-level jobs:

1. `core-tests`
2. `measurement-material-tests`
3. `viewport-tests`
4. `package-windows` (runs only after the three test jobs pass)

Capability-level tests are an additional layer inside the relevant test job,
not a replacement for those four jobs. The registry is
`app/tests/feature_test_manifest.json`; each feature ID maps to explicit
unittest test IDs.

Run every registered capability group from the `app` directory:

```powershell
python scripts/run_feature_tests.py --all
```

Run only one capability:

```powershell
python scripts/run_feature_tests.py --feature FC-A029
```

Each capability group is launched in its own Python child process. This
isolates module globals, Qt application state, and accidental shared fixtures.
A failing group reports its feature ID and exits nonzero; the remaining groups
still run so failures remain attributable. The full project test suites still
run independently before packaging.

Only add a feature mapping when its tests directly verify that capability.
Keep mappings explicit and stable; do not infer feature coverage from filenames.

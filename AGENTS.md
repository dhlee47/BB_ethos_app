# Notes for AI coding assistants

Read these first, in this order:

1. `spec/bb_ethos.spec.json`: the machine-readable specification (inputs, grouping rules, metric
   definitions, settings and defaults, output layout, CLI, invariants, non-goals, backlog).
2. `README.md`: the user guide and the developer commands.
3. `SPEC.md` and `SPEC_distance.md`: the design history and the reasons behind decisions.
   They are narrative and partly superseded; the JSON spec and the tests are authoritative.

Working rules:

- Set up and test: `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`,
  `.venv\Scripts\python -m pytest`. The tests use synthetic data and need no network.
- `bb_ethos/core` has no GUI imports. The window and the CLI both call `core.pipeline.run_and_export`.
- If you change a definition, a default, a flag or an output layout, change `spec/bb_ethos.spec.json`
  in the same commit. `tests/test_spec.py` fails when the settings defaults, the version or the CLI
  flags drift from the spec.
- Never commit real recordings or results. Use `tests/helpers.py` for synthetic data.
- After a visible UI change, regenerate the README images: `.venv\Scripts\python docs\make_screenshots.py`.

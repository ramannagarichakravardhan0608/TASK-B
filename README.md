# Fire AI take-home — Project B

Run the complete offline reproduction:

```bash
make test
make project-b
```

Run against the official NYC 311 2023 API sample:

```bash
python3 run_project_b.py --source api --limit 5000 --out results_api
```

The code is in `project_b/pipeline.py`; the injector, rule detectors, statistical detectors, LLM-review boundary, profile, and metrics are all there. `RESULTS_B.md`, `DECISION_MATRIX.md`, and `AI_USAGE.md` are generated submission artifacts; rerun `python3 write_docs.py` after changing the measurement run.

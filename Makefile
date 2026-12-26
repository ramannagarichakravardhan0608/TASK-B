.PHONY: project-b test
project-b:
	python3 run_project_b.py --source fixture --out results

test:
	python3 -m unittest project_b.test_pipeline -v

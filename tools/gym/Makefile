# Demos (see demos/README.md). Run from tools/gym with the gym venv active.
PY ?= python

.PHONY: demos demo-wing demo-validation demo-grader test-demos
demos: demo-wing demo-validation demo-grader
demo-wing:
	$(PY) -m demos.wing_search
demo-validation:
	$(PY) -m demos.validation_ladson
demo-grader:
	$(PY) -m demos.grader_release
test-demos:
	$(PY) -m pytest -q tests/test_demos.py

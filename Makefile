.PHONY: install test run watch eval

install:
	pip install -r requirements.txt

test:
	pytest -q

run:
	python -m src.auditor.cli run

watch:
	python -m src.auditor.cli watch

eval:
	python -m src.tools.evaluate --samples-dir data/samples/test

.PHONY: install test run watch eval

install:
	@echo "TODO: install dependencies"

test:
	@echo "TODO: run tests"

run:
	@echo "TODO: run end-to-end pipeline"

watch:
	@echo "TODO: watch inbox for new transcripts"

eval:
	python -m src.tools.evaluate --samples-dir data/samples/test

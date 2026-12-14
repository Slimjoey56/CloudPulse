# Common development tasks. Run `make help` to list them.
.DEFAULT_GOAL := help
.PHONY: help install lint format typecheck test check data audit explore evaluate compare calibrate figures pipeline clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-10s %s\n", $$1, $$2}'

install:  ## Install the package with development tools and git hooks
	pip install -e ".[dev]"
	pre-commit install

lint:  ## Lint with Ruff
	ruff check .

format:  ## Auto-format with Ruff
	ruff format .

typecheck:  ## Type-check with mypy
	mypy src

test:  ## Run tests with coverage (fails below 85%)
	pytest --cov=cloudpulse --cov-report=term-missing

check: lint typecheck test  ## Run every quality gate used in CI
	ruff format --check .

data:  ## Download the pinned dataset
	cloudpulse download

audit:  ## Data-quality report
	cloudpulse audit

explore:  ## Per-series exploratory summaries
	cloudpulse explore

evaluate:  ## Robust z-score detector reports
	cloudpulse evaluate

compare:  ## Compare all detectors (point and event metrics)
	cloudpulse compare

calibrate:  ## Validation-chosen thresholds with a refit before the test period
	cloudpulse calibrate

figures:  ## Regenerate documentation figures
	cloudpulse figures

pipeline: audit explore evaluate compare calibrate figures  ## Run the full research pipeline

clean:  ## Remove caches and generated reports (keeps raw data)
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov reports/generated

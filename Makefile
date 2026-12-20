.PHONY: help setup install dev test lint fmt run demo clean

help:
	@echo "setup    create .venv, install everything, check adb"
	@echo "install  install the package with the jpeg extra"
	@echo "dev      install with test and lint tools"
	@echo "test     run the test suite (no phone required)"
	@echo "lint     ruff check"
	@echo "fmt      ruff format"
	@echo "run      start the server on 127.0.0.1:8765"
	@echo "demo     run the server against the fake adb device"
	@echo "clean    remove caches and build artifacts"

setup:
	./scripts/setup.sh

install:
	pip install -e ".[jpeg]"

dev:
	pip install -e ".[dev,jpeg]"

test:
	python -m pytest

lint:
	ruff check src tests
	ruff format --check src tests

fmt:
	ruff check --fix src tests
	ruff format src tests

run:
	python -m palmlink serve --open

demo:
	PALMLINK_ADB=$(CURDIR)/tests/fake_adb.py \
	PALMLINK_TOKEN=demo-token-123456 \
	PALMLINK_CONFIG_DIR=$(CURDIR)/.demo \
	python -m palmlink serve --open

clean:
	rm -rf build dist .pytest_cache .ruff_cache .demo src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

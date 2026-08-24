.PHONY: help install install-dev install-dev-docs test test-cov lint format clean build docker-up docker-down

help:
	@echo "╔════════════════════════════════════════════════════╗"
	@echo "║  Intelligent Trading System - Development Tasks    ║"
	@echo "╚════════════════════════════════════════════════════╝"
	@echo ""
	@echo "Available commands:"
	@echo "  make install           - Install dependencies"
	@echo "  make install-dev       - Install with dev dependencies"
	@echo "  make install-dev-docs  - Install with dev + docs dependencies"
	@echo "  make test              - Run tests"
	@echo "  make test-cov          - Run tests with coverage"
	@echo "  make lint              - Run parity checks (black, isort, flake8, mypy)"
	@echo "  make format            - Auto-format code (black, isort)"
	@echo "  make mypy              - Type checking"
	@echo "  make clean             - Clean build artifacts"
	@echo "  make build             - Build distribution packages"
	@echo "  make docker-build      - Build Docker image"
	@echo "  make docker-up         - Start Docker containers"
	@echo "  make docker-down       - Stop Docker containers"
	@echo "  make requirements      - Export current requirements"
	@echo ""

install:
	pip install -e .

install-dev:
	pip install -e ".[dev]"

install-dev-docs:
	pip install -e ".[dev,docs]"

test:
	pytest tests/

test-cov:
	pytest tests/ --cov=src/trading_system --cov-report=html --cov-report=term-missing

lint:
	python scripts/diagnostics/run_quality_checks.py

format:
	black src/ tests/
	isort src/ tests/

mypy:
	mypy src/trading_system

clean:
	rm -rf build dist *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name ".coverage" -delete
	rm -rf htmlcov/

build: clean
	python -m build

docker-build:
	docker-compose -f docker-compose.yml build

docker-up:
	docker-compose -f docker-compose.yml up -d

docker-down:
	docker-compose -f docker-compose.yml down

requirements:
	pip freeze > requirements.txt

.DEFAULT_GOAL := help

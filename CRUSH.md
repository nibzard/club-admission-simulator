# CRUSH.md

This file provides guidance to Crush (Oak AI agent) when working with code in this repository.

## Build/Run Commands
- Setup: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt
- Run server: uvicorn main:app --host 127.0.0.1 --port 8000
- Run client: python client.py (simulates strategies; use --strategy NAME for specific)
- Single strategy: python client.py --strategy RBCRImproved --games 1

## Test Commands
- No project tests found; add pytest: pip install pytest && pytest (run all)
- Single test: pytest tests/test_module.py::test_function -v
- Run with coverage: pip install pytest-cov && pytest --cov=. --cov-report=html

## Lint/Typecheck Commands
- Format: pip install black && black .
- Lint: pip install flake8 && flake8 .
- Typecheck: pip install mypy && mypy . --strict
- All: pre-commit run --all-files (install pre-commit first if hooks exist)

## Code Style Guidelines
- Imports: Group standard lib, third-party, local; use from ... import ...; sort alphabetically
- Formatting: Black-compliant; 88-char line limit; single quotes for strings
- Types: Use typing (Dict[str, bool], List[Constraint]); Pydantic models for APIs
- Naming: snake_case for vars/functions; PascalCase for classes; descriptive (e.g., make_decision)
- Error handling: Use try-except with logging.error; raise HTTPException for APIs; validate inputs
- Docstrings: Google style; include Args/Returns for methods; update for new strategies
- General: Follow PEP8; async/await for DB/API; no comments unless requested; mimic existing patterns in strategies.py

## Cursor/Copilot Rules
- No .cursor/rules/ or .github/copilot-instructions.md found; follow above guidelines

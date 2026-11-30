.PHONY: check doctor
check:
	uv run --no-project --with pytest python -m pytest -q
doctor:
	bin/doctor

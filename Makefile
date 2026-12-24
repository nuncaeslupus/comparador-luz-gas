.PHONY: sync lint format test test-live test-facturas clean update-skills hero demo

sync:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src tests

format:
	uv run ruff format .
	uv run ruff check --fix .

test:
	uv run pytest -q -m "not live and not facturas" $(filter-out $@,$(MAKECMDGOALS))

test-live:
	uv run pytest -q -m live

# Facturas reales, no versionadas: se salta solo si data/facturas/ está vacío.
test-facturas:
	uv run pytest -q -m facturas

hero:  # redibuja la cabecera del README, docs/hero.svg y docs/hero.png (necesita Chromium)
	uv run --with pillow python tools/hero.py

REELSPEC ?= git+https://github.com/nuncaeslupus/reelspec@a74a63cf7fcfdcc63500828bf3b5fa7a0bd7b33a

demo:  # renderiza el vídeo del README, demo/demo.gif + demo/demo.mp4, desde demo/board.yaml (necesita uv, Chromium de Playwright y ffmpeg)
	uvx --from "$(REELSPEC)" reelspec render demo/board.yaml --format gif,mp4 -o demo/demo

clean:
	rm -rf dist build .pytest_cache .mypy_cache .ruff_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

update-skills:
	git subtree pull --prefix .claude/skills https://github.com/nuncaeslupus/my-skills.git main --squash

%:
	@:

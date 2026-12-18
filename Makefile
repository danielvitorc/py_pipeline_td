.PHONY: merge emails setores gerar-setores test lint fmt tipo install

install:
	poetry install --with dev

merge:
	poetry run td-merge

emails:
	poetry run td-emails

monitorar:
	poetry run td-emails --monitorar

setores:
	poetry run td-setores

gerar-setores:
	poetry run python scripts/gerar_setores.py

test:
	poetry run pytest -q

lint:
	poetry run ruff check src tests scripts

fmt:
	poetry run ruff format src tests scripts

tipo:
	poetry run mypy src/pipeline_td/domain

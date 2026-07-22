PYTHON ?= python
NPM ?= npm

.PHONY: backend frontend doctor test lint migrate seed-demo demo validate-wb backup restore export docker-smoke docker

backend:
	cd backend && $(PYTHON) -m uvicorn app.main:app --reload

frontend:
	cd frontend && $(NPM) run dev

doctor:
	cd backend && $(PYTHON) -m app.tools.doctor

test:
	cd backend && $(PYTHON) -m pytest
	cd frontend && $(NPM) test -- --run

lint:
	cd backend && $(PYTHON) -m ruff check . && $(PYTHON) -m ruff format --check .
	cd frontend && $(NPM) run lint

migrate:
	cd backend && $(PYTHON) -m alembic upgrade head

seed-demo demo:
	cd backend && $(PYTHON) -m app.tasks.seed_demo

validate-wb:
	cd backend && $(PYTHON) -m app.tools.validate_wb_credentials

backup:
	cd backend && $(PYTHON) -m app.tools.database_backup backup --compose-file ../docker-compose.yml --output-dir ../backups

restore:
	cd backend && $(PYTHON) -m app.tools.database_backup restore --compose-file ../docker-compose.yml --backup-file "$(BACKUP_FILE)"

export:
	cd backend && $(PYTHON) -m app.tools.export_report --output-dir ../outputs

docker-smoke:
	cd backend && $(PYTHON) -m app.tools.docker_smoke

docker:
	docker compose up --build

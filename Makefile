# --- GALL & GALL LOWEST PRICE SERVICE ---

.PHONY: setup build up down test seed clean

setup:
	pip install -r requirements.txt

build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

test:
	pytest tests/ -v

seed:
	@echo "Seeding database via API..."
	@curl -X POST http://localhost:8000/admin/seed \
		-u admin:gallgall-secret \
		-H "Content-Type: application/json"

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .pytest_cache
	rm -rf .coverage

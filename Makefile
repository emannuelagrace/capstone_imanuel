.PHONY: up down logs migrate seed test web clean demo-data validate evaluate docs-gen backup lint prod
up:
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f api worker
migrate:
	docker compose exec api alembic upgrade head
seed:
	docker compose exec api python -m seed.run
test:
	docker compose exec api pytest -q
web:
	cd web && npm install && npm run dev
clean:
	docker compose down -v
demo-data:   # HANYA pada DB kosong (setelah migrate, tanpa seed): data demo lengkap sesuai target FRD (50 dokumen, 300+ pasal, 100+ kewajiban)
	docker compose exec api python -m seed.generate --seed 42
	docker compose exec api python -m seed.scale
validate:
	docker compose exec api python -m seed.validate
lint:
	pip install -q -r requirements-dev.txt && ruff check . && pip-audit -r requirements.txt
prod:
	docker compose -f docker-compose.prod.yml up -d --build
evaluate:
	docker compose exec api python -m app.ai.evaluate
docs-gen:
	docker compose exec api python -m seed.data_dictionary
backup:
# database wajib password: kredensial diambil dari environment container (berasal dari .env), tidak ditulis di sini
	docker compose exec -T postgres sh -c 'PGPASSWORD="$$POSTGRES_PASSWORD" pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"' > rcip_backup_$$(date +%Y%m%d_%H%M).sql
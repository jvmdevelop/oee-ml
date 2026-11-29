.PHONY: install dev api web test up down reset emulate slides

install:  ## зависимости
	cd backend && uv sync
	cd frontend && npm ci

api:  ## бэкенд :8000
	cd backend && uv run uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 3

web:  ## фронт :5173 (прокси /api -> :8000)
	cd frontend && npx vite --port 5173

dev:  ## бэкенд + фронт
	$(MAKE) -j2 api web

test:
	cd backend && uv run pytest -q

emulate:  ## эмулятор ТПА из терминала (сервер должен работать)
	cd backend && uv run python -m app.emulator.tpa --speed 300

reset:  ## чистая база для демо (S01 загрузится при старте)
	rm -f backend/oee.db

up:  ## пилот: всё в docker на :8000
	docker compose up -d --build

down:
	docker compose down

slides:  ## презентация: PPTX + PDF (нужен LibreOffice)
	cd presentation && npm ci --silent && node build.js
	soffice --headless --convert-to pdf --outdir presentation presentation/OEE_защита.pptx >/dev/null
	mv presentation/OEE_защита.pdf docs/OE2_презентация.pdf
	@echo "-> presentation/OEE_защита.pptx, docs/OE2_презентация.pdf"

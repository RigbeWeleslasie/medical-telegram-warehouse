# medical-telegram-warehouse

End-to-end ELT data platform for Ethiopian medical-business Telegram channels: Telethon scraping → PostgreSQL data lake/warehouse → dbt star-schema transformation → YOLOv8 image enrichment → FastAPI analytical endpoints → Dagster orchestration.

## Project Structure

```
.
├── .github/workflows/unittests.yml   CI: install deps, run pytest
├── data/raw/                         Raw data lake (telegram_messages/, images/) — gitignored, kept in containers/volumes
├── medical_warehouse/                dbt project (staging + marts models, tests)
├── src/                              Scraper and YOLO detection scripts
├── api/                              FastAPI application (main.py, database.py, schemas.py)
├── notebooks/                        Exploratory analysis
├── tests/                            Python unit tests
├── scripts/                          One-off / orchestration helper scripts
├── docker-compose.yml                Postgres + app containers
└── Dockerfile                        Python environment
```

## Setup

1. Copy `.env.example` to `.env` and fill in:
   - Telegram API credentials from [my.telegram.org](https://my.telegram.org)
   - PostgreSQL credentials
2. Start services:
   ```bash
   docker compose up -d
   ```
3. Install dependencies locally (for running scripts/dbt outside the container):
   ```bash
   pip install -r requirements.txt
   ```

## Status

Project scaffolding only — scraper, dbt models, YOLO enrichment, API endpoints, and Dagster pipeline are not yet implemented.

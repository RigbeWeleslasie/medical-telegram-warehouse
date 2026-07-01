import subprocess
from pathlib import Path

from dagster import op, job, ScheduleDefinition, Definitions, get_dagster_logger

PROJECT_ROOT = Path(__file__).parent
VENV_PYTHON = str(PROJECT_ROOT / ".venv" / "bin" / "python")
VENV_DBT = str(PROJECT_ROOT / ".venv" / "bin" / "dbt")
DBT_PROJECT_DIR = str(PROJECT_ROOT / "medical_warehouse")


def _run(cmd: list[str], cwd: str | None = None):
    logger = get_dagster_logger()
    result = subprocess.run(
        cmd, capture_output=True, text=True, cwd=cwd or str(PROJECT_ROOT)
    )
    if result.stdout:
        logger.info(result.stdout[-3000:])
    if result.returncode != 0:
        if result.stderr:
            logger.error(result.stderr[-2000:])
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")


@op
def scrape_telegram_data(context) -> bool:
    context.log.info("Starting Telegram scrape...")
    _run([VENV_PYTHON, "src/scraper.py"])
    context.log.info("Telegram scrape complete.")
    return True


@op
def load_raw_to_postgres(context, scrape_done: bool) -> bool:
    context.log.info("Loading raw JSON to PostgreSQL...")
    _run([VENV_PYTHON, "src/load_raw_to_postgres.py"])
    context.log.info("Raw load complete.")
    return True


@op
def run_dbt_transformations(context, load_done: bool) -> bool:
    context.log.info("Running dbt seed + run + test...")
    _run([VENV_DBT, "seed", "--profiles-dir", "."], cwd=DBT_PROJECT_DIR)
    _run([VENV_DBT, "run", "--profiles-dir", "."], cwd=DBT_PROJECT_DIR)
    _run([VENV_DBT, "test", "--profiles-dir", "."], cwd=DBT_PROJECT_DIR)
    context.log.info("dbt complete.")
    return True


@op
def run_yolo_enrichment(context, dbt_done: bool) -> bool:
    context.log.info("Running YOLOv8 object detection...")
    _run([VENV_PYTHON, "src/yolo_detect.py"])
    context.log.info("YOLO enrichment complete.")
    return True


@job
def medical_telegram_pipeline():
    scraped = scrape_telegram_data()
    loaded = load_raw_to_postgres(scraped)
    transformed = run_dbt_transformations(loaded)
    run_yolo_enrichment(transformed)


daily_schedule = ScheduleDefinition(
    job=medical_telegram_pipeline,
    cron_schedule="0 6 * * *",
    name="daily_medical_pipeline",
)

defs = Definitions(
    jobs=[medical_telegram_pipeline],
    schedules=[daily_schedule],
)

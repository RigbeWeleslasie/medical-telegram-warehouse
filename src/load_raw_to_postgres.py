import json
import logging
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATA_ROOT = Path("data/raw/telegram_messages")
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "load_raw.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("load_raw")

CREATE_SCHEMA_SQL = "CREATE SCHEMA IF NOT EXISTS raw;"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS raw.telegram_messages (
    id SERIAL PRIMARY KEY,
    message_id BIGINT NOT NULL,
    channel_name TEXT NOT NULL,
    message_date TIMESTAMPTZ,
    message_text TEXT,
    views INTEGER,
    forwards INTEGER,
    has_media BOOLEAN,
    image_path TEXT,
    raw_json JSONB,
    loaded_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (message_id, channel_name)
);
"""

INSERT_SQL = """
INSERT INTO raw.telegram_messages
    (message_id, channel_name, message_date, message_text, views, forwards, has_media, image_path, raw_json)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (message_id, channel_name) DO NOTHING;
"""


def get_connection():
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=os.environ.get("POSTGRES_PORT", 5432),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def load_file(cur, json_file: Path, channel_name: str) -> int:
    with open(json_file, encoding="utf-8") as f:
        records = json.load(f)

    rows = [
        (
            record["id"],
            channel_name,
            record.get("date"),
            record.get("message"),
            record.get("views"),
            record.get("forwards"),
            record.get("has_media"),
            record.get("image_path"),
            json.dumps(record),
        )
        for record in records
    ]

    cur.executemany(INSERT_SQL, rows)
    return len(rows)


def main() -> None:
    conn = get_connection()
    conn.autocommit = False
    cur = conn.cursor()

    cur.execute(CREATE_SCHEMA_SQL)
    cur.execute(CREATE_TABLE_SQL)
    conn.commit()

    total = 0
    for date_dir in sorted(DATA_ROOT.glob("*")):
        if not date_dir.is_dir():
            continue
        for json_file in sorted(date_dir.glob("*.json")):
            channel_name = json_file.stem
            try:
                count = load_file(cur, json_file, channel_name)
                conn.commit()
                total += count
                logger.info(f"Loaded {count} messages from {json_file}")
            except Exception as exc:
                conn.rollback()
                logger.error(f"Failed to load {json_file}: {exc}")

    logger.info(f"Total messages loaded: {total}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()

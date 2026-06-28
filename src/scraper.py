import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError

load_dotenv()

API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
PHONE = os.environ["TELEGRAM_PHONE"]

CHANNELS = [
    "CheMed123",
    "lobelia4cosmetics",
    "tikvahpharma",
]

DATA_ROOT = Path("data/raw")
MESSAGES_ROOT = DATA_ROOT / "telegram_messages"
IMAGES_ROOT = DATA_ROOT / "images"
LOG_DIR = Path("logs")

LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "scraper.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("scraper")


def message_to_dict(message) -> dict:
    return {
        "id": message.id,
        "date": message.date.isoformat() if message.date else None,
        "message": message.message,
        "views": message.views,
        "forwards": message.forwards,
        "has_media": message.media is not None,
        "raw": message.to_dict(),
    }


async def scrape_channel(client: TelegramClient, channel: str) -> None:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    messages_dir = MESSAGES_ROOT / today
    images_dir = IMAGES_ROOT / channel
    messages_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Starting scrape for channel={channel}")
    records = []

    try:
        async for message in client.iter_messages(channel, limit=200):
            record = message_to_dict(message)

            if message.photo:
                image_path = images_dir / f"{message.id}.jpg"
                try:
                    await client.download_media(message, file=str(image_path))
                    record["image_path"] = str(image_path)
                except Exception as exc:
                    logger.error(f"Failed to download image for {channel}/{message.id}: {exc}")
                    record["image_path"] = None
            else:
                record["image_path"] = None

            records.append(record)

    except FloodWaitError as exc:
        logger.error(f"Rate limited on {channel}, must wait {exc.seconds}s")
        return
    except Exception as exc:
        logger.error(f"Error scraping {channel}: {exc}")
        return

    output_file = messages_dir / f"{channel}.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2, default=str)

    logger.info(f"Finished scrape for channel={channel}: {len(records)} messages -> {output_file}")


async def main() -> None:
    client = TelegramClient("medical_warehouse_session", API_ID, API_HASH)
    await client.start(phone=PHONE)

    for channel in CHANNELS:
        await scrape_channel(client, channel)

    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

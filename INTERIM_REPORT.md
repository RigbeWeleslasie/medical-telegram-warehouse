# Interim Report — Medical Telegram Warehouse

## 1. Data Lake Structure

Raw data is partitioned by scrape date and channel, preserving the original Telegram API response alongside a flattened summary:

```
data/raw/
├── telegram_messages/
│   └── 2026-06-28/
│       ├── CheMed123.json          (76 messages)
│       ├── lobelia4cosmetics.json  (200 messages)
│       └── tikvahpharma.json       (200 messages)
└── images/
    ├── CheMed123/{message_id}.jpg          (69 images)
    ├── lobelia4cosmetics/{message_id}.jpg   (200 images)
    └── tikvahpharma/{message_id}.jpg        (51 images)
```

Each JSON record contains: `id`, `date`, `message`, `views`, `forwards`, `has_media`, `image_path`, and the full raw Telethon `Message.to_dict()` payload (preserved for forward compatibility/reprocessing). Scraping activity and errors are logged to `logs/scraper.log`.

`src/load_raw_to_postgres.py` reads every `data/raw/telegram_messages/*/*.json` file and upserts (on `message_id, channel_name`) into `raw.telegram_messages` in PostgreSQL — 476 rows loaded across the 3 channels.

## 2. Star Schema

```
                  ┌────────────────────┐
                  │   dim_channels     │
                  ├────────────────────┤
                  │ channel_key  PK    │
                  │ channel_name       │
                  │ channel_type       │
                  │ first_post_date    │
                  │ last_post_date     │
                  │ total_posts        │
                  │ avg_views          │
                  └─────────┬──────────┘
                            │
                            │ channel_key (FK)
                            ▼
┌────────────────┐   ┌──────────────────────┐   ┌────────────────┐
│   dim_dates     │──▶│     fct_messages      │   │                │
├────────────────┤   ├──────────────────────┤   └────────────────┘
│ date_key   PK   │   │ message_key  PK       │
│ full_date       │   │ message_id            │
│ day_of_week     │   │ channel_key  FK        │
│ day_name        │   │ date_key     FK        │
│ week_of_year    │   │ message_text           │
│ month           │   │ message_length         │
│ month_name      │   │ view_count             │
│ quarter         │   │ forward_count          │
│ year            │   │ has_image              │
│ is_weekend      │   └──────────────────────┘
└────────────────┘
```

**Design decisions:**

- **Surrogate keys over natural keys.** Telegram's `message_id` is only unique *within* a channel (each channel has its own counter), so `fct_messages.message_key` is `md5(channel_name || message_id)` rather than `message_id` alone — this is what the `unique` test actually enforces, while `message_id` is kept as a descriptive attribute.
- **`dim_dates` spans the full min/max date range across all channels** (2022-09-05 to 2026-06-28, ~1,393 rows), not just dates with messages — standard Kimball practice so the date dimension supports gap analysis (e.g. days with zero posts) rather than only days that happened to have activity.
- **`channel_type` is derived via a hardcoded case mapping** (`CheMed123`→Medical, `lobelia4cosmetics`→Cosmetics, `tikvahpharma`→Pharmaceutical) since Telegram doesn't expose a channel category — acceptable for 3 known channels, would need a lookup table if more channels are added later.

## 3. Data Quality Issues Encountered

| Issue | Resolution |
|---|---|
| `message.to_dict()` contains raw Python `datetime` objects, which aren't JSON-serializable by default | Used `json.dump(..., default=str)` in the scraper |
| ~8% of messages (40/476) have no text caption — mostly image-only posts | Staging model only filters rows with **neither** text **nor** media (truly empty records); image-only posts are kept since they matter for the Task 3 YOLO enrichment join on `message_id` |
| `message_id` is not globally unique (per-channel counter) | Introduced a surrogate `message_key` in `fct_messages` instead of relying on `message_id` as the tested primary key |
| Raw `views`/`forwards` can be `NULL` (Telegram omits view counts on some channel types) | Coalesced to `0` in `stg_telegram_messages` so downstream aggregates and the `not_null`/`assert_positive_views` tests are meaningful |
| Local Postgres port 5432 (and 5433) were already occupied by an unrelated container on the dev machine | Remapped this project's Postgres to host port 5434 in `docker-compose.yml` / `.env` |

## Status

Task 1 (scraper, populated data lake, logs) and Task 2 (dbt staging + star schema marts, 22/22 tests passing, docs generated) are complete. Tasks 3-5 (YOLO enrichment, FastAPI, Dagster) are scoped for the final submission.

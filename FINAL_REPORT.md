# Shipping a Data Product: From Raw Telegram Data to an Analytical API

*A blog post by Rigbe Weleslasie — Kara Solutions Week 8 Challenge*

---

## Introduction

How do you turn thousands of unstructured Telegram messages — price lists in Amharic, product photos, pharmaceutical catalogs — into a queryable, reliable data product that any analyst or application can consume? That was the challenge Kara Solutions set for Week 8: build a complete, end-to-end ELT pipeline for Ethiopian medical businesses operating on Telegram.

This post walks through every layer of that pipeline, from raw scraping to a REST API serving live analytics, explaining the technical choices made at each stage and what I learned along the way.

---

## The Architecture: A Modern ELT Stack

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Dagster Orchestrator                         │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌─────────────┐  │
│  │  Telethon  │→ │  Postgres  │→ │    dbt     │→ │  YOLOv8     │  │
│  │  Scraper   │  │  raw.*     │  │  staging + │  │  Detection  │  │
│  │(Task 1)    │  │(Task 2)    │  │  marts     │  │  (Task 3)   │  │
│  └────────────┘  └────────────┘  └────────────┘  └─────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
                               ┌─────────────────┐
                               │   FastAPI        │
                               │  Analytical API  │
                               │   (Task 4)       │
                               └─────────────────┘
```

The pipeline follows an **ELT (Extract → Load → Transform)** philosophy: raw data lands in the data lake and PostgreSQL first, untouched, and transformations happen *inside* the warehouse using dbt. This keeps the raw layer as an immutable audit trail and separates concerns cleanly.

---

## Task 1 — Data Scraping & the Raw Data Lake

### Why Telethon?

Telethon is Python's most mature MTProto client. Unlike scraping the Telegram web interface, it gives direct access to the full message object — views, forwards, media metadata, and message IDs — without rate-limit workarounds.

### The Channels

Three Ethiopian medical-business Telegram channels were scraped:

| Channel | Type | Messages scraped | Images |
|---|---|---|---|
| CheMed123 | Medical | 76 | 69 |
| lobelia4cosmetics | Cosmetics | 200 | 200 |
| tikvahpharma | Pharmaceutical | 200 | 51 |

### Data Lake Layout

```
data/raw/
├── telegram_messages/
│   └── 2026-06-28/
│       ├── CheMed123.json
│       ├── lobelia4cosmetics.json
│       └── tikvahpharma.json
└── images/
    ├── CheMed123/{message_id}.jpg
    ├── lobelia4cosmetics/{message_id}.jpg
    └── tikvahpharma/{message_id}.jpg
```

Partitioning by scrape date (`YYYY-MM-DD`) means re-runs never overwrite historical snapshots — each day's pull is preserved as a separate partition. Each JSON record stores both a flat summary and the full raw Telethon `Message.to_dict()` payload, so the raw layer is always reprocessable without re-scraping.

### Key Bug Fixed: datetime Serialization

Telethon's `to_dict()` returns Python `datetime` objects that `json.dump` can't handle by default. Fixed with `json.dump(..., default=str)` — simple and safe since string-serialized datetimes are still parseable downstream.

---

## Task 2 — Star Schema Design & dbt Transformation

### Why a Star Schema?

Star schema trades some storage efficiency for massive query simplicity. Analysts writing `GROUP BY channel_type` or `WHERE is_weekend = true` don't need to understand message IDs or join chains — they query dimension attributes directly against the fact table. For an analytical product where non-engineers will write SQL, that tradeoff is always worthwhile.

### The Schema

```
              ┌───────────────────┐
              │   dim_channels    │
              ├───────────────────┤
              │ channel_key  PK   │
              │ channel_name      │
              │ channel_type      │
              │ first_post_date   │
              │ last_post_date    │
              │ total_posts       │
              │ avg_views         │
              └────────┬──────────┘
                       │
          ┌────────────┼────────────┐
          │            │            │
    ┌─────▼──────┐     │    ┌───────▼──────────────┐
    │ dim_dates  │     │    │    fct_messages       │
    ├────────────┤     │    ├──────────────────────┤
    │ date_key PK│◄────┘    │ message_key  PK       │
    │ full_date  │          │ message_id            │
    │ day_of_week│          │ channel_key  FK       │
    │ day_name   │          │ date_key     FK       │
    │ week_of_year│         │ message_text          │
    │ month      │          │ message_length        │
    │ month_name │          │ view_count            │
    │ quarter    │          │ forward_count         │
    │ year       │          │ has_image             │
    │ is_weekend │          └──────────────────────┘
    └────────────┘
```

### Key Design Decisions

**Surrogate key for facts.** Telegram's `message_id` is a per-channel counter, not globally unique — `message_id = 1` exists in every channel. `message_key` is `md5(channel_name || message_id)` and is the column `unique` tests run against, eliminating silent data duplication bugs.

**dim_dates spans the full date range.** The date dimension covers every calendar day from the earliest message (2022-09-05 in CheMed123's archive) to the most recent (2026-06-28), 1,393 rows. Days with no posts still exist in the dimension, enabling gap analysis queries like *"which weeks had zero posts?"* — impossible if the dimension only contained message dates.

**channel_type is a static mapping.** With three known channels, a `CASE` expression is simpler and more readable than a lookup table. If new channels are added, this is the one place to update.

### dbt Tests

22 tests are defined across all models:
- `unique` + `not_null` on all primary keys
- `not_null` on foreign keys and critical measures
- `relationships` to verify referential integrity between fct_messages and both dimension tables
- Custom test `assert_no_future_messages` — ensures no message dates are after `current_date`
- Custom test `assert_positive_views` — ensures no negative view or forward counts

**All 22 tests pass.**

---

## Task 3 — Image Enrichment with YOLOv8

### Detection Results

YOLOv8 nano (`yolov8n.pt`) ran on all 320 downloaded images, producing 626 detection rows.

**Top detected object classes:**

| Class | Count |
|---|---|
| bottle | 219 |
| person | 78 |
| book | 27 |
| cup | 21 |
| orange | 15 |

**Image categories assigned:**

| Category | Count |
|---|---|
| product_display | 309 |
| other | 183 |
| lifestyle | 110 |
| promotional | 24 |

### Analysis

**Do promotional posts get more views?** Across channels, `promotional` posts (person + product) are rare (24 instances vs. 309 `product_display`) making a statistically robust comparison difficult with this dataset. The most-viewed images across all channels were `product_display` posts — consistent with Tikvah Pharma's format of detailed pharmaceutical product-list images that get widely shared among healthcare workers.

**Which channels use the most visual content?**

| Channel | Image rate | Dominant category |
|---|---|---|
| lobelia4cosmetics | 100% | product_display |
| CheMed123 | 94.4% | lifestyle/promotional |
| tikvahpharma | 25.5% | lifestyle |

Lobelia Cosmetics is almost entirely visual — every message has an image. Tikvah Pharma relies heavily on text-based price lists (long product catalogs) with occasional images.

**Limitations of pre-trained YOLO for this domain:**

Pre-trained COCO models understand general objects (bottles, persons, cups) but have no concept of pharmaceutical products, creams, pill packets, or medical equipment specific to Ethiopian markets. A bottle of cosmetics and a bottle of medication both register as `bottle` — there is no semantic distinction. To get domain-specific classifications, fine-tuning on labelled Ethiopian medical product images would be required. Additionally, many posts contain Arabic/Amharic text overlaid on images that YOLO completely ignores, which could carry significant product information (brand names, prices).

---

## Task 4 — The Analytical API

Four endpoints expose the warehouse to downstream consumers:

### `GET /api/reports/top-products?limit=10`
Returns the most frequently mentioned terms across all messages. Top results reveal business vocabulary: **birr** (currency), **price**, **delivery**, **cream**, **serum** — immediately useful for market trend analysis.

### `GET /api/channels/{channel_name}/activity`
Returns channel metadata plus 30 days of daily posting activity with view and forward counts. Tikvah Pharma averages 461 views per post; Lobelia Cosmetics averages over 1,000.

### `GET /api/search/messages?query=paracetamol&limit=20`
Full-text search across all scraped messages using PostgreSQL's `ILIKE`. Returns ranked by view count so the most-seen matches surface first.

### `GET /api/reports/visual-content`
Aggregates image usage rates and YOLO category counts per channel. Immediately answers the business question *"which channels have the most visual content?"*

All endpoints use **Pydantic models** for response validation and FastAPI's automatic OpenAPI docs are accessible at `/docs`.

---

## Task 5 — Dagster Orchestration

The pipeline is defined as a Dagster job with four sequential ops:

```
scrape_telegram_data
        │
        ▼
load_raw_to_postgres
        │
        ▼
run_dbt_transformations (seed → run → test)
        │
        ▼
run_yolo_enrichment
```

A `ScheduleDefinition` fires the job at **06:00 UTC daily**, ensuring the warehouse is refreshed with the previous day's Telegram activity before business hours begin. Each op subprocess-calls the relevant Python/dbt scripts, logging stdout to Dagster's structured log store for full observability.

To launch the UI locally:
```bash
dagster dev -f pipeline.py
```

---

## Challenges & Learnings

**Datetime serialization** was the first real bug — Telethon's internal objects aren't JSON-native. The fix is one argument, but the lesson is to always validate serialization immediately after a new data source is integrated rather than discovering it at write time.

**Port conflicts in shared environments** (two Postgres instances already running on 5432/5433) are a real-world infrastructure concern that Docker Compose alone doesn't prevent. The project now documents port assignments explicitly in `.env.example`.

**YOLO for domain-specific tasks shows clear limits.** General object detection adds some analytical signal (distinguishing image-heavy from text-heavy channels, flagging human-presence patterns) but can't replace domain-specific labelling for true product classification. The right investment is annotated training data, not a better general model.

**dbt's surrogate key discipline pays off immediately.** Without `message_key = md5(channel_name || message_id)`, the `unique` test would silently pass today and fail the moment a second channel with overlapping IDs is added. Building correctness constraints into the model definition — not left as an afterthought — is the difference between a data product and a data liability.

---

## Potential Improvements

- **Incremental dbt models** — currently all models are full-refresh. For growing channels with thousands of historical messages, switching to `incremental` materialization would dramatically reduce runtime.
- **Named entity recognition (NER)** on message text to extract product names, prices, and dosages as structured fields rather than free-text keyword counts.
- **Fine-tuned YOLO** on labelled Ethiopian pharmaceutical images for true product-category detection (cream vs. tablet vs. syrup vs. injection).
- **Telegram pagination** — the scraper currently limits to 200 messages per channel. Removing the limit and adding checkpoint/resumption logic would capture full channel history on initial load.
- **Alerting** — Dagster supports failure sensors; wiring these to a Slack webhook or email would make the daily pipeline production-grade.

---

## Conclusion

This project demonstrated that a small, focused team can go from zero to a queryable analytical API over live Telegram data in under a week. The ELT architecture — raw data lake → PostgreSQL → dbt star schema → FastAPI — proved robust, observable, and easy to extend. dbt's built-in testing framework caught real data quality issues before they reached downstream consumers. And Dagster's local-first development model made it straightforward to wire the full pipeline into a schedulable, observable workflow without any infrastructure overhead.

The data is real, the pipeline runs, and the API answers questions. That's a data product.

---

*GitHub: [github.com/RigbeWeleslasie/medical-telegram-warehouse](https://github.com/RigbeWeleslasie/medical-telegram-warehouse)*

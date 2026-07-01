from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import text

from .database import get_db
from .schemas import TopProduct, ChannelActivity, ChannelActivityDay, MessageResult, VisualContentStat

app = FastAPI(
    title="Medical Telegram Warehouse API",
    description="Analytical API over Ethiopian medical-business Telegram data.",
    version="1.0.0",
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get(
    "/api/reports/top-products",
    response_model=list[TopProduct],
    summary="Top mentioned terms across all channels",
)
def top_products(
    limit: int = Query(10, ge=1, le=100, description="Number of top terms to return"),
    db: Session = Depends(get_db),
):
    sql = text("""
        select word as term, count(*) as mention_count
        from (
            select regexp_split_to_table(lower(message_text), '\\s+') as word
            from public.fct_messages
            where message_text is not null
        ) words
        where length(word) > 3
          and word ~ '^[a-zA-Z]'
          and word not in (
            'with','that','this','from','have','will','they','their',
            'been','were','which','your','more','also','than','when',
            'what','some','into','just','like','there','about','http',
            'https','www.','t.me'
          )
        group by word
        order by mention_count desc
        limit :limit
    """)
    rows = db.execute(sql, {"limit": limit}).fetchall()
    return [TopProduct(term=r.term, mention_count=r.mention_count) for r in rows]


@app.get(
    "/api/channels/{channel_name}/activity",
    response_model=ChannelActivity,
    summary="Posting activity and daily trends for a channel",
)
def channel_activity(channel_name: str, db: Session = Depends(get_db)):
    meta_sql = text("""
        select c.channel_name, c.channel_type, c.total_posts, c.avg_views
        from public.dim_channels c
        where lower(c.channel_name) = lower(:channel_name)
    """)
    meta = db.execute(meta_sql, {"channel_name": channel_name}).fetchone()
    if not meta:
        raise HTTPException(status_code=404, detail=f"Channel '{channel_name}' not found")

    daily_sql = text("""
        select d.full_date::text as date,
               count(*) as post_count,
               coalesce(sum(f.view_count), 0) as total_views,
               coalesce(sum(f.forward_count), 0) as total_forwards
        from public.fct_messages f
        join public.dim_channels c on f.channel_key = c.channel_key
        join public.dim_dates d on f.date_key = d.date_key
        where lower(c.channel_name) = lower(:channel_name)
        group by d.full_date
        order by d.full_date desc
        limit 30
    """)
    daily_rows = db.execute(daily_sql, {"channel_name": channel_name}).fetchall()

    return ChannelActivity(
        channel_name=meta.channel_name,
        channel_type=meta.channel_type,
        total_posts=meta.total_posts,
        avg_views=round(float(meta.avg_views or 0), 1),
        daily_activity=[
            ChannelActivityDay(
                date=r.date,
                post_count=r.post_count,
                total_views=r.total_views,
                total_forwards=r.total_forwards,
            )
            for r in daily_rows
        ],
    )


@app.get(
    "/api/search/messages",
    response_model=list[MessageResult],
    summary="Search messages containing a keyword",
)
def search_messages(
    query: str = Query(..., description="Keyword to search for"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    db: Session = Depends(get_db),
):
    sql = text("""
        select f.message_id, c.channel_name,
               d.full_date::text as message_date,
               f.message_text, f.view_count, f.forward_count, f.has_image
        from public.fct_messages f
        join public.dim_channels c on f.channel_key = c.channel_key
        join public.dim_dates d on f.date_key = d.date_key
        where f.message_text ilike '%' || :query || '%'
        order by f.view_count desc
        limit :limit
    """)
    rows = db.execute(sql, {"query": query, "limit": limit}).fetchall()
    return [
        MessageResult(
            message_id=r.message_id,
            channel_name=r.channel_name,
            message_date=r.message_date,
            message_text=r.message_text,
            view_count=r.view_count,
            forward_count=r.forward_count,
            has_image=r.has_image,
        )
        for r in rows
    ]


@app.get(
    "/api/reports/visual-content",
    response_model=list[VisualContentStat],
    summary="Image usage and YOLO category stats per channel",
)
def visual_content(db: Session = Depends(get_db)):
    sql = text("""
        select
            c.channel_name,
            count(distinct f.message_key) as total_messages,
            count(distinct f.message_key) filter (where f.has_image) as messages_with_images,
            round(100.0 * count(distinct f.message_key) filter (where f.has_image)
                  / nullif(count(distinct f.message_key), 0), 1) as image_rate_pct,
            count(*) filter (where i.image_category = 'promotional') as promotional,
            count(*) filter (where i.image_category = 'product_display') as product_display,
            count(*) filter (where i.image_category = 'lifestyle') as lifestyle,
            count(*) filter (where i.image_category = 'other') as other
        from public.fct_messages f
        join public.dim_channels c on f.channel_key = c.channel_key
        left join public.fct_image_detections i on i.channel_key = c.channel_key
            and i.message_id = f.message_id
        group by c.channel_name
        order by messages_with_images desc
    """)
    rows = db.execute(sql).fetchall()
    return [
        VisualContentStat(
            channel_name=r.channel_name,
            total_messages=r.total_messages,
            messages_with_images=r.messages_with_images,
            image_rate_pct=float(r.image_rate_pct or 0),
            promotional=r.promotional,
            product_display=r.product_display,
            lifestyle=r.lifestyle,
            other=r.other,
        )
        for r in rows
    ]

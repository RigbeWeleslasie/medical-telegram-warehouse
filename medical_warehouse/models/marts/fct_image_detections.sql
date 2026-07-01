with detections as (
    select * from {{ ref('yolo_detections') }}
),

messages as (
    select message_id, channel_name, message_date from {{ ref('stg_telegram_messages') }}
    where has_image = true
),

channels as (
    select channel_key, channel_name from {{ ref('dim_channels') }}
),

dates as (
    select date_key, full_date from {{ ref('dim_dates') }}
)

select
    md5(detections.channel_name || '-' || detections.message_id) as detection_key,
    detections.message_id::bigint as message_id,
    channels.channel_key,
    dates.date_key,
    detections.detected_class,
    detections.confidence_score,
    detections.image_category
from detections
left join messages
    on detections.message_id = messages.message_id::text
    and detections.channel_name = messages.channel_name
left join channels on detections.channel_name = channels.channel_name
left join dates on messages.message_date::date = dates.full_date

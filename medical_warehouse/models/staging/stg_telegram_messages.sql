with source as (
    select * from raw.telegram_messages
),

cleaned as (
    select
        message_id,
        channel_name,
        message_date::timestamp as message_date,
        trim(message_text) as message_text,
        coalesce(views, 0) as view_count,
        coalesce(forwards, 0) as forward_count,
        coalesce(has_media, false) as has_media,
        image_path,
        (image_path is not null) as has_image,
        length(coalesce(trim(message_text), '')) as message_length
    from source
    where not (
        (message_text is null or trim(message_text) = '')
        and coalesce(has_media, false) = false
    )
)

select * from cleaned

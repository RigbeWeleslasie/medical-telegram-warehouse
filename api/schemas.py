from pydantic import BaseModel, Field
from typing import Optional


class TopProduct(BaseModel):
    term: str
    mention_count: int


class ChannelActivityDay(BaseModel):
    date: str
    post_count: int
    total_views: int
    total_forwards: int


class ChannelActivity(BaseModel):
    channel_name: str
    channel_type: str
    total_posts: int
    avg_views: float
    daily_activity: list[ChannelActivityDay]


class MessageResult(BaseModel):
    message_id: int
    channel_name: str
    message_date: Optional[str]
    message_text: Optional[str]
    view_count: int
    forward_count: int
    has_image: bool


class VisualContentStat(BaseModel):
    channel_name: str
    total_messages: int
    messages_with_images: int
    image_rate_pct: float
    promotional: int
    product_display: int
    lifestyle: int
    other: int

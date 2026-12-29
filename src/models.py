from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class TopicConfig:
    key: str
    short_name: str
    name: str
    emoji: str
    hashtag: str


@dataclass
class Attachment:
    label: str
    url: str


@dataclass
class Article:
    article_id: str
    title: str
    url: str
    topic_key: str = "tin_khac"
    dav_module: str = ""
    published_date: str = ""
    summary: str = ""
    attachments: List[Attachment] = field(default_factory=list)
    is_filtered: bool = False
    filter_reason: str = ""
    first_seen_at: Optional[str] = None
    notified: bool = False

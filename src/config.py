import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set

from dotenv import load_dotenv

from .models import TopicConfig

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DAV_BASE_URL = "https://dav.gov.vn"
DAV_HOMEPAGE_URL = "https://dav.gov.vn/"

TOPICS: List[TopicConfig] = [
    TopicConfig(
        key="thu_hoi_vpcl",
        short_name="Thu hồi / VPCL",
        name="Thu hồi thuốc & Vi phạm chất lượng",
        emoji="🔴",
        hashtag="#ThuHoiThuoc",
    ),
    TopicConfig(
        key="xu_ly_vi_pham",
        short_name="Xử lý vi phạm",
        name="Xử phạt vi phạm hành chính",
        emoji="⚖️",
        hashtag="#XuLyViPham",
    ),
    TopicConfig(
        key="dang_ky_thuoc",
        short_name="Đăng ký thuốc",
        name="Đăng ký & Gia hạn lưu hành thuốc",
        emoji="🟡",
        hashtag="#DangKyThuoc",
    ),
    TopicConfig(
        key="gmp_glp",
        short_name="GMP / GLP",
        name="Cơ sở đạt GMP / GLP",
        emoji="🟢",
        hashtag="#GMP_GLP",
    ),
    TopicConfig(
        key="dau_thau",
        short_name="Đấu thầu thuốc",
        name="Thông tin đấu thầu thuốc",
        emoji="🟡",
        hashtag="#DauThauThuoc",
    ),
    TopicConfig(
        key="quan_ly_duoc",
        short_name="Quản lý / Pháp chế",
        name="Văn bản quản lý, giá & cung ứng thuốc",
        emoji="🟡",
        hashtag="#QuanLyDuoc",
    ),
    TopicConfig(
        key="tin_khac",
        short_name="Tin DAV khác",
        name="Thông tin khác từ Cục Quản lý Dược",
        emoji="🔵",
        hashtag="#TinDAV",
    ),
]

TOPICS_BY_KEY: Dict[str, TopicConfig] = {t.key: t for t in TOPICS}


def _parse_bool(value: str, default: bool = True) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _parse_int(value: str, default: int) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _parse_admin_ids(value: str) -> Set[int]:
    ids: Set[int] = set()
    if not value:
        return ids
    for part in value.split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            ids.add(int(part))
    return ids


@dataclass
class Settings:
    bot_token: str
    chat_id: str
    admin_user_ids: Set[int]
    timezone: str
    db_path: Path
    poll_interval_business_minutes: int
    poll_interval_offhours_minutes: int
    business_hour_start: int
    business_hour_end: int
    filter_exclude_cosmetics: bool
    filter_exclude_office: bool
    verify_ssl: bool
    log_level: str


def load_settings() -> Settings:
    raw_db = os.getenv("DB_PATH", "data/dav_bot.db").strip()
    db_path = Path(raw_db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    return Settings(
        bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        admin_user_ids=_parse_admin_ids(os.getenv("ADMIN_USER_IDS", "")),
        timezone=os.getenv("TIMEZONE", "Asia/Ho_Chi_Minh").strip() or "Asia/Ho_Chi_Minh",
        db_path=db_path,
        poll_interval_business_minutes=_parse_int(
            os.getenv("POLL_INTERVAL_BUSINESS_MINUTES", "5"), 5
        ),
        poll_interval_offhours_minutes=_parse_int(
            os.getenv("POLL_INTERVAL_OFFHOURS_MINUTES", "60"), 60
        ),
        business_hour_start=_parse_int(os.getenv("BUSINESS_HOUR_START", "7"), 7),
        business_hour_end=_parse_int(os.getenv("BUSINESS_HOUR_END", "18"), 18),
        filter_exclude_cosmetics=_parse_bool(
            os.getenv("FILTER_EXCLUDE_COSMETICS", "true"), True
        ),
        filter_exclude_office=_parse_bool(
            os.getenv("FILTER_EXCLUDE_OFFICE", "true"), True
        ),
        verify_ssl=_parse_bool(os.getenv("DAV_VERIFY_SSL", "true"), True),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
    )

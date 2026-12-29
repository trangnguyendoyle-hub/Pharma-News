import re
from typing import Tuple

from .config import Settings

COSMETIC_STRONG_PATTERNS = [
    r"\bqld-mp\b",
    r"phiếu công bố sản phẩm mỹ phẩm",
    r"hồ sơ công bố mỹ phẩm",
    r"sản phẩm mỹ phẩm",
    r"\bqt\.mp\.",
]

COSMETIC_GENERAL_RE = re.compile(r"\bmỹ phẩm\b", re.IGNORECASE)
DRUG_PROTECT_RE = re.compile(
    r"\b(thuốc|dược chất|hoạt chất|nguyên liệu làm thuốc|vắc xin|sinh phẩm|giấy đăng ký lưu hành|\bgmp\b|\bglp\b)\b",
    re.IGNORECASE,
)

OFFICE_NOISE_PATTERNS = [
    r"\bqld-vp\b",
    r"mời báo giá",
    r"báo giá cung cấp dịch vụ",
    r"dự toán ngân sách",
    r"quyết toán ngân sách",
    r"tuyển dụng công chức",
    r"tuyển dụng viên chức",
    r"đi công tác nước ngoài",
    r"tcvn iso 9001",
    r"\bqt\.vp\.",
    r"\bqt\.tr\.",
    r"bộ phận một cửa",
]

EXCLUDED_DAV_MODULES = {
    "thông tin tuyển dụng",
    "cải cách hành chính",
    "iso cải cách hành chính",
    "thư viện ảnh",
    "thư viện video",
}


def evaluate_filter(
    title: str,
    dav_module: str = "",
    settings: Settings = None,
) -> Tuple[bool, str]:
    """
    Decide if an article should be filtered out (excluded).
    Returns (is_filtered, reason).
    """
    exclude_cosmetics = settings.filter_exclude_cosmetics if settings else True
    exclude_office = settings.filter_exclude_office if settings else True

    title_low = (title or "").lower()
    module_low = (dav_module or "").strip().lower()

    if exclude_office and module_low in EXCLUDED_DAV_MODULES:
        return True, f"Mục nội bộ ({dav_module})"

    if exclude_office:
        for pat in OFFICE_NOISE_PATTERNS:
            if re.search(pat, title_low, re.IGNORECASE):
                return True, "Nội bộ / Báo giá / ISO"

    if exclude_cosmetics:
        for pat in COSMETIC_STRONG_PATTERNS:
            if re.search(pat, title_low, re.IGNORECASE):
                return True, "Mỹ phẩm (QLD-MP)"
        if COSMETIC_GENERAL_RE.search(title_low) and not DRUG_PROTECT_RE.search(title_low):
            return True, "Mỹ phẩm"

    return False, ""


def classify_topic(title: str, dav_module: str = "") -> str:
    """Classify a pharmaceutical DAV article into one of the topic keys."""
    t = (title or "").lower()
    m = (dav_module or "").lower()

    # 1. Thu hồi thuốc / Vi phạm chất lượng / Thuốc giả / Tiền kiểm
    if any(
        kw in t
        for kw in (
            "thu hồi",
            "đình chỉ lưu hành",
            "vi phạm mức độ",
            "vi phạm chất lượng",
            "vi phạm về chất lượng",
            "thuốc giả",
            "thuốc nhập lậu",
            "mạo danh",
            "tiền kiểm",
        )
    ) or any(
        kw in m
        for kw in (
            "thu hồi thuốc",
            "vi phạm chất lượng",
            "tiền kiểm",
        )
    ):
        return "thu_hoi_vpcl"

    # 2. Xử phạt vi phạm hành chính
    if any(kw in t for kw in ("qđ-xphc", "xử phạt vi phạm hành chính", "xử lý vi phạm")) or (
        "xử lý vi phạm" in m
    ):
        return "xu_ly_vi_pham"

    # 3. GMP / GLP / GSP / GDP
    if re.search(r"\b(gmp|glp|gsp|gdp)\b", t) or any(kw in m for kw in ("gmp", "glp")):
        return "gmp_glp"

    # 4. Đăng ký thuốc / Gia hạn lưu hành
    if any(
        kw in t
        for kw in (
            "giấy đăng ký lưu hành",
            "đăng ký lưu hành",
            "đăng ký thuốc",
            "qld-đk",
            "gia hạn thuốc",
        )
    ) or "đăng ký thuốc" in m:
        return "dang_ky_thuoc"

    # 5. Đấu thầu thuốc / KQTT / PIC/s / ICH
    if any(
        kw in t
        for kw in (
            "đấu thầu",
            "báo cáo kqtt",
            "kết quả trúng thầu",
            "pic/s",
            "thành viên pic",
        )
    ) or "đấu thầu" in m:
        return "dau_thau"

    # 6. Văn bản quản lý, giá, cung ứng, dự thảo thông tư
    if any(
        kw in t
        for kw in (
            "qld-kd",
            "qld-cl",
            "byt-qld",
            "dự thảo thông tư",
            "dự thảo nghị định",
            "cung ứng thuốc",
            "giá thuốc",
            "dự trữ quốc gia",
            "kiến nghị của doanh nghiệp",
            "hội nghị",
        )
    ) or any(kw in m for kw in ("chỉ đạo", "doanh nghiệp", "công văn chung")):
        return "quan_ly_duoc"

    return "tin_khac"

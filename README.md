# DAV Telegram Bot — Theo dõi tin Y Dược từ trang chủ Cục Quản lý Dược (`dav.gov.vn`)

Bot Telegram quét trực tiếp **duy nhất trang chủ `https://dav.gov.vn/`**, chống trùng lặp toàn cục theo mã bài viết (`article_id`), tự động lọc bỏ tin nhiễu (mỹ phẩm `QLD-MP`, mời báo giá nội bộ `QLD-VP`, quy trình ISO) và phân loại tự động theo nhóm chủ đề Y Dược.

## Điểm nổi bật

- **Nguồn quét duy nhất (`https://dav.gov.vn/`):** Chỉ 1 request mỗi lần quét (mất ~1 giây), bắt tin mới ngay khi lên trang chủ.
- **Chống trùng lặp toàn cục:** Lưu khóa chính theo mã bài viết duy nhất (`-nXXXX.html`) trong SQLite — dù 1 công văn xuất hiện ở nhiều khối trên trang chủ vẫn chỉ gửi đúng **1 lần**.
- **Quét thông minh theo giờ hành chính:**
  - Giờ hành chính (Thứ 2–Thứ 6, 7h–18h): **5 phút/lần**.
  - Ngoài giờ & cuối tuần: **60 phút/lần**.
- **Bộ lọc thông minh & Tự gắn nhãn chủ đề:**
  - 🧹 **Tự loại bỏ:** Tin mỹ phẩm (`QLD-MP`, *Phiếu công bố sản phẩm mỹ phẩm*), mời báo giá/ngân sách/nội bộ (`QLD-VP`), quy trình ISO/tuyển dụng (`QT.VP.`, `QT.MP.`).
  - 🏷️ **Tự phân loại:** 🔴 Thu hồi/VPCL • ⚖️ Xử lý vi phạm (`QĐ-XPHC`) • 🟡 Đăng ký thuốc • 🟢 GMP/GLP • 🟡 Đấu thầu thuốc • 🟡 Quản lý/Pháp chế • 🔵 Tin DAV khác.
- **Tự trích xuất file đính kèm:** Khi có bài mới, bot tự vào trang chi tiết lấy ngày đăng, tóm tắt ngắn và link tải trực tiếp file PDF/DOC/XLS đính kèm.

---

## Cách chạy trên Windows

1. Mở file `.env` bằng Notepad, điền `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID`.
2. Nhấp đúp **`start_bot.bat`** (giữ cửa sổ đen mở để bot chạy nền).

### Chạy thử bộ quét & bộ lọc (không cần Telegram)
```powershell
.\.venv\Scripts\python.exe run.py --dry-run
```

---

## Các lệnh trên Telegram

- `/start` — Giới thiệu bot, lấy Chat ID và mở menu chủ đề.
- `/latest` — Xem **10 tin Y Dược mới nhất** (đã lọc sạch mỹ phẩm & nội bộ).
- `/menu` — Lọc tin đã lưu theo từng nhóm chủ đề (Thu hồi, Xử lý vi phạm, Đăng ký thuốc, GMP/GLP...).
- `/check` — Chủ động quét ngay `https://dav.gov.vn/`.
- `/filtered` — Xem các bài **đã bị bộ lọc tự động loại bỏ** (kèm lý do) để kiểm chứng độ chính xác.
- `/testalert` — Gửi thử 1 bản tin cảnh báo mẫu.
- `/search <từ khóa>` — Tìm kiếm nhanh trong các bài đã lưu (VD: `/search GMP`, `/search xử phạt`).
- `/status` — Xem trạng thái kết nối, chế độ giờ hành chính/ngoài giờ và thống kê số bài.

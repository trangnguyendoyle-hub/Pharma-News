import asyncio
import html
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import httpx

from src.config import BASE_DIR, DAV_HOMEPAGE_URL, TOPICS_BY_KEY, load_settings
from src.filters import classify_topic, evaluate_filter
from src.models import Article
from src.scraper import DavScraper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("dav_actions")

STATE_FILE = BASE_DIR / "state" / "dav_state.json"


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def _norm_compare(text: str) -> str:
    return " ".join((text or "").lower().split())


def format_alert_payload(article: Article) -> Tuple[str, dict]:
    topic = TOPICS_BY_KEY.get(article.topic_key, TOPICS_BY_KEY["tin_khac"])
    source_line = (
        f"<i>DAV • {_esc(article.dav_module)}</i> • {topic.hashtag}"
        if article.dav_module
        else f"<i>Cục Quản lý Dược (DAV)</i> • {topic.hashtag}"
    )

    lines = [
        f"{topic.emoji} <b>{_esc(topic.name.upper())}</b>",
        source_line,
        "",
        f"📌 <b>{_esc(article.title)}</b>",
    ]
    if article.published_date:
        lines.append(f"📅 Ngày đăng: <code>{_esc(article.published_date)}</code>")

    if article.summary and _norm_compare(article.summary) != _norm_compare(article.title):
        summary_text = article.summary
        if len(summary_text) > 450:
            summary_text = summary_text[:447].rstrip() + "..."
        lines.append("")
        lines.append(f"📝 {_esc(summary_text)}")

    if article.attachments:
        lines.append("")
        lines.append(f"📎 <b>Tệp đính kèm ({len(article.attachments)}):</b>")
        for idx, att in enumerate(article.attachments[:5], start=1):
            label = att.label if len(att.label) <= 60 else att.label[:57] + "..."
            lines.append(f'  {idx}. <a href="{_esc(att.url)}">{_esc(label)}</a>')

    keyboard = [[{"text": "🔗 Xem bài gốc trên DAV", "url": article.url}]]
    for idx, att in enumerate(article.attachments[:3], start=1):
        btn_label = (
            f"📎 Tải file đính kèm {idx}"
            if len(article.attachments) > 1
            else "📎 Tải file đính kèm"
        )
        keyboard.append([{"text": btn_label, "url": att.url}])

    return "\n".join(lines), {"inline_keyboard": keyboard}


async def send_telegram_message(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    text: str,
    reply_markup: dict = None,
) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    resp = await client.post(url, json=payload, timeout=20.0)
    data = resp.json()
    if not resp.is_success or not data.get("ok"):
        raise RuntimeError(f"Telegram API error ({resp.status_code}): {data}")


def load_state(state_path: Path) -> Dict:
    if not state_path.exists():
        return {"seeded": False, "seen_ids": {}, "last_run_utc": None}
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Could not read state file, starting fresh: %s", exc)
        return {"seeded": False, "seen_ids": {}, "last_run_utc": None}


def save_state(state_path: Path, state: Dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    # Keep state compact: sort keys descending and cap at 2000 most recent IDs
    seen: Dict[str, dict] = state.get("seen_ids", {})
    if len(seen) > 2000:
        sorted_keys = sorted(
            seen.keys(), key=lambda k: int(k) if k.isdigit() else 0, reverse=True
        )[:2000]
        state["seen_ids"] = {k: seen[k] for k in sorted_keys}
    state_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


async def run_once(dry_run: bool = False) -> int:
    settings = load_settings()
    token = os.getenv("TELEGRAM_BOT_TOKEN", settings.bot_token).strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", settings.chat_id).strip()

    if not dry_run and (not token or token == "your_bot_token_here" or not chat_id):
        logger.error(
            "Thiếu TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID! "
            "Hãy thêm 2 Secrets này trong GitHub Settings -> Secrets and variables -> Actions."
        )
        return 1

    scraper = DavScraper(verify_ssl=settings.verify_ssl)
    state = load_state(STATE_FILE)
    seen_ids: Dict[str, dict] = state.setdefault("seen_ids", {})
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    logger.info("Fetching %s ...", DAV_HOMEPAGE_URL)
    articles = await scraper.fetch_homepage()
    logger.info("Found %d unique articles on DAV homepage.", len(articles))

    # First run: seed existing articles without spamming
    if not state.get("seeded"):
        kept_list: List[Article] = []
        filtered_cnt = 0
        for art in articles:
            is_filt, reason = evaluate_filter(art.title, settings=settings)
            if is_filt:
                filtered_cnt += 1
                seen_ids[art.article_id] = {
                    "status": "filtered",
                    "reason": reason,
                    "title": art.title[:120],
                    "seen_at": now_iso,
                }
            else:
                art.topic_key = classify_topic(art.title)
                kept_list.append(art)
                seen_ids[art.article_id] = {
                    "status": "seeded",
                    "topic": art.topic_key,
                    "title": art.title[:120],
                    "seen_at": now_iso,
                }

        state["seeded"] = True
        state["last_run_utc"] = now_iso

        if dry_run:
            logger.info("[DRY RUN] Would seed %d pharma + %d filtered articles.", len(kept_list), filtered_cnt)
            return 0

        save_state(STATE_FILE, state)
        logger.info("Seeded initial state: %d pharma, %d filtered.", len(kept_list), filtered_cnt)

        # Send 1 welcome confirmation + newest 1 pharma article as preview
        async with httpx.AsyncClient() as tg_client:
            welcome = (
                "✅ <b>Bot DAV đã chạy tự động 24/7 trên GitHub Actions!</b>\n\n"
                f"• Đã nạp mốc <b>{len(kept_list)}</b> tin Y Dược hiện có trên <code>dav.gov.vn</code> "
                f"(và tự lọc bỏ <b>{filtered_cnt}</b> tin mỹ phẩm/nội bộ).\n"
                "• Từ bây giờ, cứ có công văn/tin thuốc mới lên trang chủ DAV là bot tự gửi vào đây.\n"
                "• Dưới đây là tin Y Dược mới nhất hiện tại để bạn xem thử:"
            )
            await send_telegram_message(tg_client, token, chat_id, welcome)
            if kept_list:
                newest = kept_list[0]
                await scraper.enrich_article(newest)
                newest.topic_key = classify_topic(newest.title, newest.dav_module)
                text, markup = format_alert_payload(newest)
                await send_telegram_message(tg_client, token, chat_id, text, reply_markup=markup)
        return 0

    # Incremental check
    unseen = [art for art in articles if art.article_id not in seen_ids]
    if not unseen:
        logger.info("No new articles found.")
        return 0

    # Oldest first for chronological order
    unseen.reverse()
    candidates: List[Article] = []
    new_filtered = 0

    for art in unseen:
        is_filt, reason = evaluate_filter(art.title, settings=settings)
        if is_filt:
            new_filtered += 1
            seen_ids[art.article_id] = {
                "status": "filtered",
                "reason": reason,
                "title": art.title[:120],
                "seen_at": now_iso,
            }
        else:
            candidates.append(art)

    if candidates:
        await scraper.enrich_articles(candidates)

    sent_count = 0
    async with httpx.AsyncClient() as tg_client:
        for art in candidates:
            is_filt2, reason2 = evaluate_filter(art.title, art.dav_module, settings=settings)
            if is_filt2:
                new_filtered += 1
                seen_ids[art.article_id] = {
                    "status": "filtered",
                    "reason": reason2,
                    "title": art.title[:120],
                    "seen_at": now_iso,
                }
                continue

            art.topic_key = classify_topic(art.title, art.dav_module)
            text, markup = format_alert_payload(art)

            if dry_run:
                logger.info("[DRY RUN] Would send n%s: %s", art.article_id, art.title[:80])
            else:
                await send_telegram_message(tg_client, token, chat_id, text, reply_markup=markup)
                await asyncio.sleep(0.5)

            seen_ids[art.article_id] = {
                "status": "notified",
                "topic": art.topic_key,
                "title": art.title[:120],
                "seen_at": now_iso,
            }
            sent_count += 1

    state["last_run_utc"] = now_iso
    if not dry_run:
        save_state(STATE_FILE, state)

    logger.info("Run complete: notified=%d, filtered=%d.", sent_count, new_filtered)
    return 0


def main() -> None:
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dry_run = "--dry-run" in sys.argv
    sys.exit(asyncio.run(run_once(dry_run=dry_run)))


if __name__ == "__main__":
    main()

import asyncio
import hashlib
import logging
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

from .config import DAV_BASE_URL, DAV_HOMEPAGE_URL
from .models import Article, Attachment

logger = logging.getLogger(__name__)

ARTICLE_ID_RE = re.compile(r"-n(\d+)\.html$", re.IGNORECASE)
ATTACHMENT_EXT_RE = re.compile(
    r"\.(pdf|doc|docx|xls|xlsx|zip|rar|7z)(\?.*)?$", re.IGNORECASE
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}


def normalize_url(raw_url: str, base_url: str = DAV_BASE_URL) -> str:
    full = urljoin(base_url + "/", raw_url.strip())
    parts = urlsplit(full)
    safe_path = quote(parts.path, safe="/:@-._~!$&'()*+,;=%")
    return urlunsplit((parts.scheme, parts.netloc, safe_path, parts.query, parts.fragment))


def extract_article_id(url: str, title: str) -> str:
    m = ARTICLE_ID_RE.search(url.split("?")[0])
    if m:
        return m.group(1)
    digest = hashlib.sha256(f"{url}|{title}".encode("utf-8")).hexdigest()
    return f"h_{digest[:16]}"


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


class DavScraper:
    def __init__(
        self,
        verify_ssl: bool = True,
        timeout: float = 25.0,
        max_retries: int = 3,
        max_concurrency: int = 3,
    ) -> None:
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self.max_retries = max_retries
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def _fetch_html(self, client: httpx.AsyncClient, url: str) -> str:
        last_exc: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                async with self._semaphore:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    resp.encoding = resp.encoding or "utf-8"
                    return resp.text
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Fetch attempt %d/%d failed for %s: %s",
                    attempt,
                    self.max_retries,
                    url,
                    exc,
                )
                if attempt < self.max_retries:
                    await asyncio.sleep(1.5 * attempt)
        raise RuntimeError(f"Failed to fetch {url} after {self.max_retries} attempts: {last_exc}")

    def parse_homepage_html(self, html: str) -> List[Article]:
        """
        Extract all unique articles from https://dav.gov.vn/ homepage,
        deduplicated globally by numeric article_id (-nXXXX.html),
        preferring the full untruncated `title` attribute.
        """
        soup = BeautifulSoup(html, "html.parser")
        by_id: Dict[str, Article] = {}

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not ARTICLE_ID_RE.search(href.split("?")[0]):
                continue

            full_url = normalize_url(href, DAV_BASE_URL)
            attr_title = clean_text(a.get("title", ""))
            text_title = clean_text(a.get_text(" ", strip=True))
            # Prefer title attribute when link text is truncated with "..." or shorter
            if attr_title and (len(attr_title) >= len(text_title) or text_title.endswith("...")):
                title = attr_title
            else:
                title = text_title or attr_title

            if not title or title.lower() in {"xem thêm", "chi tiết", "đọc tiếp"}:
                continue

            article_id = extract_article_id(full_url, title)
            existing = by_id.get(article_id)
            if existing is None or len(title) > len(existing.title):
                by_id[article_id] = Article(
                    article_id=article_id,
                    title=title,
                    url=full_url,
                )

        # Sort newest first by numeric DAV article ID
        def _sort_key(art: Article) -> int:
            return int(art.article_id) if art.article_id.isdigit() else 0

        return sorted(by_id.values(), key=_sort_key, reverse=True)

    def parse_detail_html(self, html: str) -> Tuple[str, str, str, str, List[Attachment]]:
        """
        Parse article detail page.
        Returns (full_title, dav_module, published_date, summary, attachments).
        """
        soup = BeautifulSoup(html, "html.parser")
        detail = soup.select_one("div.news_detail") or soup

        # Official DAV category name
        mod_el = detail.select_one("h2.title-module")
        dav_module = clean_text(mod_el.get_text(" ", strip=True)) if mod_el else ""

        # Full untruncated H1 title
        h1_el = detail.select_one("h1.news-title") or detail.select_one("h1")
        full_title = clean_text(h1_el.get_text(" ", strip=True)) if h1_el else ""

        # Published date (extract DD/MM/YYYY cleanly without share widget noise)
        published_date = ""
        time_el = detail.select_one("time")
        if time_el:
            m_dt = re.search(r"\b(\d{1,2}/\d{1,2}/\d{4})\b", time_el.get_text(" ", strip=True))
            if m_dt:
                published_date = m_dt.group(1)

        desc = detail.select_one("div.description")
        if not desc:
            return full_title, dav_module, published_date, "", []

        attachments: List[Attachment] = []
        seen_urls = set()
        for a in desc.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith(("javascript:", "mailto:", "#")):
                continue
            full_url = normalize_url(href, DAV_BASE_URL)
            if full_url in seen_urls:
                continue
            if ATTACHMENT_EXT_RE.search(full_url) or "/upload_images/files/" in full_url.lower():
                seen_urls.add(full_url)
                label = clean_text(a.get_text(" ", strip=True)) or "File đính kèm"
                attachments.append(Attachment(label=label, url=full_url))

        paragraphs: List[str] = []
        for p in desc.find_all(["p", "li", "div"], recursive=True):
            if p.find(["p", "div"]):
                continue
            text = clean_text(p.get_text(" ", strip=True))
            if not text:
                continue
            if text.lower() in {"file đính kèm", "tải về", "tệp đính kèm"}:
                continue
            if text not in paragraphs:
                paragraphs.append(text)

        summary = "\n".join(paragraphs).strip()
        if not summary:
            summary = clean_text(desc.get_text(" ", strip=True))
        if len(summary) > 600:
            summary = summary[:597].rstrip() + "..."

        return full_title, dav_module, published_date, summary, attachments

    async def fetch_homepage(self) -> List[Article]:
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            timeout=self.timeout,
            follow_redirects=True,
            verify=self.verify_ssl,
        ) as client:
            html = await self._fetch_html(client, DAV_HOMEPAGE_URL)
            return self.parse_homepage_html(html)

    async def enrich_article(
        self, article: Article, client: Optional[httpx.AsyncClient] = None
    ) -> Article:
        close_client = False
        if client is None:
            client = httpx.AsyncClient(
                headers=DEFAULT_HEADERS,
                timeout=self.timeout,
                follow_redirects=True,
                verify=self.verify_ssl,
            )
            close_client = True

        try:
            html = await self._fetch_html(client, article.url)
            full_title, dav_module, published_date, summary, attachments = self.parse_detail_html(html)
            if full_title:
                article.title = full_title
            if dav_module:
                article.dav_module = dav_module
            if published_date:
                article.published_date = published_date
            article.summary = summary
            article.attachments = attachments
        except Exception as exc:
            logger.warning("Could not fetch detail for %s: %s", article.url, exc)
        finally:
            if close_client:
                await client.aclose()
        return article

    async def enrich_articles(self, articles: List[Article]) -> List[Article]:
        if not articles:
            return []
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            timeout=self.timeout,
            follow_redirects=True,
            verify=self.verify_ssl,
        ) as client:
            tasks = [self.enrich_article(article, client=client) for article in articles]
            await asyncio.gather(*tasks)
        return articles

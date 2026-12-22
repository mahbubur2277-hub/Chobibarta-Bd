import hashlib
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

# ChobiBarta BD - collected news archive.
# Collection records remain separate from editorial drafts and publication.
FEEDS = {
    "BBC News বাংলা": {
        "url": "https://feeds.bbci.co.uk/bengali/rss.xml",
        "language": "Bangla",
    },
    "Dhaka Tribune": {
        "url": "https://www.dhakatribune.com/feeds/home",
        "language": "English",
    },
    "bdnews24.com English": {
        "url": "https://prod-qt-images.s3.amazonaws.com/production/bdnews24-english/feed.xml",
        "language": "English",
    },
    "Prothom Alo": {
        "url": "https://www.prothomalo.com/feed/",
        "language": "Bangla",
    },
    "Daily Amardesh": {
        "url": "https://www.dailyamardesh.com/feed",
        "language": "Bangla",
    },
}

OUTPUT_DIR = Path("news-archive/items")
INDEX_FILE = Path("news-archive/index.json")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "Mozilla/5.0 (compatible; ChobiBartaBD-NewsReader/6.0)"
MAX_ITEMS_PER_FEED = 30
RETENTION_DAYS = 7
REQUEST_TIMEOUT = 25
PAUSE_BETWEEN_REQUESTS = 0.15

now = datetime.now(timezone.utc)
collection_timestamp = now.isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_date(value):
    if not value:
        return None
    value = str(value).strip()
    try:
        dt = parsedate_to_datetime(value)
    except (ValueError, TypeError, OverflowError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, TypeError, OverflowError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iso_date(value):
    dt = parse_date(value)
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z") if dt else ""


def clean_text(value):
    value = html.unescape(value or "")
    value = re.sub(r"<script\b[^>]*>.*?</script>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()


def child_text(element, names):
    wanted = {name.lower() for name in names}
    for node in element.iter():
        if node is element:
            continue
        if local_name(node.tag) in wanted:
            text = "".join(node.itertext()).strip()
            if text:
                return text
    return ""


def read_entry(entry):
    title = child_text(entry, ["title"])
    description = child_text(
        entry, ["encoded", "description", "summary", "content"]
    )
    published = child_text(
        entry, ["pubdate", "published", "updated", "date"]
    )

    link = ""
    for node in entry.iter():
        if local_name(node.tag) == "link":
            href = node.attrib.get("href", "").strip()
            rel = node.attrib.get("rel", "alternate").lower()
            text = (node.text or "").strip()

            if href and rel in ("alternate", ""):
                link = href
                break
            if text and not link:
                link = text

    return (
        clean_text(title),
        link,
        clean_text(description),
        iso_date(published),
    )


def fetch_article_description(url):
    """Use public page metadata as a fallback when RSS has no useful summary."""
    try:
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            content_type = response.headers.get("Content-Type", "")
            if "html" not in content_type.lower():
                return ""

            raw = response.read(700_000).decode(
                response.headers.get_content_charset() or "utf-8",
                errors="replace",
            )

        # Prefer description metadata; do not copy the publisher's full article.
        patterns = [
            r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\'](.*?)["\']',
            r'<meta[^>]+content=["\'](.*?)["\'][^>]+(?:name|property)=["\'](?:description|og:description)["\']',
        ]

        for pattern in patterns:
            match = re.search(pattern, raw, flags=re.I | re.S)
            if match:
                result = clean_text(match.group(1))
                if result:
                    return result[:1800]

    except Exception as exc:
        print(f"Article metadata unavailable: {url} ({exc})")

    return ""


def article_filename(link):
    digest = hashlib.sha256(link.strip().encode("utf-8")).hexdigest()[:20]
    return f"{digest}.json"


def valid_http_url(url):
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def cleanup_expired_news():
    cutoff = now - timedelta(days=RETENTION_DAYS)
    deleted = 0

    for filepath in OUTPUT_DIR.glob("*.json"):
        try:
            data = json.loads(filepath.read_text(encoding="utf-8"))
            collected = parse_date(data.get("collected_at", ""))

            # Keep records with missing dates rather than risk deleting them.
            if collected and collected <= cutoff:
                filepath.unlink()
                deleted += 1
                print(f"Expired collected news deleted: {filepath.name}")

        except Exception as exc:
            print(f"Could not safely check {filepath.name}: {exc}")

    print(f"Expired records deleted: {deleted}")


def create_news_item(source, language, title, link, summary, published):
    # The common "title" field is important for CMS list previews.
    summary = (summary or "").strip()

    return {
        "title": title,
        "language": language,
        "title_en": title if language == "English" else "",
        "title_bn": title if language == "Bangla" else "",
        "summary": summary,
        "summary_en": summary if language == "English" else "",
        "summary_bn": summary if language == "Bangla" else "",
        "source": source,
        "source_url": link,
        "date": published or "",
        "collected_at": collection_timestamp,
        "category": "Miscellaneous",
        "status": "collected",
        "approved": False,
    }


def save_collected_news(item):
    filepath = OUTPUT_DIR / article_filename(item["source_url"])

    if filepath.exists():
        print(f"Duplicate skipped: {filepath.name}")
        return False

    filepath.write_text(
        json.dumps(item, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"Collected [{item['language']}] {item['title']} | "
        f"{item['source']} | {item['collected_at']}"
    )

    return True


def is_recent(published):
    if not published:
        return True

    dt = parse_date(published)
    return dt is None or dt >= now - timedelta(days=RETENTION_DAYS)


def collect_feed(source, settings):
    feed_url = settings["url"]
    language = settings["language"]
    saved = 0

    try:
        request = Request(
            feed_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
            },
        )

        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            root = ET.fromstring(response.read())

        entries = [
            node for node in root.iter()
            if local_name(node.tag) in ("item", "entry")
        ]

        print(f"{source}: {len(entries)} feed entries found")

        for entry in entries[:MAX_ITEMS_PER_FEED]:
            title, link, summary, published = read_entry(entry)

            if not title or not link:
                print(f"Skipped item with missing headline or link ({source})")
                continue

            link = urljoin(feed_url, link.strip())

            if not valid_http_url(link) or not is_recent(published):
                continue

            if (OUTPUT_DIR / article_filename(link)).exists():
                continue

            if len(summary) < 80:
                fallback = fetch_article_description(link)
                if len(fallback) > len(summary):
                    summary = fallback

            item = create_news_item(
                source, language, title, link, summary, published
            )

            if save_collected_news(item):
                saved += 1

            time.sleep(PAUSE_BETWEEN_REQUESTS)

    except Exception as exc:
        print(f"Feed error ({source}): {exc}")

    print(f"{source}: {saved} new records saved")
    return saved


def rebuild_index():
    records = []

    for filepath in OUTPUT_DIR.glob("*.json"):
        try:
            item = json.loads(filepath.read_text(encoding="utf-8"))

            headline = (
                item.get("title")
                or item.get("title_bn")
                or item.get("title_en")
            )

            link = item.get("source_url", "")

            if not headline or not valid_http_url(link):
                print(f"Excluded invalid record from index: {filepath.name}")
                continue

            records.append({
                "file": filepath.name,
                "title": headline,
                "language": item.get("language", ""),
                "source": item.get("source", ""),
                "source_url": link,
                "date": item.get("date", ""),
                "collected_at": item.get("collected_at", ""),
            })

        except Exception as exc:
            print(
                f"Invalid JSON excluded from index "
                f"({filepath.name}): {exc}"
            )

    records.sort(
        key=lambda row: (
            parse_date(row.get("collected_at", ""))
            or datetime.min.replace(tzinfo=timezone.utc)
        ),
        reverse=True,
    )

    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)

    INDEX_FILE.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"Collection index rebuilt: {len(records)} valid records, newest first"
    )


def main():
    print("=" * 60)
    print("CHOBIBARTA BD - DAILY NEWS COLLECTION")
    print(f"Collection time: {collection_timestamp}")
    print("Storage: news-archive/items/")
    print("Language: preserved from configured source")
    print("Editorial publication: disabled")
    print("=" * 60)

    cleanup_expired_news()

    total = 0

    for source, settings in FEEDS.items():
        print(f"\nCollecting: {source} ({settings['language']})")
        total += collect_feed(source, settings)

    rebuild_index()

    print("\n" + "=" * 60)
    print(f"New collected records: {total}")
    print("All collected records remain separate from editorial drafts.")
    print("No automatic publication.")
    print(f"Seven-day retention enabled: {RETENTION_DAYS} days.")
    print("=" * 60)


if __name__ == "__main__":
    main()

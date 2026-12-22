
import json
import hashlib
import html
import re
import time
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


# ============================================================
# CHOBIBARTA BD - DAILY NEWS COLLECTOR
# Collected news is separate from editorial drafts.
# ============================================================

FEEDS = {
    "BBC News বাংলা": {
        "url": "https://feeds.bbci.co.uk/bengali/rss.xml",
        "language": "Bangla"
    },
    "Dhaka Tribune": {
        "url": "https://www.dhakatribune.com/feeds/home",
        "language": "English"
    },
    "bdnews24.com English": {
        "url": "https://prod-qt-images.s3.amazonaws.com/production/bdnews24-english/feed.xml",
        "language": "English"
    },
    "Prothom Alo": {
        "url": "https://www.prothomalo.com/feed/",
        "language": "Bangla"
    },
    "Daily Amardesh": {
        "url": "https://www.dailyamardesh.com/feed",
        "language": "Bangla"
    }
}

OUTPUT_DIR = Path("news-archive/items")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = (
    "Mozilla/5.0 (compatible; "
    "ChobiBartaBD-NewsReader/5.0)"
)

MAX_ITEMS_PER_FEED = 30
RETENTION_DAYS = 7
REQUEST_TIMEOUT = 30

now = datetime.now(timezone.utc)
collection_timestamp = now.isoformat()


# ============================================================
# DATE FUNCTIONS
# ============================================================

def parse_date(value):

    if not value:
        return None

    try:
        dt = parsedate_to_datetime(value)

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt.astimezone(timezone.utc)

    except (ValueError, TypeError, OverflowError):

        try:
            dt = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)

            return dt.astimezone(timezone.utc)

        except (ValueError, TypeError):
            return None


def iso_date(value):

    dt = parse_date(value)

    return dt.isoformat() if dt else ""


# ============================================================
# TEXT FUNCTIONS
# ============================================================

def clean_text(value):

    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)

    return re.sub(r"\s+", " ", value).strip()


def has_bengali(text):

    return any(
        "\u0980" <= char <= "\u09FF"
        for char in (text or "")
    )


# ============================================================
# RSS / ATOM FUNCTIONS
# ============================================================

def get_text(element, names):

    for name in names:

        node = element.find(name)

        if node is not None and node.text:
            return node.text.strip()

    return ""


def get_entries(root):

    entries = root.findall(".//item")

    if entries:
        return entries

    return root.findall(
        ".//{http://www.w3.org/2005/Atom}entry"
    )


def read_entry(entry):

    title = get_text(
        entry,
        [
            "title",
            "{http://www.w3.org/2005/Atom}title"
        ]
    )

    link = get_text(entry, ["link"])

    if not link:

        atom_link = entry.find(
            "{http://www.w3.org/2005/Atom}link"
        )

        if atom_link is not None:
            link = atom_link.attrib.get("href", "")

    description = get_text(
        entry,
        [
            "description",
            "summary",
            "{http://www.w3.org/2005/Atom}summary",
            "{http://www.w3.org/2005/Atom}content"
        ]
    )

    published = get_text(
        entry,
        [
            "pubDate",
            "published",
            "updated",
            "{http://www.w3.org/2005/Atom}published",
            "{http://www.w3.org/2005/Atom}updated"
        ]
    )

    return (
        clean_text(title),
        link.strip(),
        clean_text(description),
        iso_date(published)
    )


# ============================================================
# SEVEN-DAY CLEANUP
# All collected items expire, selected or unselected.
# Editorial and published files are outside this folder.
# ============================================================

def cleanup_expired_news():

    cutoff = now - timedelta(days=RETENTION_DAYS)
    deleted = 0

    for filepath in OUTPUT_DIR.glob("*.json"):

        try:

            data = json.loads(
                filepath.read_text(encoding="utf-8")
            )

            collected = parse_date(
                data.get("collected_at", "")
            )

            # Keep records with missing or invalid dates.
            if not collected:
                print(f"Kept: missing collection date: {filepath.name}")
                continue

            if collected <= cutoff:

                filepath.unlink()
                deleted += 1

                print(f"Expired collected news: {filepath.name}")

        except Exception as exc:

            print(
                f"Could not safely remove {filepath.name}: {exc}"
            )

    print(f"Expired records deleted: {deleted}")


# ============================================================
# DUPLICATE PROTECTION
# ============================================================

def article_filename(link):

    digest = hashlib.sha256(
        link.strip().encode("utf-8")
    ).hexdigest()[:20]

    return f"{digest}.json"


def already_collected(link):

    target = article_filename(link)

    return (OUTPUT_DIR / target).exists()


# ============================================================
# CREATE COLLECTION RECORD
# ============================================================

def create_news_item(
    source,
    language,
    title,
    link,
    summary,
    published
):

    # Do not translate or change original source language.
    title_bn = title if language == "Bangla" else ""
    title_en = title if language == "English" else ""

    summary_bn = summary if language == "Bangla" else ""
    summary_en = summary if language == "English" else ""

    return {

        "language": language,

        "title_en": title_en,
        "title_bn": title_bn,

        "summary_en": summary_en,
        "summary_bn": summary_bn,

        "source": source,
        "source_url": link,

        "date": published,

        "collected_at": collection_timestamp,

        "category": "Miscellaneous"

    }


# ============================================================
# SAVE COLLECTION RECORD
# ============================================================

def save_collected_news(item):

    filename = article_filename(
        item["source_url"]
    )

    filepath = OUTPUT_DIR / filename

    if filepath.exists():

        print(f"Duplicate skipped: {filename}")
        return False

    filepath.write_text(
        json.dumps(
            item,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    print(
        f"Collected: {item['title_bn'] or item['title_en']}"
    )

    return True


# ============================================================
# FEED COLLECTION
# ============================================================

def is_recent(published):

    if not published:
        return True

    dt = parse_date(published)

    if not dt:
        return True

    return dt >= now - timedelta(days=RETENTION_DAYS)


def collect_feed(source, settings):

    url = settings["url"]
    language = settings["language"]

    saved = 0

    try:

        request = Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": (
                    "application/rss+xml, "
                    "application/atom+xml, "
                    "application/xml, text/xml, */*"
                )
            }
        )

        with urlopen(
            request,
            timeout=REQUEST_TIMEOUT
        ) as response:

            root = ET.fromstring(response.read())

        entries = get_entries(root)

        print(
            f"{source}: {len(entries)} feed entries found"
        )

        for entry in entries[:MAX_ITEMS_PER_FEED]:

            title, link, summary, published = read_entry(entry)

            if not title or not link:
                continue

            link = urljoin(url, link)

            if not link.startswith(("http://", "https://")):
                continue

            if not is_recent(published):
                continue

            if already_collected(link):
                continue

            item = create_news_item(
                source,
                language,
                title,
                link,
                summary,
                published
            )

            if save_collected_news(item):
                saved += 1

            time.sleep(0.1)

    except Exception as exc:

        print(f"Feed error ({source}): {exc}")

    return saved


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 55)
    print("CHOBIBARTA BD - DAILY NEWS COLLECTION")
    print(f"Collection time: {collection_timestamp}")
    print("Storage: news-archive/items/")
    print("Language preservation: ENABLED")
    print("Editorial publication: DISABLED")
    print("=" * 55)

    # Remove expired collection records first.
    cleanup_expired_news()

    total = 0

    for source, settings in FEEDS.items():

        print(f"\nCollecting: {source}")

        total += collect_feed(source, settings)

    print("\n" + "=" * 55)
    print(f"New collected records: {total}")
    print("All collected news remains in the archive.")
    print("No editorial drafts created.")
    print("No automatic publication.")
    print("Seven-day retention enabled.")
    print("=" * 55)


if __name__ == "__main__":
    main()

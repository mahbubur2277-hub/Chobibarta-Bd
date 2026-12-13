import json
import hashlib
import re
import html
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


# ChobiBarta BD news sources.
# Original language is preserved. No automatic translation.
FEEDS = {
    "BBC News বাংলা":
        "https://feeds.bbci.co.uk/bengali/rss.xml",

    "Dhaka Tribune":
        "https://www.dhakatribune.com/feeds/home",

    "bdnews24.com English":
        "https://prod-qt-images.s3.amazonaws.com/production/bdnews24-english/feed.xml",

    "Prothom Alo":
        "https://www.prothomalo.com/feed/",

    "Daily Amardesh":
        "https://www.dailyamardesh.com/feed",
}


OUTPUT_DIR = Path("review")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = (
    "Mozilla/5.0 (compatible; "
    "ChobiBartaBD-NewsReader/4.0)"
)

MAX_ITEMS_PER_FEED = 30
MAX_AGE_DAYS = 7

# One consistent collection timestamp for this run.
now = datetime.now(timezone.utc)
collection_timestamp = now.isoformat()
collection_date = now.strftime("%Y-%m-%d")


def iso_date(value):
    """Convert publication dates into ISO UTC format."""

    if not value:
        return ""

    try:
        dt = parsedate_to_datetime(value)

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt.astimezone(timezone.utc).isoformat()

    except (ValueError, TypeError, OverflowError):

        try:
            dt = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)

            return dt.astimezone(timezone.utc).isoformat()

        except (ValueError, TypeError):
            return ""


def has_bengali(text):
    return any(
        "\u0980" <= char <= "\u09FF"
        for char in (text or "")
    )


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def get_text(element, *names):

    for name in names:
        node = element.find(name)

        if node is not None and node.text:
            return node.text.strip()

    return ""


def get_entries(root):

    # RSS
    entries = root.findall(".//item")

    if entries:
        return entries

    # Atom
    return root.findall(
        ".//{http://www.w3.org/2005/Atom}entry"
    )


def read_entry(entry):

    title = get_text(
        entry,
        "title",
        "{http://www.w3.org/2005/Atom}title"
    )

    link = get_text(entry, "link")

    if not link:
        atom_link = entry.find(
            "{http://www.w3.org/2005/Atom}link"
        )

        if atom_link is not None:
            link = atom_link.attrib.get("href", "")

    description = get_text(
        entry,
        "description",
        "summary",
        "{http://www.w3.org/2005/Atom}summary"
    )

    published = get_text(
        entry,
        "pubDate",
        "published",
        "updated",
        "{http://www.w3.org/2005/Atom}published",
        "{http://www.w3.org/2005/Atom}updated"
    )

    return (
        clean_text(title),
        link.strip(),
        clean_text(description),
        iso_date(published)
    )


def create_news_item(
    source,
    title,
    link,
    summary,
    published
):

    language = (
        "Bangla"
        if has_bengali(title)
        else "English"
    )

    # Preserve the original language.
    title_en = title if language == "English" else ""
    title_bn = title if language == "Bangla" else ""

    summary_en = summary if language == "English" else ""
    summary_bn = summary if language == "Bangla" else ""

    return {
        "language": language,

        "title_en": title_en,
        "title_bn": title_bn,

        "summary_en": summary_en,
        "summary_bn": summary_bn,

        "category": "Miscellaneous",
        "main_news": False,

        "source": source,
        "source_url": link,

        # Original publication date from the source.
        "date": published or "",

        # Collection timestamp: used for date-wise identification.
        "draft_created_at": collection_timestamp,

        # Also saved because the daily workflow uses collected_at
        # to calculate the seven-day expiry period.
        "collected_at": collection_timestamp,

        "image": "",
        "image_caption": "",

        # Every collected item remains unpublished.
        "approved": False,
        "status": "needs_review"
    }


def save_draft(item):

    url_hash = hashlib.sha256(
        item["source_url"].encode("utf-8")
    ).hexdigest()[:12]

    # Filename uses collection date, not publication date.
    filename = f"{collection_date}-{url_hash}.json"

    filepath = OUTPUT_DIR / filename

    if filepath.exists():
        print(f"Already collected: {filename}")
        return False

    filepath.write_text(
        json.dumps(
            item,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print(
        f"Draft saved: {filename} "
        f"({item['language']}) "
        f"(collected {collection_date})"
    )

    return True


def is_recent(published):

    if not published:
        return True

    try:
        dt = datetime.fromisoformat(
            published.replace("Z", "+00:00")
        )

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt >= now - timedelta(days=MAX_AGE_DAYS)

    except (ValueError, TypeError):
        return True


def collect_feed(source, url):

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

        with urlopen(request, timeout=30) as response:
            root = ET.fromstring(response.read())

        entries = get_entries(root)

        print(f"Feed entries found: {len(entries)}")

        for entry in entries[:MAX_ITEMS_PER_FEED]:

            title, link, summary, published = read_entry(entry)

            if not title or not link:
                continue

            link = urljoin(url, link)

            if not is_recent(published):
                print(f"Skipped old article: {title}")
                continue

            if not published:
                print(
                    "Notice: publication date unavailable; "
                    f"keeping article: {title}"
                )

            item = create_news_item(
                source,
                title,
                link,
                summary,
                published
            )

            if save_draft(item):
                saved += 1

    except Exception as exc:
        print(f"Feed error ({source}): {exc}")

    return saved


def main():

    total = 0

    print("ChobiBarta BD Daily News Collection")
    print(f"Collection date: {collection_date}")
    print("Language preservation: ENABLED")
    print("Automatic translation: DISABLED")
    print("--------------------------------")

    for source, url in FEEDS.items():

        print(f"\nCollecting: {source}")

        total += collect_feed(source, url)

    print("\n--------------------------------")
    print(f"New drafts saved: {total}")
    print("Collection date saved in every draft.")
    print("All drafts remain unpublished.")
    print("Bangla remains Bangla.")
    print("English remains English.")
    print("Manual editorial approval required.")
    print("--------------------------------")


if __name__ == "__main__":
    main()

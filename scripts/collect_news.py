import json
import hashlib
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


# ChobiBarta BD RSS sources.
# Language is detected from the original headline.
FEEDS = {
    "BBC News বাংলা": "https://feeds.bbci.co.uk/bengali/rss.xml",
    "Dhaka Tribune": "https://www.dhakatribune.com/articles/rss/home",
    "bdnews24.com": "https://bdnews24.com/?getXmlFeed=true&widgetId=1150&widgetName=rssfeed",
}

OUTPUT_DIR = Path("review")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "ChobiBartaBD-NewsReader/2.0"
MAX_ITEMS_PER_FEED = 30

now = datetime.now(timezone.utc)


def iso_date(value):
    """Convert RSS publication dates into ISO UTC dates."""
    if not value:
        return None

    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except (ValueError, TypeError):
            return None


def has_bengali(text):
    return any("\u0980" <= char <= "\u09FF" for char in (text or ""))


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()


def get_text(element, *names):
    for name in names:
        node = element.find(name)
        if node is not None and node.text:
            return node.text.strip()
    return ""


def get_entries(root):
    # RSS format
    entries = root.findall(".//item")

    if entries:
        return entries

    # Atom format
    return root.findall(".//{http://www.w3.org/2005/Atom}entry")


def read_entry(entry):
    title = get_text(entry, "title",
                     "{http://www.w3.org/2005/Atom}title")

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


def create_news_item(source, title, link, summary, published):
    language = "Bangla" if has_bengali(title) else "English"

    # Keep original language. Never translate.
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

        # Original publisher's publication date
        "date": published,

        # Date ChobiBarta BD collected the draft
        "draft_created_at": now.isoformat(),

        "image": "",
        "image_caption": "",

        "approved": False,
        "status": "needs_review"
    }


def save_draft(item):
    # Stable filename prevents duplicate collection on reruns.
    url_hash = hashlib.sha256(
        item["source_url"].encode("utf-8")
    ).hexdigest()[:12]

    published_day = item["date"][:10]

    filename = f"{published_day}-{url_hash}.json"
    filepath = OUTPUT_DIR / filename

    if filepath.exists():
        print(f"Already collected: {filename}")
        return False

    filepath.write_text(
        json.dumps(item, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(
        f"Draft saved: {filename} "
        f"({item['language']})"
    )
    return True


def collect_feed(source, url):
    saved = 0

    try:
        request = Request(
            url,
            headers={"User-Agent": USER_AGENT}
        )

        with urlopen(request, timeout=30) as response:
            root = ET.fromstring(response.read())

        entries = get_entries(root)

        for entry in entries[:MAX_ITEMS_PER_FEED]:
            title, link, summary, published = read_entry(entry)

            if not title or not link:
                continue

            if not published:
                print(
                    f"Skipped: missing original publication date: {link}"
                )
                continue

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

    for source, url in FEEDS.items():
        print(f"\nCollecting: {source}")
        total += collect_feed(source, url)

    print("\n--------------------------------")
    print(f"New drafts saved: {total}")
    print("All drafts remain unpublished.")
    print("No translation performed.")
    print("Manual editorial approval required.")
    print("--------------------------------")


if __name__ == "__main__":
    main()

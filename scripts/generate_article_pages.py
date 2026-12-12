import html
import json
import re
from pathlib import Path
from urllib.parse import quote, urlparse, parse_qs

# ============================================================
# CHOBIBARTA BD - INDIVIDUAL PAGE GENERATOR
# Only approved content is eligible for public pages.
# ============================================================

BASE_URL = "https://chobibartabd.online"

SOURCES = {
    "news": {
        "file": Path("headline-news/index.json"),
        "output": Path("news"),
    },
    "editorial": {
        "file": Path("editorial/index.json"),
        "output": Path("editorial/articles"),
    },
    "hot": {
        "file": Path("hot-of-the-day/index.json"),
        "output": Path("hot-of-the-day/articles"),
    },
    "video": {
        "file": Path("video-clips/index.json"),
        "output": Path("video-clips/articles"),
    },
}


def safe_text(value):
    return html.escape(str(value or "").strip(), quote=True)


def safe_url(value):
    value = str(value or "").strip()
    if value.startswith(("https://", "http://")):
        return value
    return ""


def image_url(value):
    value = str(value or "").strip()

    if not value:
        return ""

    if value.startswith(("https://", "http://")):
        return value

    if not value.startswith("/"):
        value = "/" + value

    return BASE_URL + quote(value, safe="/:@!$&'()*+,;=-._~")


def make_slug(title, date, index, prefix):
    title = str(title or "").strip().lower()

    slug = re.sub(r"[^a-z0-9]+", "-", title).strip("-")

    if not slug:
        date_part = re.sub(r"[^0-9]", "", str(date or ""))
        slug = f"{prefix}-{date_part}" if date_part else f"{prefix}-{index}"

    return slug[:90].strip("-") or f"{prefix}-{index}"


def load_json(path):
    if not path.exists():
        print(f"Skipping missing file: {path}")
        return None

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise SystemExit(f"ERROR reading {path}: {exc}")


def approved_records(data, collection):
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        records = data.get(collection, [])
    else:
        return []

    if not isinstance(records, list):
        raise SystemExit(f"ERROR: Invalid records in {collection}.")

    return [
        item for item in records
        if isinstance(item, dict) and item.get("approved") is True
    ]


def youtube_embed_url(value):
    value = safe_url(value)
    if not value:
        return ""

    parsed = urlparse(value)
    video_id = ""

    if parsed.hostname in ("youtu.be", "www.youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]

    elif parsed.hostname and (
        parsed.hostname.endswith("youtube.com")
        or parsed.hostname.endswith("youtube-nocookie.com")
    ):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif parsed.path.startswith(("/shorts/", "/embed/")):
            parts = parsed.path.strip("/").split("/")
            if len(parts) > 1:
                video_id = parts[1]

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id or ""):
        return ""

    return f"https://www.youtube-nocookie.com/embed/{video_id}"


def make_page(
    title,
    description,
    page_url,
    content_html,
    page_type="article",
    preview_image="",
    author="",
    enable_translate=False,
    enable_copy=True,
):
    page_title = safe_text(title)
    page_description = safe_text(description)
    canonical = safe_text(page_url)
    image = safe_text(preview_image)
    author_html = ""

    if author:
        author_html = f'<p class="author">{safe_text(author)}</p>'

    translate_controls = ""
    if enable_translate:
        translate_controls = """
        <button class="action-button" id="translateButton" type="button" onclick="translateArticle()">Translate</button>
        <button class="action-button secondary" id="originalButton" type="button" onclick="showOriginal()" hidden>Show Original</button>
        <span class="action-status" id="translateStatus" aria-live="polite"></span>
        """

    copy_controls = ""
    if enable_copy:
        copy_controls = """
        <button class="action-button" type="button" onclick="copyPageLink()">Copy Link</button>
        <span class="action-status" id="copyStatus" aria-live="polite"></span>
        """

    image_meta = ""
    if image:
        image_meta = f"""
<meta property="og:image" content="{image}">
<meta name="twitter:image" content="{image}">
"""

    return f"""<!doctype html>
<html lang="bn">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">

<title>{page_title} | ছবি বার্তা</title>
<meta name="description" content="{page_description}">
<link rel="canonical" href="{canonical}">

<meta property="og:type" content="{safe_text(page_type)}">
<meta property="og:site_name" content="ছবি বার্তা">
<meta property="og:title" content="{page_title}">
<meta property="og:description" content="{page_description}">
<meta property="og:url" content="{canonical}">
{image_meta}

<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{page_title}">
<meta name="twitter:description" content="{page_description}">

<style>
* {{
    box-sizing: border-box;
}}
body {{
    margin: 0;
    background: #f4f6f8;
    color: #222;
    font-family: Arial, "Noto Sans Bengali", sans-serif;
    line-height: 1.85;
}}
.site-header {{
    background: #a71920;
    color: white;
    padding: 16px 20px;
    border-bottom: 4px solid #e4b23c;
}}
.header-inner {{
    max-width: 1000px;
    margin: auto;
}}
.site-name {{
    margin: 0;
    font-size: 28px;
    font-weight: bold;
}}
.site-name a {{
    color: white;
    text-decoration: none;
}}
.site-subtitle {{
    margin: 2px 0 0;
    font-size: 14px;
}}
.container {{
    max-width: 900px;
    margin: 28px auto;
    padding: 0 16px;
}}
.article {{
    background: white;
    padding: 28px;
    border: 1px solid #e3e6e8;
    border-radius: 8px;
    box-shadow: 0 2px 10px rgba(0,0,0,.05);
}}
h1 {{
    margin: 0 0 16px;
    color: #20252a;
    font-size: clamp(25px, 4vw, 36px);
    line-height: 1.55;
}}
.author {{
    color: #666;
    font-size: 15px;
}}
.hero {{
    display: block;
    width: 100%;
    height: auto;
    max-height: 560px;
    object-fit: contain;
    margin: 20px auto;
    border-radius: 6px;
}}
.content {{
    font-size: 19px;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}}
.gallery {{
    display: grid;
    grid-template-columns: 1fr;
    gap: 18px;
    margin: 20px 0;
}}
.gallery img {{
    display: block;
    width: 100%;
    height: auto;
    max-height: 600px;
    object-fit: contain;
    border-radius: 6px;
}}
.video-frame {{
    position: relative;
    width: 100%;
    aspect-ratio: 9 / 16;
    max-width: 430px;
    margin: 24px auto;
    background: #111;
}}
.video-frame iframe {{
    width: 100%;
    height: 100%;
    border: 0;
}}
.source {{
    margin-top: 28px;
    padding-top: 14px;
    border-top: 1px solid #ddd;
    color: #555;
}}
.source a {{
    color: #a71920;
    text-decoration: none;
}}
.action-area {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    margin-top: 26px;
    padding-top: 18px;
    border-top: 1px solid #ddd;
}}
.action-button {{
    background: #a71920;
    color: white;
    border: 0;
    border-radius: 5px;
    padding: 11px 20px;
    font-size: 15px;
    cursor: pointer;
}}
.action-button:hover {{ background: #811319; }}
.action-button.secondary {{ background: #46515c; }}
.action-button:disabled {{ opacity: .65; cursor: wait; }}
.action-status {{ color: #24733b; font-size: 14px; }}
.action-button[hidden] {{ display: none; }}
.site-footer {{
    max-width: 900px;
    margin: auto;
    padding: 0 16px 30px;
    text-align: center;
    color: #666;
    font-size: 14px;
}}
.site-footer a {{
    color: #a71920;
}}
@media (max-width: 600px) {{
    .container {{
        margin: 16px auto;
    }}
    .article {{
        padding: 18px;
    }}
    .site-name {{
        font-size: 24px;
    }}
    .content {{
        font-size: 17px;
    }}
}}
</style>
</head>

<body>
<header class="site-header">
  <div class="header-inner">
    <p class="site-name">
      <a href="{BASE_URL}/">ছবি বার্তা</a>
    </p>
    <p class="site-subtitle">সত্য ও নির্ভরযোগ্য সংবাদ</p>
  </div>
</header>

<main class="container">
  <article class="article">
    <h1 id="translationTitle">{page_title}</h1>
    {author_html}
    <div id="translationContent">{content_html}</div>

    <div class="action-area">
      {translate_controls}
      {copy_controls}
    </div>
  </article>
</main>

<footer class="site-footer">
  <p><a href="{BASE_URL}/">ছবি বার্তা</a> — মূল ওয়েবসাইটে ফিরে যান</p>
</footer>

<script>
async function copyPageLink() {{
    const status = document.getElementById("copyStatus");
    // Copy the permanent canonical URL, without tracking/query parameters.
    const canonical = document.querySelector('link[rel="canonical"]');
    const link = canonical ? canonical.href : (window.location.origin + window.location.pathname);
    try {{
        if (navigator.clipboard && window.isSecureContext) {{
            await navigator.clipboard.writeText(link);
        }} else {{
            const field = document.createElement("textarea");
            field.value = link;
            field.style.position = "fixed";
            field.style.opacity = "0";
            document.body.appendChild(field);
            field.select();
            const copied = document.execCommand("copy");
            field.remove();
            if (!copied) throw new Error("Copy failed");
        }}
        if (status) status.textContent = "Link copied successfully!";
    }} catch (error) {{
        if (status) status.textContent = "Please copy the URL from your browser.";
    }}
}}

const originalTextValues = new Map();
let translated = false;
let sourceLanguage = "bn";

function collectTextNodes(root) {{
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {{
        acceptNode(node) {{
            return node.nodeValue.trim()
                ? NodeFilter.FILTER_ACCEPT
                : NodeFilter.FILTER_REJECT;
        }}
    }});
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    return nodes;
}}

// Detect the dominant script in the headline and article body.
// Author names and interface labels are deliberately excluded.
function detectArticleLanguage() {{
    const title = document.getElementById("translationTitle");
    const content = document.getElementById("translationContent");
    const nodes = [
        ...(title ? collectTextNodes(title) : []),
        ...(content ? collectTextNodes(content) : [])
    ];
    const text = nodes.map(node => node.nodeValue).join(" ");
    const banglaCount = (text.match(/[\u0980-\u09FF]/g) || []).length;
    const latinCount = (text.match(/[A-Za-z]/g) || []).length;
    return banglaCount >= latinCount ? "bn" : "en";
}}

function setTranslateLabel() {{
    const button = document.getElementById("translateButton");
    if (!button || translated) return;
    sourceLanguage = detectArticleLanguage();
    button.textContent = sourceLanguage === "bn"
        ? "Translate to English"
        : "Translate to Bangla";
}}

async function translateText(text, from, to) {
    const encoder = new TextEncoder();
    const chunks = [];
    let current = "";
    let bytes = 0;

    // MyMemory allows up to 500 bytes per request.
    for (const char of text) {
        const size = encoder.encode(char).length;

        if (bytes + size > 450) {
            chunks.push(current);
            current = "";
            bytes = 0;
        }

        current += char;
        bytes += size;
    }

    if (current) chunks.push(current);

    const translatedParts = [];

    for (const chunk of chunks) {
        const params = new URLSearchParams({
            q: chunk,
            langpair: from + "|" + to,
            mt: "1",
            de: "info@chobibartabd.online"
        });

        const response = await fetch(
            "https://api.mymemory.translated.net/get?" +
            params.toString()
        );

        if (!response.ok) {
            throw new Error("Translation service unavailable");
        }

        const data = await response.json();

        if (Number(data.responseStatus) !== 200) {
            throw new Error(
                data.responseDetails || "Translation failed"
            );
        }

        const result = data.responseData.translatedText;

        if (!result) {
            throw new Error("Empty translation received");
        }

        const decoder = document.createElement("textarea");
        decoder.innerHTML = result;

        translatedParts.push(decoder.value);
    }

    return translatedParts.join("");
}
    const endpoint = "https://translate.googleapis.com/translate_a/single?client=gtx&sl="
        + from + "&tl=" + to + "&dt=t&q=" + encodeURIComponent(text);
    const response = await fetch(endpoint);
    if (!response.ok) throw new Error("Translation service unavailable");
    const data = await response.json();
    return (data[0] || []).map(part => part[0] || "").join("");
}}

async function translateArticle() {{
    const button = document.getElementById("translateButton");
    const status = document.getElementById("translateStatus");
    const originalButton = document.getElementById("originalButton");
    const title = document.getElementById("translationTitle");
    const content = document.getElementById("translationContent");
    if (!button || !content || translated) return;

    const nodes = [
        ...(title ? collectTextNodes(title) : []),
        ...collectTextNodes(content)
    ];
    const from = sourceLanguage;
    const to = from === "bn" ? "en" : "bn";

    button.disabled = true;
    status.textContent = "Translating…";

    try {{
        // Translate only the headline and article content, not author or controls.
        for (const node of nodes) {{
            const original = node.nodeValue;
            if (!original.trim()) continue;
            if (!originalTextValues.has(node)) {{
                originalTextValues.set(node, original);
            }}
            node.nodeValue = await translateText(original, from, to);
        }}

        translated = true;
        button.hidden = true;
        originalButton.hidden = false;
        status.textContent = to === "en"
            ? "Translated into English."
            : "বাংলায় অনুবাদ হয়েছে।";
    }} catch (error) {{
        // Restore any nodes already translated if a later request fails.
        for (const [node, original] of originalTextValues.entries()) {{
            if (node.isConnected) node.nodeValue = original;
        }}
        originalTextValues.clear();
        status.textContent = "Translation could not be completed. Please try again.";
    }} finally {{
        button.disabled = false;
    }}
}}

function showOriginal() {{
    for (const [node, original] of originalTextValues.entries()) {{
        if (node.isConnected) node.nodeValue = original;
    }}
    originalTextValues.clear();
    translated = false;

    const button = document.getElementById("translateButton");
    const originalButton = document.getElementById("originalButton");
    const status = document.getElementById("translateStatus");
    if (button) button.hidden = false;
    if (originalButton) originalButton.hidden = true;
    if (status) status.textContent = "Original text restored.";
    setTranslateLabel();
}}

setTranslateLabel();
</script>
</body>
</html>
"""


def generate_news():
    data = load_json(SOURCES["news"]["file"])
    if data is None:
        return 0

    records = approved_records(data, "news")
    output = SOURCES["news"]["output"]
    output.mkdir(parents=True, exist_ok=True)

    used = set()
    count = 0

    for index, item in enumerate(records, 1):
        title = item.get("title_bn") or item.get("title_en")
        if not title:
            continue

        slug = make_slug(title, item.get("date"), index, "news")
        original = slug
        suffix = 2
        while slug in used:
            slug = f"{original}-{suffix}"
            suffix += 1
        used.add(slug)

        summary = (
            item.get("summary_bn")
            or item.get("summary_en")
            or item.get("summary_original")
            or ""
        )

        image = image_url(item.get("image"))
        content = ""

        if image:
            content += (
                f'<img class="hero" src="{safe_text(image)}" '
                f'alt="{safe_text(title)}" loading="eager">'
            )

        content += f'<div class="content">{safe_text(summary)}</div>'

        source = str(item.get("source") or "").strip()
        source_url = safe_url(
            item.get("source_url") or item.get("url")
        )

        if source_url:
            content += (
                '<p class="source">সূত্র: '
                f'<a href="{safe_text(source_url)}" '
                f'target="_blank" rel="noopener noreferrer">'
                f'{safe_text(source or "মূল সংবাদ")}</a></p>'
            )
        elif source:
            content += f'<p class="source">সূত্র: {safe_text(source)}</p>'

        url = f"{BASE_URL}/news/{quote(slug)}.html"
        page = make_page(
            title, summary, url, content,
            preview_image=image,
            enable_translate=True,
            enable_copy=True,
        )

        (output / f"{slug}.html").write_text(page, encoding="utf-8")
        print(f"Generated Headline News: {slug}.html")
        count += 1

    return count


def generate_editorials():
    data = load_json(SOURCES["editorial"]["file"])
    if data is None:
        return 0

    records = approved_records(data, "editorials")
    output = SOURCES["editorial"]["output"]
    output.mkdir(parents=True, exist_ok=True)

    used = set()
    count = 0

    for index, item in enumerate(records, 1):
        title = item.get("title")
        if not title:
            continue

        slug = make_slug(title, item.get("date"), index, "editorial")
        original = slug
        suffix = 2
        while slug in used:
            slug = f"{original}-{suffix}"
            suffix += 1
        used.add(slug)

        body = str(item.get("body") or "")
        author = item.get("author") or ""
        image = image_url(item.get("image"))

        content = ""
        if image:
            content += (
                f'<img class="hero" src="{safe_text(image)}" '
                f'alt="{safe_text(title)}" loading="eager">'
            )

        content += f'<div class="content">{safe_text(body)}</div>'

        url = f"{BASE_URL}/editorial/articles/{quote(slug)}.html"
        page = make_page(
            title, body[:250], url, content,
            page_type="article",
            preview_image=image,
            author=author,
            enable_translate=True,
            enable_copy=True,
        )

        (output / f"{slug}.html").write_text(page, encoding="utf-8")
        print(f"Generated Editorial: {slug}.html")
        count += 1

    return count


def generate_hot_of_the_day():
    data = load_json(SOURCES["hot"]["file"])
    if data is None:
        return 0

    records = approved_records(data, "hot")
    output = SOURCES["hot"]["output"]
    output.mkdir(parents=True, exist_ok=True)

    used = set()
    count = 0

    for index, item in enumerate(records, 1):
        title = item.get("title")
        if not title:
            continue

        slug = make_slug(title, item.get("date"), index, "hot")
        original = slug
        suffix = 2
        while slug in used:
            slug = f"{original}-{suffix}"
            suffix += 1
        used.add(slug)

        images = item.get("images") or []
        if not isinstance(images, list):
            images = []

        image_tags = []
        for image_path in images:
            image = image_url(image_path)
            if image:
                image_tags.append(
                    f'<img src="{safe_text(image)}" '
                    f'alt="{safe_text(title)}" loading="lazy">'
                )

        content = ""
        if image_tags:
            content += (
                '<div class="gallery">'
                + "".join(image_tags)
                + '</div>'
            )

        caption = item.get("caption") or ""
        content += f'<div class="content">{safe_text(caption)}</div>'

        preview = image_url(images[0]) if images else ""
        url = f"{BASE_URL}/hot-of-the-day/articles/{quote(slug)}.html"

        page = make_page(
            title, caption, url, content,
            page_type="article",
            preview_image=preview,
            enable_translate=False,
            enable_copy=True,
        )

        (output / f"{slug}.html").write_text(page, encoding="utf-8")
        print(f"Generated Hot of the Day: {slug}.html")
        count += 1

    return count


def generate_videos():
    data = load_json(SOURCES["video"]["file"])
    if data is None:
        return 0

    records = approved_records(data, "videos")
    output = SOURCES["video"]["output"]
    output.mkdir(parents=True, exist_ok=True)

    used = set()
    count = 0

    for index, item in enumerate(records, 1):
        title = item.get("title")
        if not title:
            continue

        slug = make_slug(title, item.get("date"), index, "video")
        original = slug
        suffix = 2
        while slug in used:
            slug = f"{original}-{suffix}"
            suffix += 1
        used.add(slug)

        caption = item.get("caption_bn") or ""
        video_url = item.get("video_url") or ""
        embed_url = youtube_embed_url(video_url)

        content = ""

        if embed_url:
            content += (
                '<div class="video-frame">'
                f'<iframe src="{safe_text(embed_url)}" '
                'title="ChobiBarta BD video" '
                'allow="accelerometer; autoplay; clipboard-write; '
                'encrypted-media; gyroscope; picture-in-picture; web-share" '
                'allowfullscreen loading="lazy"></iframe>'
                '</div>'
            )
        elif video_url:
            content += (
                '<p class="source">ভিডিও দেখতে: '
                f'<a href="{safe_text(safe_url(video_url))}" '
                'target="_blank" rel="noopener noreferrer">'
                'ভিডিও খুলুন</a></p>'
            )

        content += f'<div class="content">{safe_text(caption)}</div>'

        url = f"{BASE_URL}/video-clips/articles/{quote(slug)}.html"
        page = make_page(
            title, caption, url, content,
            page_type="video.other",
            enable_translate=False,
            enable_copy=True,
        )

        (output / f"{slug}.html").write_text(page, encoding="utf-8")
        print(f"Generated Video Clip: {slug}.html")
        count += 1

    return count


def main():
    print("Starting ChobiBarta BD individual page generation...")
    print("Only approved records will be generated.")

    total = 0
    total += generate_news()
    total += generate_editorials()
    total += generate_hot_of_the_day()
    total += generate_videos()

    print("--------------------------------------------")
    print(f"Finished. Generated {total} approved pages.")
    print("Breaking News ticker is not modified by this generator.")
    print("Translate: Headline News and Editorial only; dominant language detected from article text.")
    print("Copy Link: all generated individual pages; canonical URL copied without query parameters.")
    print("--------------------------------------------")


if __name__ == "__main__":
    main()

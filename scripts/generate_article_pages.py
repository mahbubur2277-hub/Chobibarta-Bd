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
    print("Translate: Headline News and Editorial only.")
    print("Copy Link: all generated individual pages.")
    print("--------------------------------------------")


if __name__ == "__main__":
    main()

if image:
                image_tags.append(
                    f'<img src="{safe_text(image)}" '
                    f'alt="{safe_text(title)}" loading="lazy">'
                )

        content = ""
        if image_tags:
            content += '<div class="gallery">' + "".join(image_tags) + "</div>"

        caption = item.get("caption") or ""
        content += f'<div class="content">{safe_text(caption)}</div>'

        preview = image_url(images[0]) if images else ""
        relative_url = config["url_prefix"] + quote(slug) + ".html"
        full_url = BASE_URL + relative_url

        page = make_page(
            title, caption, full_url, content,
            page_type="article",
            preview_image=preview,
            enable_translate=False,
            enable_copy=False,
        )
        (output / f"{slug}.html").write_text(page, encoding="utf-8")
        print(f"Generated Hot of the Day: {slug}.html")
        count += 1

    return count


def generate_videos():
    config = SOURCES["video"]
    data = load_json(config["file"])
    if data is None:
        return 0

    records = approved_records(data, config["collection"])
    output = config["output"]
    output.mkdir(parents=True, exist_ok=True)

    used = set()
    count = 0

    for index, item in enumerate(records, 1):
        title = get_title(item, config["title_fields"])
        if not title:
            continue

        slug = unique_slug(title, item.get("date"), index, "video", used)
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
        elif safe_url(video_url):
            content += (
                '<p class="source">ভিডিও দেখতে: '
                f'<a href="{safe_text(safe_url(video_url))}" '
                'target="_blank" rel="noopener noreferrer">'
                'ভিডিও খুলুন</a></p>'
            )

        content += f'<div class="content">{safe_text(caption)}</div>'

        relative_url = config["url_prefix"] + quote(slug) + ".html"
        full_url = BASE_URL + relative_url

        page = make_page(
            title, caption, full_url, content,
            page_type="video.other",
            enable_translate=False,
            enable_copy=False,
        )
        (output / f"{slug}.html").write_text(page, encoding="utf-8")
        print(f"Generated Video Clip: {slug}.html")
        count += 1

    return count


def main():
    print("Starting ChobiBarta BD individual page generation...")
    print("Only records with approved: true are eligible.")

    total = 0
    total += generate_news()
    total += generate_editorials()
    total += generate_hot_of_the_day()
    total += generate_videos()

    print("--------------------------------------------")
    print(f"Finished. Generated {total} approved pages.")
    print("Translate + Copy Link: Headline News and Editorial only.")
    print("Hot of the Day + Video Clips: no Translate or Copy Link.")
    print("Breaking News ticker is not modified by this generator.")
    print("--------------------------------------------")


if __name__ == "__main__":
    main()

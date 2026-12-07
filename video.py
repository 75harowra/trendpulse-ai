def candidates(scene, topic):

    anchors = words(topic)
    visual = words(scene.get("visual_description", ""))
    narration = words(scene.get("narration", ""))

    required = set(anchors)
    rejected = {
        "cartoon", "casino", "gambling",
        "wallpaper", "advertisement"
    }

    for domain, rules in DOMAINS.items():
        if domain in anchors:
            required = words(" ".join(rules[0]))
            rejected.update(words(" ".join(rules[1])))
            break

    if not required:
        required = visual | narration

    primary = next(
        (w for w in sorted(anchors) if w in required),
        sorted(required)[0] if required else topic
    )

    raw = scene.get("search_queries", [])

    if isinstance(raw, str):
        raw = [raw]

    if not isinstance(raw, list):
        raw = []

    queries = []

    for query in raw[:2]:

        if not isinstance(query, str):
            continue

        if words(query) & required:
            queries.append(query)
        else:
            queries.append(f"{primary} {query}")

    queries.extend([
        primary,
        " ".join(
            [primary] + sorted(visual - required)[:2]
        ),
        topic
    ])

    queries = list(dict.fromkeys(queries))[:5]

    pool = {}

    for kind in ("video", "image"):

        for query in queries:

            query_words = words(query)

            for hit in search(query, kind):

                ident = (kind, hit.get("id"))

                if ident in USED:
                    continue

                tags = words(hit.get("tags", ""))

                if tags & rejected:
                    continue

                anchor_match = len(tags & required)

                if not anchor_match:
                    continue

                visual_match = len(
                    tags & (visual - required)
                )

                voice_match = len(
                    tags & (narration - required)
                )

                query_match = len(tags & query_words)

                if not query_match:
                    continue

                quality = 0

                if kind == "video":

                    length = hit.get("duration", 0)

                    if length < 4:
                        continue

                    versions = hit.get("videos", {})

                    resolution = max(
                        (
                            max(
                                v.get("width", 0),
                                v.get("height", 0)
                            )
                            for v in versions.values()
                            if isinstance(v, dict)
                        ),
                        default=0
                    )

                    if resolution < 1280:
                        continue

                    quality = 140

                    if resolution >= 1920:
                        quality += 40

                    if length >= 8:
                        quality += 25

                if primary == "satellite":

                    if tags & {
                        "galaxy", "nebula", "astrology"
                    } and not visual & {
                        "galaxy", "nebula"
                    }:
                        continue

                    if "moon" in tags and not (
                        "moon" in narration
                        or "moon" in visual
                    ):
                        continue

                score = (
                    anchor_match * 180
                    + visual_match * 220
                    + voice_match * 130
                    + query_match * 40
                    + quality
                )

                if visual_match == 0 and voice_match == 0:
                    score -= 100

                previous = pool.get(ident)

                if previous is None or score > previous[0]:
                    pool[ident] = (
                        score,
                        kind,
                        hit,
                        query
                    )

            strong = sum(
                value[0] >= 500
                for value in pool.values()
                if value[1] == kind
            )

            if strong >= 18:
                break

        if kind == "video":

            strong_videos = sum(
                value[0] >= 500
                for value in pool.values()
                if value[1] == "video"
            )

            if strong_videos >= 24:
                break

    results = sorted(
        pool.values(),
        key=lambda value: value[0],
        reverse=True
    )

    print(
        "V12 Smart Director:",
        len(results),
        "candidates",
        flush=True
    )

    return results

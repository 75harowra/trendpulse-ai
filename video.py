def main():

    if not KEY:
        raise RuntimeError("Missing PIXABAY_API_KEY")

    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid UPLOAD_MODE")

    data = json.loads(
        Path("scripts.json").read_text(
            encoding="utf-8"
        )
    )

    print("TrendPulse Global", VERSION, flush=True)
    print("Mode:", MODE, flush=True)

    for index, item in enumerate(
        data["selected_topics"], 1
    ):

        try:
            print(
                "Producing:",
                item.get("title", ""),
                flush=True
            )

            render(index, item)

            print("PRODUCTION SUCCESS", flush=True)
            return

        except Exception as error:

            for prefix, suffix in [
                ("video", "mp4"),
                ("short", "mp4"),
                ("thumbnail", "jpg"),
                ("details", "json"),
                ("sources", "json"),
                ("credits", "txt")
            ]:

                path = OUT / f"{prefix}_{index}.{suffix}"
                path.unlink(missing_ok=True)

            print(
                "Production failed:",
                str(error),
                flush=True
            )

    raise RuntimeError("No suitable video produced")


if __name__ == "__main__":
    main()

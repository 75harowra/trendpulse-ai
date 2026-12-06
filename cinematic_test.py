
import asyncio
import json
import subprocess
import requests
import edge_tts
from pathlib import Path

VERSION = "8.0 NASA Cinematic Test"

OUT = Path("cinematic_output")
OUT.mkdir(exist_ok=True)

WIDTH = 1080
HEIGHT = 1920
FPS = 30

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

VOICE = "en-US-GuyNeural"

SCENES = [
    (
        "international space station earth",
        "How much does it cost to keep a space station flying above Earth?"
    ),
    (
        "international space station solar arrays",
        "The International Space Station is one of humanity's most ambitious engineering projects."
    ),
    (
        "astronaut spacewalk",
        "Astronauts maintain complex equipment while orbiting hundreds of kilometers above our planet."
    ),
    (
        "space station interior",
        "Every day requires electricity, scientific equipment, maintenance and mission support."
    ),
    (
        "space station cargo spacecraft",
        "Cargo spacecraft deliver food, supplies and essential replacement parts."
    ),
    (
        "earth night space station",
        "The exact daily cost depends on which international programs and expenses are included."
    ),
    (
        "international space station orbit",
        "It is an extraordinary investment in science, engineering and humanity's future in space."
    )
]

SESSION = requests.Session()
USED = set()
CREDITS = []


def ffmpeg(args):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error"] + args,
        check=True
    )


def duration(path):
    return float(subprocess.check_output([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path)
    ]).decode().strip())


def nasa_image(query, index):

    response = SESSION.get(
        "https://images-api.nasa.gov/search",
        params={
            "q": query,
            "media_type": "image",
            "page_size": 30
        },
        timeout=40
    )

    response.raise_for_status()

    items = response.json().get(
        "collection", {}
    ).get("items", [])

    for item in items:

        data = item.get("data", [{}])[0]
        nasa_id = data.get("nasa_id", "")

        if not nasa_id or nasa_id in USED:
            continue

        description = data.get(
            "description", ""
        ).lower()

        if any(word in description for word in [
            "copyright",
            "all rights reserved",
            "used with permission"
        ]):
            continue

        links = item.get("links", [])

        if not links:
            continue

        url = links[0].get("href")

        if not url:
            continue

        try:
            image = SESSION.get(
                url, timeout=40
            )
            image.raise_for_status()

            if not image.headers.get(
                "Content-Type", ""
            ).startswith("image/"):
                continue

            path = OUT / f"image_{index:02d}.jpg"
            path.write_bytes(image.content)

            USED.add(nasa_id)

            CREDITS.append({
                "scene": index,
                "title": data.get("title"),
                "nasa_id": nasa_id,
                "credit": data.get("photographer"),
                "description": data.get("description"),
                "source": url
            })

            return path

        except requests.RequestException:
            continue

    raise RuntimeError(
        f"No suitable NASA image: {query}"
    )


async def voiceover(text, index):

    path = OUT / f"voice_{index:02d}.mp3"

    speech = edge_tts.Communicate(
        text,
        VOICE,
        rate="-5%",
        pitch="-5Hz"
    )

    await speech.save(str(path))

    return path


def make_scene(image, audio, text, index):

    seconds = duration(audio) + 0.3
    frames = int(seconds * FPS) + 1

    subtitle = OUT / f"text_{index:02d}.txt"

    import textwrap

    subtitle.write_text(
        "\n".join(
            textwrap.wrap(text, width=29)
        ),
        encoding="utf-8"
    )

    output = OUT / f"scene_{index:02d}.mp4"

    zoom = (
        "min(zoom+0.0007,1.18)"
        if index % 2
        else "if(eq(on,0),1.18,max(1.0,zoom-0.0007))"
    )

    vf = (
        "scale=2160:3840:"
        "force_original_aspect_ratio=increase,"
        "crop=2160:3840,"
        f"zoompan=z='{zoom}':"
        "x='iw/2-iw/zoom/2':"
        "y='ih/2-ih/zoom/2':"
        f"d={frames}:s=1080x1920:fps=30,"
        "eq=contrast=1.07:saturation=1.08,"
        "vignette=PI/7,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={subtitle}:"
        "fontsize=48:"
        "fontcolor=white:"
        "borderw=3:"
        "bordercolor=black:"
        "line_spacing=12:"
        "x=(w-text_w)/2:"
        "y=h*0.68,"
        "fade=t=in:st=0:d=0.25,"
        f"fade=t=out:st={max(0,seconds-0.25)}:d=0.25"
    )

    ffmpeg([
        "-i", str(image),
        "-i", str(audio),
        "-vf", vf,
        "-af", "apad",
        "-t", str(seconds),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        str(output)
    ])

    return output


async def main():

    print(VERSION)

    clips = []

    for index, (query, text) in enumerate(
        SCENES, 1
    ):

        print(f"Producing scene {index}")

        image = nasa_image(query, index)

        audio = await voiceover(
            text, index
        )

        clip = make_scene(
            image, audio, text, index
        )

        clips.append(clip)

    concat = OUT / "concat.txt"

    concat.write_text(
        "\n".join(
            f"file '{clip.resolve()}'"
            for clip in clips
        ),
        encoding="utf-8"
    )

    final = OUT / "cinematic_test.mp4"

    ffmpeg([
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat),
        "-c", "copy",
        "-movflags", "+faststart",
        str(final)
    ])

    report = {
        "version": VERSION,
        "duration": duration(final),
        "resolution": "1080x1920",
        "scenes": len(clips),
        "paid_api_cost": 0,
        "automatic_publishing": False,
        "rights_review_required": True,
        "credits": CREDITS
    }

    (OUT / "production_report.json").write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("CINEMATIC TEST COMPLETED")
    print(final)


if __name__ == "__main__":
    asyncio.run(main())

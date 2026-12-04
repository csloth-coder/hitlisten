
import json
import re
import unicodedata
import requests
from bs4 import BeautifulSoup
from pathlib import Path

BASE_URL = "https://www.hitlisten.nu/default.asp"

def fetch_chart(chart, expected_count):

    response = requests.get(
        BASE_URL,
        params={"list": chart},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.content, "html.parser")
    text = soup.get_text("\n", strip=True)

    heading = {
        "t40": "Track Top-40",
        "airplay": "Airplay Top-20"
    }[chart]

    text = text.split(heading, 1)[1]
    text = text.split("IKONFORKLARING", 1)[0]

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    tracks = []

    for i in range(len(lines) - 5):

        if (
            lines[i] == "3"
            and lines[i + 2] == "4"
            and lines[i + 4] == "5"
            and lines[i + 5].isdigit()
        ):
            artist = lines[i + 6]
            title = lines[i + 7]

            tracks.append({
                "artists": artist,
                "title": title
            })

    if len(tracks) != expected_count:
        raise RuntimeError(
            f"{chart}: Expected {expected_count} tracks, "
            f"found {len(tracks)}"
        )

    print(f"{heading}: {len(tracks)} tracks")

    return tracks


def normalize(value):

    value = unicodedata.normalize("NFKC", value)
    value = value.casefold()
    value = re.sub(r"\b(feat|ft|featuring)\b\.?", "&", value)
    value = re.sub(r"\band\b", "&", value)
    value = re.sub(r"[^\w]", "", value)

    return value


def merge_charts(charts):

    merged = {}

    for chart in charts:

        size = len(chart)

        for rank, track in enumerate(chart, start=1):

            key = (
                normalize(track["artists"]),
                normalize(track["title"])
            )

            score = 40 * (size - rank + 1) / size

            if key not in merged:
                merged[key] = {
                    "track": track,
                    "score": 0
                }

            merged[key]["score"] += score

    ranked = sorted(
        merged.values(),
        key=lambda item: item["score"],
        reverse=True
    )

    return [item["track"] for item in ranked]


streaming = fetch_chart("t40", 40)
airplay = fetch_chart("airplay", 20)

tracks = merge_charts([streaming, airplay])

playlist = {
    "title": "Hits i Danmark",
    "description": (
        "Danmarks aktuelle streaming- og radiohits. "
        "Baseret på Track Top-40 og Airplay Top-20 "
        "fra Hitlisten.nu. Opdateres automatisk."
    ),
    "tracklist": tracks
}

Path("hits-danmark.json").write_text(
    json.dumps(playlist, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(f"Total unique tracks: {len(tracks)}")
print(f"Duplicates removed: {60 - len(tracks)}")

for rank, track in enumerate(tracks, start=1):
    print(f"{rank}. {track['artists']} - {track['title']}")

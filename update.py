
import json
import re
import unicodedata
import requests

from bs4 import BeautifulSoup
from pathlib import Path
from difflib import SequenceMatcher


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

    for i in range(len(lines) - 7):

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


# Clean metadata for Soundiiz

def clean_artist(artist):

    artist = unicodedata.normalize("NFC", artist)

    artist = re.split(
        r"\s*[\(\[]?\s+\b(?:feat\.?|ft\.?|featuring)\s+"
        r"|\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring)\s+",
        artist,
        maxsplit=1,
        flags=re.IGNORECASE
    )[0]

    return artist.strip()


def clean_title(title):

    title = unicodedata.normalize("NFC", title)

    # Remove featured artists in brackets
    title = re.sub(
        r"\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring)"
        r"\s+[^\)\]]*[\)\]]",
        "",
        title,
        flags=re.IGNORECASE
    )

    # Remove unbracketed featured artists,
    # while preserving subsequent version tags
    title = re.sub(
        r"\s+(?:feat\.?|ft\.?|featuring)\s+"
        r"[^\(\[]+",
        "",
        title,
        flags=re.IGNORECASE
    )

    title = re.sub(r"\s+", " ", title)

    return title.strip()


def clean_track(track):

    cleaned = {
        "artists": clean_artist(track["artists"]),
        "title": clean_title(track["title"])
    }

    # Never replace valid metadata with empty strings
    for field in ("artists", "title"):
        if not cleaned[field]:
            cleaned[field] = track[field]

    if cleaned != track:

        print(
            "METADATA CLEANED: "
            f"{track['artists']} - {track['title']}"
            " --> "
            f"{cleaned['artists']} - {cleaned['title']}"
        )

    return cleaned


# Normalize metadata for duplicate detection

def normalize(value):

    value = unicodedata.normalize("NFKC", value)
    value = value.casefold()

    value = re.sub(
        r"\b(feat|ft|featuring)\b\.?", "&", value
    )

    value = re.sub(r"\band\b", "&", value)
    value = re.sub(r"[^\w]", "", value)

    return value


def similarity(a, b):

    return SequenceMatcher(
        None, a, b, autojunk=False
    ).ratio()


def version_tags(title):

    return set(re.findall(
        r"\b(remix|live|acoustic|instrumental|"
        r"remaster(?:ed)?|sped up|slowed|"
        r"radio edit|extended|demo)\b",
        title.casefold()
    ))


def same_track(a, b):

    artist_a = normalize(a["artists"])
    artist_b = normalize(b["artists"])

    title_a = normalize(a["title"])
    title_b = normalize(b["title"])

    if not all([artist_a, artist_b, title_a, title_b]):
        return False

    # Keep different versions separate
    if version_tags(a["title"]) != version_tags(b["title"]):
        return False

    # Exact match after normalization
    if artist_a == artist_b and title_a == title_b:
        return True

    # Same artist, slightly different title
    if artist_a == artist_b:

        short, long = sorted(
            [title_a, title_b], key=len
        )

        # Truncated title
        if (
            len(short) >= 15
            and long.startswith(short)
            and len(long) - len(short) <= 3
        ):
            return True

        # Minor spelling error in title
        if (
            len(short) >= 12
            and abs(len(title_a) - len(title_b)) <= 2
            and similarity(title_a, title_b) >= 0.94
        ):
            return True

    # Identical title, minor artist spelling error
    if (
        title_a == title_b
        and len(title_a) >= 10
        and min(len(artist_a), len(artist_b)) >= 8
        and similarity(artist_a, artist_b) >= 0.94
    ):
        return True

    return False


# Merge charts and calculate ranking

def merge_charts(charts):

    merged = []

    for chart_index, chart in enumerate(charts):

        size = len(chart)

        for rank, original_track in enumerate(chart, start=1):

            track = clean_track(original_track)

            score = 40 * (size - rank + 1) / size

            existing = next(
                (
                    item for item in merged
                    if chart_index not in item["sources"]
                    and same_track(item["track"], track)
                ),
                None
            )

            if existing is None:

                merged.append({
                    "track": track.copy(),
                    "score": score,
                    "sources": {chart_index}
                })

            else:

                print(
                    "DUPLICATE: "
                    f"{existing['track']['artists']} - "
                    f"{existing['track']['title']} / "
                    f"{track['artists']} - "
                    f"{track['title']}"
                )

                existing["score"] += score
                existing["sources"].add(chart_index)

                # Keep the more complete title
                if len(track["title"]) > len(
                    existing["track"]["title"]
                ):
                    existing["track"]["title"] = track["title"]

    ranked = sorted(
        merged,
        key=lambda item: item["score"],
        reverse=True
    )

    return [item["track"] for item in ranked]


# Fetch both charts

streaming = fetch_chart("t40", 40)
airplay = fetch_chart("airplay", 20)


# Clean, merge, remove duplicates and rank

tracks = merge_charts([streaming, airplay])


# Generate Soundiiz-compatible JSON

playlist = {
    "title": "Hits i Danmark",
    "description": (
        "Danmarks aktuelle streaming- og radiohits. "
        "Baseret på Track Top-40 og Airplay Top-20 "
        "fra Hitlisten.nu. Opdateres automatisk."
    ),
    "tracklist": tracks
}


# Save playlist

Path("hits-danmark.json").write_text(
    json.dumps(
        playlist,
        ensure_ascii=False,
        indent=2
    ) + "\n",
    encoding="utf-8"
)


# Print results

print()
print(f"Total unique tracks: {len(tracks)}")
print(f"Duplicates removed: {60 - len(tracks)}")
print()

for rank, track in enumerate(tracks, start=1):
    print(f"{rank}. {track['artists']} - {track['title']}")

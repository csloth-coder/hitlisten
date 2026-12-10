
import json
import re
import unicodedata
import requests

from bs4 import BeautifulSoup
from pathlib import Path


PLAYLIST_ID = "37i9dQZF1DWWuIAAkPM0Lu"

SOURCE_URL = (
    "https://open.spotify.com/embed/playlist/"
    + PLAYLIST_ID
)

OUTPUT_FILE = "ny-musik.json"
PLAYLIST_NAME = "Ny musik i Danmark"


def clean_text(value):

    value = unicodedata.normalize("NFC", value)

    for char in ("’", "‘", "´", "`", "ʼ"):
        value = value.replace(char, "'")

    return re.sub(r"\s+", " ", value).strip()


def clean_artist(artist):

    artist = clean_text(artist)

    # Keep the primary artist
    artist = artist.split(", ", 1)[0]

    # Remove featured artists
    artist = re.split(
        r"\s+(?:feat\.?|ft\.?|featuring)\s+",
        artist,
        maxsplit=1,
        flags=re.IGNORECASE
    )[0]

    return artist.strip()


def normalize(value):

    value = unicodedata.normalize(
        "NFKD", value.casefold()
    )

    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )

    return re.sub(r"[^\w]", "", value)


def fetch_playlist():

    response = requests.get(
        SOURCE_URL,
        headers={
            "User-Agent": "Mozilla/5.0"
        },
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.content,
        "html.parser"
    )

    script = soup.find(
        "script",
        id="__NEXT_DATA__"
    )

    if not script:
        raise RuntimeError(
            "Spotify metadata not found"
        )

    data = json.loads(script.get_text())

    entity = (
        data["props"]["pageProps"]
        ["state"]["data"]["entity"]
    )

    raw_tracks = entity.get("trackList", [])

    if len(raw_tracks) < 20:
        raise RuntimeError(
            "Unexpected playlist size: "
            f"{len(raw_tracks)} tracks"
        )

    print(f"Spotify source: {entity.get('name')}")
    print(f"Source tracks: {len(raw_tracks)}")

    tracks = []
    seen = set()

    for item in raw_tracks:

        title = item.get("title", "")
        artist = item.get("subtitle", "")

        if not title or not artist:
            raise RuntimeError(
                "Missing track metadata"
            )

        title = clean_text(title)
        artist = clean_artist(artist)

        if not title or not artist:
            raise RuntimeError(
                "Empty track metadata after cleaning"
            )

        key = (
            normalize(artist),
            normalize(title)
        )

        if key in seen:
            print(f"DUPLICATE: {artist} - {title}")
            continue

        seen.add(key)

        tracks.append({
            "artists": artist,
            "title": title
        })

    if len(tracks) < 20:
        raise RuntimeError(
            "Too few valid tracks"
        )

    return tracks


# Fetch playlist

tracks = fetch_playlist()


# Generate Soundiiz-compatible JSON

playlist = {
    "title": PLAYLIST_NAME,
    "description": (
        "Nye danske og internationale udgivelser. "
        "Baseret på New Music Friday Denmark. "
        "Opdateres automatisk."
    ),
    "tracklist": tracks
}


# Save JSON

Path(OUTPUT_FILE).write_text(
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
print()

for rank, track in enumerate(tracks, start=1):
    print(
        f"{rank}. "
        f"{track['artists']} - {track['title']}"
    )

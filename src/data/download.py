"""Download raw data into data/raw/. Owner: Yifan."""
import io
import subprocess
import zipfile
from pathlib import Path

import requests
from src.config import RAW, SOURCES

# BLS and DOL reject requests without a browser-like User-Agent
HEADERS = {"User-Agent": "Mozilla/5.0 (CS6140 student project)"}
ZIP_SUFFIXES = (".zip", ".xlsx")  # .xlsx is a zip container too


class DownloadError(RuntimeError):
    pass


def _looks_like_html(data: bytes) -> bool:
    head = data[:1024].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html")) or b"<html" in head


def check_archive(data: bytes, name: str, source: str) -> None:
    """Raise DownloadError unless a .zip/.xlsx payload is a real zip file."""
    if not name.lower().endswith(ZIP_SUFFIXES) or zipfile.is_zipfile(io.BytesIO(data)):
        return
    if _looks_like_html(data):
        raise DownloadError(
            f"{source} returned an HTML page instead of {name}. The server probably blocked the "
            f"request or the URL has moved. Open the URL in a browser, download the file by hand "
            f"and save it as {RAW / name}.")
    raise DownloadError(f"{name} from {source} is not a valid zip file "
                        f"({len(data):,} bytes, starts with {data[:16]!r}).")


def fetch(url: str, name: str | None = None) -> None:
    name = name or url.rsplit("/", 1)[-1]
    dest = RAW / name
    if dest.exists():
        try:
            check_archive(dest.read_bytes(), name, str(dest))
            print(f"skip {name} (exists)")
            return
        except DownloadError as e:  # e.g. an HTML page saved by an earlier run: fetch it again
            print(f"existing {name} is invalid, downloading again ({e})")
    print(f"downloading {url}")
    r = requests.get(url, headers=HEADERS, timeout=600)
    r.raise_for_status()
    check_archive(r.content, name, url)  # never leave a bad file in data/raw
    tmp = Path(f"{dest}.part")
    tmp.write_bytes(r.content)
    tmp.replace(dest)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    o = SOURCES["oews"]
    fetch(o["url"], o["file"])
    fetch(o["area_definitions_url"], o["area_definitions_file"])
    for url in SOURCES["lca"]["train_urls"] + SOURCES["lca"]["shift_urls"]:
        fetch(url)
    fetch(SOURCES["onet"]["url"], SOURCES["onet"]["file"])
    if (RAW / "linkedin" / "postings.csv").exists():
        print("skip kaggle (linkedin/postings.csv exists)")
    else:
        subprocess.run(["kaggle", "datasets", "download", "-d", SOURCES["kaggle"]["dataset"],
                        "-p", str(RAW / "linkedin"), "--unzip"], check=True)


if __name__ == "__main__":
    try:
        main()
    except DownloadError as e:
        raise SystemExit(f"download failed: {e}")

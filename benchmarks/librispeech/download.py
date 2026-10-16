"""Download and unpack the LibriSpeech test splits from openslr.org.

Each archive is checked against the MD5 that openslr publishes in
https://www.openslr.org/resources/12/md5sum.txt before it is unpacked.

    python download.py                      # both test splits
    python download.py --split test-clean   # one split
"""

import argparse
import hashlib
import tarfile
from pathlib import Path

import requests
from tqdm import tqdm

BASE_URL = "https://www.openslr.org/resources/12"
MD5 = {
    "test-clean": "32fa31d27d2e1cad72775fee3f4849a9",
    "test-other": "fb5a50374b501bb3bac4815ee91d3135",
}
HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


def md5sum(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(split: str) -> Path:
    DATA.mkdir(exist_ok=True)
    archive = DATA / f"{split}.tar.gz"
    if archive.exists() and md5sum(archive) == MD5[split]:
        print(f"{archive.name}: already present, MD5 ok")
        return archive
    url = f"{BASE_URL}/{split}.tar.gz"
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        partial = archive.with_suffix(".part")
        with partial.open("wb") as f, tqdm(total=total, unit="B", unit_scale=True, desc=split) as bar:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                bar.update(len(chunk))
    digest = md5sum(partial)
    if digest != MD5[split]:
        raise SystemExit(f"{split}: MD5 mismatch, got {digest}, expected {MD5[split]}")
    partial.replace(archive)
    print(f"{archive.name}: downloaded, MD5 ok")
    return archive


def unpack(split: str, archive: Path) -> None:
    target = DATA / "LibriSpeech" / split
    if target.exists():
        print(f"{target}: already unpacked")
        return
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(DATA, filter="data")
    print(f"{target}: unpacked")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=sorted(MD5), action="append")
    args = ap.parse_args()
    for split in args.split or sorted(MD5):
        unpack(split, fetch(split))


if __name__ == "__main__":
    main()

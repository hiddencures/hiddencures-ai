"""Download and decompress the Hetionet v1.0 knowledge graph.

Downloads ``hetionet-v1.0.json.bz2`` from the official GitHub repository,
decompresses it into ``data/hetionet/``, and runs basic validation that
reports node and edge counts.

Usage::

    python scripts/download_data.py
"""

import bz2
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from tqdm import tqdm

HETIONET_URL = (
    "https://github.com/hetio/hetionet/raw/main/hetnet/json/hetionet-v1.0.json.bz2"
)
DATA_DIR = os.path.join("data", "hetionet")
BZ2_PATH = os.path.join(DATA_DIR, "hetionet-v1.0.json.bz2")
JSON_PATH = os.path.join(DATA_DIR, "hetionet-v1.0.json")


class _DownloadProgressBar(tqdm):
    """tqdm wrapper for ``urllib.request.urlretrieve`` reporthook."""

    def update_to(
        self, blocks: int = 1, block_size: int = 1, total_size: int = -1
    ) -> None:
        if total_size > 0:
            self.total = total_size
        self.update(blocks * block_size - self.n)


def download_file(url: str, dest: str) -> None:
    """Download *url* to *dest* with a progress bar."""
    with _DownloadProgressBar(
        unit="B", unit_scale=True, miniters=1, desc=os.path.basename(dest)
    ) as pbar:
        urllib.request.urlretrieve(url, dest, reporthook=pbar.update_to)


def decompress_bz2(src: str, dest: str) -> None:
    """Decompress a bz2 file to *dest*."""
    print(f"  Decompressing {os.path.basename(src)} …")
    with open(src, "rb") as f_in, open(dest, "wb") as f_out:
        decompressor = bz2.BZ2Decompressor()
        for chunk in iter(lambda: f_in.read(1024 * 1024), b""):
            f_out.write(decompressor.decompress(chunk))


def validate(path: str) -> bool:
    """Load the JSON and report node/edge counts. Returns True if valid."""
    print("  Validating …")
    with open(path, "r") as fh:
        data = json.load(fh)

    nodes = data.get("nodes", [])
    edges = data.get("edges", [])

    if not nodes or not edges:
        print("  FAIL: file has no nodes or edges")
        return False

    from collections import Counter

    kind_counts = Counter(n["kind"] for n in nodes)

    print(f"  Validation: {len(nodes):,} nodes, {len(edges):,} edges")
    print(
        "  Node types: "
        + ", ".join(f"{k} ({v})" for k, v in sorted(kind_counts.items()))
    )
    return True


def main() -> None:
    """Entry point."""
    os.makedirs(DATA_DIR, exist_ok=True)

    if os.path.exists(JSON_PATH):
        size_mb = os.path.getsize(JSON_PATH) / (1024 * 1024)
        print(f"  {JSON_PATH} already exists ({size_mb:.0f} MB)")
        if validate(JSON_PATH):
            print("  Ready.")
            return
        print("  Existing file is invalid — re-downloading.")

    print(f"  Downloading {HETIONET_URL}")
    download_file(HETIONET_URL, BZ2_PATH)
    print(f"  Downloaded {os.path.basename(BZ2_PATH)}")

    decompress_bz2(BZ2_PATH, JSON_PATH)
    size_mb = os.path.getsize(JSON_PATH) / (1024 * 1024)
    print(f"  Decompressed: {os.path.basename(JSON_PATH)} ({size_mb:.0f} MB)")

    if not validate(JSON_PATH):
        print("  ERROR: validation failed", file=sys.stderr)
        sys.exit(1)

    # Clean up compressed file
    os.remove(BZ2_PATH)
    print("  Ready.")


if __name__ == "__main__":
    main()

"""Recreate the NIST subsets and run the full documents through the offline provider."""

import argparse
import hashlib
import json
import sys
import tempfile
import urllib.request
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claimscope.runtime import run

FIXTURES = ROOT / "datasets" / "nist"
SOURCES = {
    "old": {
        "url": "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-63b.pdf",
        "sha256": "ccfce7510a1267933f912d023306c6e7d485f21be63d271108b61aad6139127e",
        "pages": 80,
        "subset": [24, 25],
        "name": "NIST-800-63B-2017-excerpt.pdf",
    },
    "new": {
        "url": "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-63B-4.pdf",
        "sha256": "d9ab89576b5ae2cfb3ba37781110788dea27a85a5079496dbfc1a79834670afd",
        "pages": 129,
        "subset": [25],
        "name": "NIST-800-63B-4-2025-excerpt.pdf",
    },
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def prepare(originals, output, fetch=False):
    originals = originals.resolve()
    if originals.is_relative_to(ROOT):
        raise ValueError("Keep full NIST PDFs outside the repository")
    originals.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    paths = []
    page_map = json.loads((FIXTURES / "page-map.json").read_text())
    for key, source in SOURCES.items():
        path = originals / (key + ".pdf")
        if not path.exists():
            if not fetch:
                raise FileNotFoundError(f"{path} is missing; use --fetch to download")
            with urllib.request.urlopen(source["url"], timeout=60) as response:
                data = response.read()
            if sha256(data) != source["sha256"]:
                raise ValueError(f"Downloaded {key} PDF has an unexpected SHA256")
            path.write_bytes(data)
        if sha256(path.read_bytes()) != source["sha256"]:
            raise ValueError(f"Unexpected SHA256 for {path}")
        with pymupdf.open(path) as original:
            if len(original) != source["pages"]:
                raise ValueError(f"Unexpected page count for {path}")
            with pymupdf.open() as subset, pymupdf.open(FIXTURES / source["name"]) as fixture:
                for i, page in enumerate(source["subset"]):
                    entry = page_map[source["name"]][i]
                    if entry != {
                        "subset_page": i + 1,
                        "original_pdf": key + ".pdf",
                        "original_page": page,
                    }:
                        raise ValueError("Page map does not match the pinned source")
                    if original[page - 1].get_text() != fixture[i].get_text():
                        raise ValueError(f"Fixture text differs for {key} page {page}")
                    subset.insert_pdf(original, from_page=page - 1, to_page=page - 1)
                subset.save(output / source["name"])
            if (
                key == "new"
                and original[21].get_text() != (FIXTURES / "new-page-22.txt").read_text()
            ):
                raise ValueError("Table fixture differs from source")
        paths.append(str(path))
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--output", type=Path, help="Retain output in this directory")
    args = parser.parse_args()

    def execute(output):
        paths = prepare(args.originals, output / "subsets", args.fetch)
        result = run(paths, str(output / "run"), provider="mock", max_tasks=10000, max_calls=10000)
        (output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        if result["state"] not in ("review", "complete"):
            raise RuntimeError(f"Mock run failed: {result['state']}")
        print(
            json.dumps(
                {
                    "state": result["state"],
                    "tasks": len(result["tasks"]),
                    "findings": len(result["findings"]),
                }
            )
        )

    if args.output:
        execute(args.output)
    else:
        with tempfile.TemporaryDirectory(prefix="nist-regression-") as tmp:
            execute(Path(tmp))


if __name__ == "__main__":
    main()

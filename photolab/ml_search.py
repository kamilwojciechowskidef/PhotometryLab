"""Query an offline PCA artifact with a new local IES/LDT file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .ml_pipeline import HybridIndex, load_index
from .parsers import load_photometry


MAX_SOURCE_BYTES = 5 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description="Search a saved PCA sample index without retraining")
    parser.add_argument("file", type=Path, help="IES or LDT file to compare")
    parser.add_argument("--artifact", type=Path, default=Path("experiments/runs/pca32-v5"))
    parser.add_argument("--candidates", type=int, default=100)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if args.artifact == Path("experiments/runs/pca32-v5"):
        print("Warning: pca32-v5 is a historical sample with possible rotation-near split leakage; "
              "it is not the Fourier-PCA research candidate.", file=sys.stderr)
    if args.file.suffix.lower() not in (".ies", ".ldt"):
        raise ValueError("Only IES and LDT files are supported")
    if args.file.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError("Source file exceeds the 5 MB limit")
    item = load_photometry(args.file.name, args.file.read_bytes())
    metadata, arrays = load_index(args.artifact)
    results = HybridIndex(arrays).search(item, candidates=args.candidates, limit=args.limit)
    print(json.dumps({"scope": "saved sample index, not full catalogue",
                      "artifact_sample_size": metadata["sample_size"],
                      "results": results}, indent=2))


if __name__ == "__main__":
    main()

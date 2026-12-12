"""Inspect one IES/LDT file with the versioned local ML inference bundle."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .ml_deployment import DEFAULT_BUNDLE, load_bundle, predict_items
from .parsers import PhotometryError, load_photometry
from .quality import assess_quality


def inspect_file(path: Path, bundle_root: Path = DEFAULT_BUNDLE, *, manifest_dir: Path | None = None) -> dict:
    path = Path(path)
    if path.suffix.lower() not in {".ies", ".ldt"} or path.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("Wskaż plik IES/LDT o rozmiarze do 5 MB.")
    data = path.read_bytes()
    item = load_photometry(path.name, data)
    model_bundle = load_bundle(bundle_root, manifest_dir=manifest_dir)
    predictions = predict_items([item], model_bundle)
    report = assess_quality(item)
    return {
        "file": path.name,
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "quality": {"status":report.status,"issues":list(report.issues)},
        "statistical_unusualness": {
            # Keep the estimator's cluster ID unchanged; the UI also displays 0–7.
            "cluster":int(predictions["cluster_labels"][0]),
            "isolation_forest_score":float(predictions["anomaly_scores"][0]),
            "synthetic_tuning_threshold":model_bundle["anomaly_manifest"]["configuration"]["selected_tune_threshold"],
            "threshold_is_photometric_error_verdict":False
        },
        "model_versions":{"clustering":model_bundle["cluster_manifest"]["model_version"],
                          "anomaly":model_bundle["anomaly_manifest"]["model_version"]}
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--bundle",type=Path,default=DEFAULT_BUNDLE)
    args=parser.parse_args()
    try:
        print(json.dumps(inspect_file(args.file,args.bundle),indent=2,ensure_ascii=False))
    except (OSError,ValueError,PhotometryError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

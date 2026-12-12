"""Build the final ML evidence manifest from checked-in and local artifacts."""
from __future__ import annotations

import json
import platform
import subprocess
import hashlib
from pathlib import Path

import numpy as np
import sklearn
from PIL import __version__ as pillow_version

from .ml_final_backup import sha256


def git_record(root: Path, path: Path) -> dict:
    """Hash the bytes Git stores, including its configured clean filters."""
    relative = path.relative_to(root).as_posix()
    blob = subprocess.check_output(['git', 'hash-object', '-w', '--path', relative, str(path)], cwd=root, text=True).strip()
    data = subprocess.check_output(['git', 'cat-file', 'blob', blob], cwd=root)
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


SOURCE_FILES = [
    "docs/ML_FINAL_RESULTS.md", "docs/ML_EXPERIMENTS.md", "docs/ML_ROADMAP.md",
    "docs/ML_DEPLOYMENT.md", "docs/APP_FREEZE_CANDIDATE.md", "docs/DEFENSE_DEMO.md",
    "docs/ROADMAP.md", "docs/ml_deployment_summary_20261212.json", "docs/ml_audit_results_20261212.json",
    "README.md", "app.py", "photolab/ml_deployment.py", "photolab/ml_inspect.py",
    "photolab/ml_final_reports.py", "photolab/ml_final_backup.py", "photolab/ml_final_manifest.py",
    "tests/test_ml_deployment.py", "tests/test_ml_app_integration.py", "tests/test_app_smoke.py",
    "tests/test_ml_final_reports.py", "tests/test_ml_final_backup.py",
    "photolab/model_manifests/clustering.json", "photolab/model_manifests/anomaly.json",
    "benchmark/full-catalogue-export-20261210/manifest.json",
    "benchmark/full-fourier-index-20261212/manifest.json",
    "benchmark/ml-scoring-final2-20261212/report.json",
    "benchmark/ml-scoring-final2-20261212/checkpoint.json",
    "benchmark/ml-scoring-final2-20261212/file_ids.npy",
    "benchmark/ml-scoring-final2-20261212/cluster_labels.npy",
    "benchmark/ml-scoring-final2-20261212/anomaly_scores.npy",
    "benchmark/ml-scoring-final2-20261212/representatives.json",
    "benchmark/clustering-20261212/comparison.csv",
    "benchmark/clustering-20261212/ari-audit-final.json",
    "benchmark/clustering-20261212/orientation_results.json",
    "benchmark/clustering-20261212/cluster_photometric_summary.csv",
    "benchmark/clustering-20261212/full_minibatch_fourier_pca32.npz",
    "benchmark/anomaly-corrected-final-20261212/corrected-run/results.json",
    "benchmark/anomaly-corrected-final-20261212/protocol.json",
    "benchmark/autoencoder-study-20261212/report.json",
    "benchmark/autoencoder-study-20261212/method_comparison.csv",
    "benchmark/ml_expert_v1/report-20261210/report.json",
    "benchmark/ml_expert_v1/report-20261210/descriptive.json",
    "benchmark/ml_expert_v1/ratings_1/v000500.csv",
    "benchmark/ml_expert_v1/ratings_1/v000501.csv",
    "../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/pca-32.npz",
    "../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/run.json",
]


def build_manifest(project_root: Path = Path.cwd(), output: Path = Path("docs/ml_final_materials")) -> dict:
    project_root=Path(project_root).resolve()
    output=Path(output)
    if not output.is_absolute():
        output=project_root/output
    generated={}
    for path in sorted(p for p in output.rglob("*") if p.is_file()):
        generated[path.relative_to(project_root).as_posix()]=git_record(project_root, path)
    sources={}
    for relative in SOURCE_FILES:
        path=project_root/relative
        if not path.is_file():
            sources[relative]={"status":"missing"}
        else:
            tracked = subprocess.run(['git', 'ls-files', '--error-unmatch', '--', relative], cwd=project_root, capture_output=True).returncode == 0
            sources[relative]=git_record(project_root, path) if tracked else {"bytes":path.stat().st_size,"sha256":sha256(path)}
    export_manifest=json.loads((project_root/"benchmark/full-catalogue-export-20261210/manifest.json").read_text(encoding="utf-8"))
    index_root=project_root/"benchmark/full-fourier-index-20261212"
    index_manifest_path=index_root/"manifest.json"
    index_manifest=json.loads(index_manifest_path.read_text(encoding="utf-8"))
    search_model_path=project_root/"../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/pca-32.npz"
    search_config_path=project_root/"../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/run.json"
    search_config=json.loads(search_config_path.read_text(encoding="utf-8"))
    index_chunk_errors=[]
    for chunk in index_manifest["chunks"]:
        for file_key,hash_key in (("embedding_file","embedding_sha256"),("ids_file","ids_sha256")):
            path=index_root/chunk[file_key]
            if not path.is_file() or sha256(path)!=chunk[hash_key]:
                index_chunk_errors.append(chunk[file_key])
    sqlite_path=index_root/"catalogue.sqlite3"
    metadata_path=project_root/"benchmark/full-catalogue-export-20261210/metadata.jsonl"
    search_index={"manifest_sha256":sha256(index_manifest_path),
                  "representation_version":index_manifest["representation_version"],
                  "feature_version":index_manifest["feature_version"],
                  "candidate_pool":index_manifest["candidate_pool"],
                  "model_sha256":index_manifest["model_sha256"],
                  "model_source_path":"../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/pca-32.npz",
                  "model_binary_bytes":search_model_path.stat().st_size if search_model_path.is_file() else None,
                  "model_binary_present":search_model_path.is_file(),
                  "model_binary_sha256_matches":search_model_path.is_file() and sha256(search_model_path)==index_manifest["model_sha256"],
                  "model_configuration":{"seed":search_config["seed"],"components":32,
                                         "training_size":search_config["training_size"],
                                         "validation_size":search_config["validation_size"],
                                         "test_size_not_evaluated":search_config["test_size_not_evaluated"],
                                         "query_count":search_config["query_count"],"top_k":search_config["top_k"],
                                         "candidate_sizes":search_config["candidate_sizes"],
                                         "versions":{"python":search_config["python_version"],"numpy":search_config["numpy_version"],"scikit_learn":search_config["sklearn_version"]},
                                         "run_manifest_sha256":sha256(search_config_path)},
                  "source_manifest_sha256":index_manifest["source_manifest_sha256"],
                  "shapes":index_manifest["shapes"],"index_chunks":len(index_manifest["chunks"]),
                  "index_total_bytes":sum(p.stat().st_size for p in index_root.iterdir() if p.is_file()),
                  "build_seconds":index_manifest["build_seconds"],
                  "integrity":{"chunk_hash_mismatches":index_chunk_errors,
                               "sqlite_matches_manifest":sqlite_path.is_file() and sha256(sqlite_path)==index_manifest["catalogue_sqlite_sha256"],
                               "metadata_matches_manifest":metadata_path.is_file() and sha256(metadata_path)==index_manifest["source_metadata_sha256"],
                               "source_manifest_matches_export":index_manifest["source_manifest_sha256"]==sha256(project_root/"benchmark/full-catalogue-export-20261210/manifest.json")}}
    models={}
    for name in ("clustering.json","anomaly.json"):
        manifest_path=project_root/"photolab"/"model_manifests"/name
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        model_name="clustering" if name.startswith("clustering") else "anomaly"
        bundle=project_root/"benchmark/ml-model-bundle-final-20261212"
        artifacts={}
        for key,record in manifest["artifacts"].items():
            binary=bundle/record["file"]
            artifacts[key]={**record,"bytes":binary.stat().st_size if binary.is_file() else None,
                            "present_locally":binary.is_file(),
                            "sha256_verified":binary.is_file() and sha256(binary)==record["sha256"]}
        models[model_name]={"manifest":f"photolab/model_manifests/{name}",
                            "manifest_sha256":git_record(project_root, manifest_path)['sha256'],"model_version":manifest["model_version"],
                            "task":manifest["task"],"feature_version":manifest["feature_version"],
                            "representation_version":manifest["representation_version"],
                            "dimensions":manifest["dimensions"],
                            "preprocessing":manifest.get("preprocessing",{}),
                            "configuration":manifest.get("configuration",{}),
                            "versions":manifest["versions"],"fit_scope":manifest.get("pca_fit_scope"),
                            "artifacts":artifacts}
    backup_manifest=project_root/"benchmark/local-final-backup-20261212/backup_manifest.json"
    backup={"manifest":"benchmark/local-final-backup-20261212/backup_manifest.json",
            "present":backup_manifest.is_file(),
            "manifest_sha256":sha256(backup_manifest) if backup_manifest.is_file() else None}
    backup_search_model=project_root/"benchmark/local-final-backup-20261212/frozen_search_model/fourier-pca32.npz"
    data={"schema_version":1,"closed_on":"2026-12-12",
          "versions":{"python":platform.python_version(),"numpy":np.__version__,"scikit_learn":sklearn.__version__,"pillow":pillow_version},
          "feature_version":models["clustering"]["feature_version"],
          "representation_version":models["clustering"]["representation_version"],
          "frozen_search_index":search_index,"models":models,
          "generated_final_materials":generated,"verified_source_artifacts":sources,
          "local_backup":backup,
          "reproduction_commands":[
              "python -m photolab.ml_final_reports --output docs/ml_final_materials",
              "python -m photolab.ml_final_backup --refresh --destination benchmark/local-final-backup-20261212",
              "python -m photolab.ml_final_backup --verify benchmark/local-final-backup-20261212",
              "python -m photolab.ml_clustering_study --source benchmark/clustering-20261212/representations.npz --raw-dir benchmark/clustering-20261212 --output benchmark/clustering-20261212/ari-audit.json",
              "Anomalies: reproduce only from benchmark/anomaly-corrected-final-20261212/protocol.json and its SHA-256-verified tune/test inputs; the exact scores are retained in corrected-run/results.json.",
              "Autoencoder was not retrained; existing evaluation is documented in docs/ML_EXPERIMENTS.md"
          ],
          "policy":"Scores/tables/figures use existing validated results. No experiment was rerun for this manifest; private source data and binary artifacts remain local."}
    data["acceptance"]={"all_verified_sources_present":all(record.get("status")!="missing" for record in sources.values()),
                        "all_saved_model_sha256_verified":all(record["sha256_verified"] for model in models.values() for record in model["artifacts"].values()),
                        "frozen_retrieval_model_backed_up_and_verified":backup_search_model.is_file() and sha256(backup_search_model)==index_manifest["model_sha256"],
                        "frozen_search_index_integrity_ok":not index_chunk_errors and search_index["integrity"]["sqlite_matches_manifest"] and search_index["integrity"]["metadata_matches_manifest"] and search_index["integrity"]["source_manifest_matches_export"],
                        "local_backup_present":backup["present"]}
    return data


def main() -> int:
    output=Path("docs/ml_final_artifact_manifest.json")
    data=build_manifest()
    output.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(output),"source_count":len(data["verified_source_artifacts"]),
                      "generated_count":len(data["generated_final_materials"]),
                      "missing_sources":[k for k,v in data["verified_source_artifacts"].items() if v.get("status")=="missing"]},ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

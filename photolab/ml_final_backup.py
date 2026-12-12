"""Create a local, checksummed backup of final ML artifacts (never PostgreSQL)."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


SELECTION = {
    "full_fourier_index": Path("benchmark/full-fourier-index-20261212"),
    "model_bundle": Path("benchmark/ml-model-bundle-final-20261212"),
    "full_catalogue_scores": Path("benchmark/ml-scoring-final2-20261212"),
    "clustering_study": Path("benchmark/clustering-20261212"),
    "corrected_anomaly_study": Path("benchmark/anomaly-corrected-final-20261212"),
    "autoencoder_study": Path("benchmark/autoencoder-study-20261212"),
}
EXPERT_SUMMARIES = (
    Path("benchmark/ml_expert_v1/report-20261210/report.json"),
    Path("benchmark/ml_expert_v1/report-20261210/descriptive.json"),
    Path("benchmark/ml_expert_v1/report-20261210/summary.csv"),
    Path("benchmark/ml_expert_v1/report-20261210/rating_distribution.csv"),
)
FROZEN_SEARCH_FILES = {
    "fourier_pca32_model": Path("../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/pca-32.npz"),
    "fourier_pca32_configuration": Path("../PhotometryLab/experiments/runs/fourier-pca-100q-final2-20261207/run.json"),
}


def sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def create_backup(project_root: Path, destination: Path) -> dict:
    project_root=Path(project_root).resolve()
    destination=Path(destination)
    if not destination.is_absolute():
        destination=project_root/destination
    destination=destination.resolve()
    if destination.exists():
        raise FileExistsError(f"Kopia już istnieje; nie nadpisano: {destination}")
    missing=[str(project_root/p) for p in (*SELECTION.values(),*EXPERT_SUMMARIES,*FROZEN_SEARCH_FILES.values()) if not (project_root/p).exists()]
    if missing:
        raise FileNotFoundError("Brakuje wymaganych artefaktów źródłowych: "+", ".join(missing))
    destination.mkdir(parents=True)
    for key,source in SELECTION.items():
        shutil.copytree(project_root/source,destination/key,copy_function=shutil.copy2)
    expert_target=destination/"expert_aggregate_only"
    expert_target.mkdir()
    for source in EXPERT_SUMMARIES:
        shutil.copy2(project_root/source,expert_target/source.name)
    search_target=destination/"frozen_search_model"
    search_target.mkdir()
    for key,source in FROZEN_SEARCH_FILES.items():
        filename="fourier-pca32.npz" if key.endswith("model") else "run.json"
        shutil.copy2(project_root/source,search_target/filename)
    files=[]
    for path in sorted(p for p in destination.rglob("*") if p.is_file()):
        files.append({"path":path.relative_to(destination).as_posix(),"bytes":path.stat().st_size,"sha256":sha256(path)})
    try:
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=project_root,text=True).strip()
    except (OSError,subprocess.CalledProcessError):
        commit=None
    index_manifest=json.loads((project_root/"benchmark/full-fourier-index-20261212/manifest.json").read_text(encoding="utf-8"))
    search_model=search_target/"fourier-pca32.npz"
    if sha256(search_model)!=index_manifest["model_sha256"]:
        raise ValueError("SHA-256 zamrożonego modelu retrieval nie zgadza się z manifestem indeksu.")
    if sha256(search_model)!=index_manifest["model_sha256"]:
        raise ValueError("SHA-256 zamrożonego modelu retrieval nie zgadza się z manifestem indeksu.")
    manifest={"schema_version":1,"source_commit":commit,"files":files,
              "file_count":len(files),"total_bytes":sum(item["bytes"] for item in files),
              "frozen_retrieval_model":{"path":"frozen_search_model/fourier-pca32.npz",
                                        "sha256":sha256(search_model),
                                        "sha256_matches_index_manifest":sha256(search_model)==index_manifest["model_sha256"],
                                        "configuration_path":"frozen_search_model/run.json",
                                        "configuration_sha256":sha256(search_target/"run.json")},
              "postgresql_database_copied":False,
              "expert_data":"Aggregate reports only; individual rating records and pair data are excluded.",
              "restore":"Copy the required artifact directory into benchmark/ and verify every file against this manifest.",
              "verification_command":"python -m photolab.ml_final_backup --verify <backup-path>"}
    (destination/"backup_manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return manifest


def refresh_backup(project_root: Path, destination: Path) -> dict:
    """Refresh an existing task backup after metadata-only corrections."""
    project_root=Path(project_root).resolve()
    destination=Path(destination)
    if not destination.is_absolute():
        destination=project_root/destination
    destination=destination.resolve()
    if not destination.is_dir():
        raise FileNotFoundError(f"Nie istnieje katalog kopii do odświeżenia: {destination}")
    for key,source in SELECTION.items():
        shutil.copytree(project_root/source,destination/key,copy_function=shutil.copy2,dirs_exist_ok=True)
    expert_target=destination/"expert_aggregate_only"
    expert_target.mkdir(exist_ok=True)
    for source in EXPERT_SUMMARIES:
        shutil.copy2(project_root/source,expert_target/source.name)
    search_target=destination/"frozen_search_model"
    search_target.mkdir(exist_ok=True)
    for key,source in FROZEN_SEARCH_FILES.items():
        filename="fourier-pca32.npz" if key.endswith("model") else "run.json"
        shutil.copy2(project_root/source,search_target/filename)
    files=[{"path":path.relative_to(destination).as_posix(),"bytes":path.stat().st_size,"sha256":sha256(path)}
           for path in sorted(p for p in destination.rglob("*") if p.is_file() and p.name!="backup_manifest.json")]
    try:
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=project_root,text=True).strip()
    except (OSError,subprocess.CalledProcessError):
        commit=None
    index_manifest=json.loads((project_root/"benchmark/full-fourier-index-20261212/manifest.json").read_text(encoding="utf-8"))
    search_model=search_target/"fourier-pca32.npz"
    manifest={"schema_version":1,"source_commit":commit,"files":files,"file_count":len(files),
              "total_bytes":sum(item["bytes"] for item in files),"postgresql_database_copied":False,
              "frozen_retrieval_model":{"path":"frozen_search_model/fourier-pca32.npz",
                                        "sha256":sha256(search_model),
                                        "sha256_matches_index_manifest":sha256(search_model)==index_manifest["model_sha256"],
                                        "configuration_path":"frozen_search_model/run.json",
                                        "configuration_sha256":sha256(search_target/"run.json")},
              "expert_data":"Aggregate reports only; individual rating records and pair data are excluded.",
              "restore":"Copy the required artifact directory into benchmark/ and verify every file against this manifest.",
              "verification_command":"python -m photolab.ml_final_backup --verify <backup-path>"}
    (destination/"backup_manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return manifest


def verify_backup(destination: Path) -> tuple[bool,list[str]]:
    destination=Path(destination)
    manifest=json.loads((destination/"backup_manifest.json").read_text(encoding="utf-8"))
    errors=[]
    for record in manifest["files"]:
        path=destination/record["path"]
        if not path.is_file():
            errors.append(f"missing: {record['path']}")
        elif path.stat().st_size != record["bytes"] or sha256(path) != record["sha256"]:
            errors.append(f"checksum mismatch: {record['path']}")
    if "frozen_retrieval_model" in manifest and not manifest["frozen_retrieval_model"].get("sha256_matches_index_manifest",False):
        errors.append("frozen retrieval model hash does not match the index manifest")
    return not errors,errors


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination",type=Path,default=Path("benchmark/local-final-backup-20261212"))
    parser.add_argument("--verify",type=Path)
    parser.add_argument("--refresh",action="store_true",help="Update an existing backup with current local artifacts.")
    args=parser.parse_args(argv)
    if args.verify:
        ok,errors=verify_backup(args.verify)
        print(json.dumps({"valid":ok,"errors":errors},ensure_ascii=False))
        return 0 if ok else 1
    manifest=(refresh_backup if args.refresh else create_backup)(Path.cwd(),args.destination)
    print(json.dumps({"files":manifest["file_count"],"bytes":manifest["total_bytes"],
                      "destination":str(args.destination)},ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

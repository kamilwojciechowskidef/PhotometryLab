import csv
import json

import numpy as np
import pytest

from photolab.ml_fourier_pca import run_experiment
from photolab.ml_pipeline import fit_index, save_index
from photolab.ml_split import _digest
from photolab.ml_validation_comparison import load_inputs, run


def test_test_partition_uses_all_splits_without_refitting(tmp_path, monkeypatch):
    base = {"training_ids": np.array([1]), "validation_ids": np.array([2]),
            "test_ids": np.array([3])}
    rows = [dict(file_id=i, feature_digest=str(i)) for i in (1, 2, 3)]
    monkeypatch.setattr("photolab.ml_validation_comparison.load_inputs", lambda *a: (rows, base, {}))
    monkeypatch.setattr("photolab.ml_validation_comparison._digest", lambda _: "hash")
    def compare(arrays, **kwargs):
        assert arrays["training_ids"].tolist() == [1, 2]
        assert arrays["validation_ids"].tolist() == [3]
        item = dict(query_file_id=3, candidate_recall_top_k=1.0, reranked_recall_top_k=1.0,
                    retrieved_candidates=2, lookup_seconds=0.0, rerank_seconds=0.0,
                    policy_query_missing_product_metadata=1, policy_same_product=0)
        return [], [dict(item, method="PCA"), dict(item, method="LSH")]
    def fourier(arrays, models, **kwargs):
        assert arrays["validation_ids"].tolist() == [3]
        return [], [dict(query_file_id=3, recall_top_k=1.0, reranked_recall_top_k=1.0,
                         retrieved_candidates=2, lookup_seconds=0.0, rerank_seconds=0.0)]
    monkeypatch.setattr("photolab.ml_validation_comparison.compare_retrieval", compare)
    monkeypatch.setattr("photolab.ml_validation_comparison.compare_fourier", fourier)
    with pytest.raises(ValueError, match="Frozen test protocol"):
        run(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "bad", partition="test", query_count=1)
    report = run(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "out", partition="test")
    assert report["corpus_size"] == 3
    assert base["validation_ids"].tolist() == [2]
    assert report["partition"] == "test"


def test_verified_comparison_and_provenance_rejection(tmp_path, monkeypatch):
    source, split, artifact, fourier, output = [tmp_path / name for name in
                                                 ("source", "split", "artifact", "fourier", "output")]
    source.mkdir()
    split.mkdir()
    (source / "manifest.json").write_text("{}", encoding="utf-8")
    ids = np.arange(20)
    vectors = np.random.default_rng(42).random((20, 684), dtype=np.float32)
    labels = ["train"] * 12 + ["validation"] * 4 + ["test"] * 4
    rows = [dict(file_id=int(i), feature_digest=str(i), manufacturer="m", catalogue_number=str(i))
            for i in ids]
    monkeypatch.setattr("photolab.ml_validation_comparison.load_export", lambda _: (rows, vectors))
    assignments = [dict(file_id=int(i), feature_digest=str(i), split=labels[i], group=int(i)) for i in ids]
    assignment_file = split / "assignments.jsonl"
    assignment_file.write_text("\n".join(json.dumps(a) for a in assignments), encoding="utf-8")
    (split / "manifest.json").write_text(json.dumps({"schema_version": 1,
        "source_manifest_sha256": _digest(source / "manifest.json"),
        "assignments_sha256": _digest(assignment_file)}), encoding="utf-8")
    base = fit_index(ids, [str(i) for i in ids], vectors, components=2, split_labels=np.array(labels))
    save_index(artifact, base, source="synthetic")
    (artifact / "run.json").write_text(json.dumps({
        "source_manifest_sha256": _digest(source / "manifest.json"),
        "split_manifest_sha256": _digest(split / "manifest.json")}), encoding="utf-8")
    run_experiment(artifact, fourier, dimensions=(2,),
                   query_count=2, top_k=2, candidate_sizes=(3,))
    # Construct a 32-dimensional embedding from the same model for a small synthetic corpus.
    model_path = fourier / "pca-2.npz"
    with np.load(model_path, allow_pickle=False) as data:
        model = {k: data[k] for k in data.files}
    model["embedding"] = np.pad(model["embedding"], ((0, 0), (0, 30)))
    model["components"] = np.pad(model["components"], ((0, 30), (0, 0)))
    np.savez_compressed(fourier / "pca-32.npz", **model)
    report_path = fourier / "run.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["model_sha256"]["32"] = _digest(fourier / "pca-32.npz")
    report_path.write_text(json.dumps(report), encoding="utf-8")
    result = run(source, split, artifact, fourier, output, query_count=2, pool=3, top_k=2)
    assert result["corpus_size"] == 16
    assert set(result["recall"]) == {"PCA", "LSH", "Fourier-PCA-32"}
    assert len((output / "per_query.csv").read_text().splitlines()) == 7
    with (output / "per_query.csv").open(encoding="utf-8", newline="") as handle:
        measured = list(csv.DictReader(handle))
    assert all(row["recall_top_k"] == row["reranked_recall_top_k"] for row in measured)
    assert all(float(row["rerank_seconds"]) >= 0 for row in measured)
    with pytest.raises(FileExistsError):
        run(source, split, artifact, fourier, output, query_count=2, pool=3, top_k=2)
    with (fourier / "pca-32.npz").open("ab") as handle:
        handle.write(b"tamper")
    with pytest.raises(ValueError, match="provenance"):
        load_inputs(source, split, artifact, fourier)

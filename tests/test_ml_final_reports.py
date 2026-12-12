import csv
from pathlib import Path
import xml.etree.ElementTree as ET

from photolab.ml_final_reports import build


def test_final_materials_are_consistent_and_renderable(tmp_path):
    manifest = build(tmp_path)
    assert "tables/grupowanie.csv" in manifest
    assert "figures/f1_anomalii.png" in manifest
    with (tmp_path / "tables" / "grupowanie.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert len(rows) == 9
    hdb_weighted = next(row for row in rows if row["Metoda"] == "HDBSCAN" and row["Reprezentacja"] == "Ważone 684D")
    assert hdb_weighted["Status"] == "przerwano — brak wyniku"
    hdb_fourier = next(row for row in rows if row["Metoda"] == "HDBSCAN" and row["Reprezentacja"].startswith("Fourier"))
    assert hdb_fourier["Punkty uwzględnione silhouette (n)"] == "1046"
    for path in (tmp_path / "figures").glob("*.svg"):
        ET.parse(path)
    for path in (tmp_path / "figures").glob("*.png"):
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    if (Path("benchmark/clustering-20261212/representations.npz").is_file() and
            Path("benchmark/ml-scoring-final2-20261212/cluster_labels.npy").is_file()):
        assert "figures/rzut_pca_klastry.svg" in manifest

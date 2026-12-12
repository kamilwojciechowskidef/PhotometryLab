"""Rebuild thesis tables and publication figures from audited aggregate results.

No experiment, model fit, database access, or source-data export is performed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import sklearn


CLUSTERING = [
    ("KMeans", "Ważone 684D", 6.04, .298, 8, 0, 522, 2693, .811, .794),
    ("KMeans", "PCA-32", .23, .318, 8, 0, 524, 3179, .929, .855),
    ("KMeans", "Fourier-PCA-32", .24, .391, 8, 0, 479, 3061, .943, .920),
    ("MiniBatchKMeans", "Ważone 684D", .63, .359, 8, 0, 359, 3827, .674, .628),
    ("MiniBatchKMeans", "PCA-32", .26, .315, 8, 0, 705, 3212, .683, .695),
    ("MiniBatchKMeans", "Fourier-PCA-32", .17, .355, 8, 0, 519, 3213, .837, .662),
    ("HDBSCAN", "PCA-32", 3.56, .303, 27, 50.9, 62, 1931, None, .787),
    ("HDBSCAN", "Fourier-PCA-32", 3.24, .452, 46, 47.6, 60, 713, None, .763),
    ("HDBSCAN", "Ważone 684D", None, None, None, None, None, None, None, None),
]
ANOMALIES = [
    ("Ważone 684D", "Isolation Forest", .669, .609, .588, .870, .702, .402, .148),
    ("Ważone 684D", "LOF novelty", .713, .649, .655, .757, .702, .523, .278),
    ("PCA-32", "Isolation Forest", .661, .638, .552, .911, .688, .361, .080),
    ("PCA-32", "LOF novelty", .675, .616, .564, .876, .686, .108, .069),
    ("Fourier-PCA-32", "Isolation Forest", .718, .651, .606, .945, .739, .306, .085),
    ("Fourier-PCA-32", "LOF novelty", .632, .567, .570, .886, .694, .092, .063),
]
AUTOENCODER = [
    ("PCA-32", .326, .001323, 1.000, .697, .918, .00122, 6.73),
    ("Fourier-PCA-32", .304, .000671, 1.000, .784, .951, .00079, 13.97),
    ("Autoencoder-32", 61.336, .522532, .940, .718, .915, .00126, 16.88),
]
EXPERT = [
    ("Ranking klasyczny", 224, 48, 2.555555555555556, 2.367361111111111, 2.7312500000000006),
    ("Fourier-PCA-32", 224, 48, 2.555555555555556, 2.367352430555555, 2.7305555555555556),
    ("LSH", 172, 48, 2.3652777777777776, 2.1249913194444444, 2.5878559027777777),
]
RATINGS = [(0, 147), (1, 62), (2, 76), (3, 215)]
FULL_CLUSTERS = [56720, 118455, 73669, 35254, 42131, 64301, 32400, 18483]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_csv(path: Path, header: list[str], rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(header)
        writer.writerows([[format(value, ".12g").replace(".", ",") if isinstance(value, float) else value
                           for value in row] for row in rows])


def _draw_chart_png(path: Path, title: str, labels: list[str], series: list[tuple[str, list[float]]],
                    *, maximum: float, x_label: str, colors: list[str] | None = None) -> None:
    from PIL import Image, ImageDraw, ImageFont

    width, height, scale = 1500, max(650, 170 + 95 * len(labels)), 2
    image = Image.new("RGB", (width * scale, height * scale), "white")
    draw = ImageDraw.Draw(image)
    try:
        regular = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 23 * scale)
        bold = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 29 * scale)
    except OSError:
        regular, bold = ImageFont.load_default(), ImageFont.load_default()
    margin_left, margin_right, top, bottom = 380, 100, 110, 100
    plot_width = width - margin_left - margin_right
    plot_height = height - top - bottom
    def xy(x, y): return int(x * scale), int(y * scale)
    draw.text(xy(margin_left, 26), title, fill="#142333", font=bold)
    draw.text(xy(margin_left, height - 60), x_label, fill="#334155", font=regular)
    for tick in range(6):
        value = maximum * tick / 5
        x = margin_left + plot_width * tick / 5
        draw.line([xy(x, top), xy(x, height - bottom)], fill="#d9e1ea", width=2 * scale)
        draw.text(xy(x - 24, height - bottom + 12), f"{value:g}", fill="#526170", font=regular)
    group_height = plot_height / len(labels)
    bar_count = len(series)
    bar_h = min(28, group_height / (bar_count + .7))
    palette = colors or ["#21618c", "#e67e22", "#178f75", "#a23b72"]
    for row_i, label in enumerate(labels):
        cy = top + row_i * group_height + group_height / 2
        draw.text(xy(margin_left - 22, cy - 14), label, fill="#1f2937", font=regular, anchor="rm")
        for s_i, (series_name, values) in enumerate(series):
            v = values[row_i]
            y0 = cy + (s_i - (bar_count - 1) / 2) * (bar_h + 5)
            x1 = margin_left + max(0, v) / maximum * plot_width
            draw.rounded_rectangle([xy(margin_left, y0), xy(x1, y0 + bar_h)], radius=4 * scale,
                                   fill=palette[s_i % len(palette)])
            draw.text(xy(x1 + 8, y0 - 1), f"{v:g}", fill="#263645", font=regular)
    legend_y = height - 25
    cursor = margin_left
    for s_i, (name, _) in enumerate(series):
        draw.rectangle([xy(cursor, legend_y - 4), xy(cursor + 20, legend_y + 15)], fill=palette[s_i % len(palette)])
        draw.text(xy(cursor + 30, legend_y - 7), name, fill="#263645", font=regular)
        cursor += min(400, 50 + len(name) * 13)
    image.resize((width, height), Image.Resampling.LANCZOS).save(path, dpi=(300, 300))


def _write_svg(path: Path, title: str, labels: list[str], series: list[tuple[str, list[float]]],
               *, maximum: float, x_label: str, colors: list[str] | None = None) -> None:
    width, height = 1200, max(520, 135 + 78 * len(labels))
    left, right, top, bottom = 320, 70, 88, 85
    plot_width, plot_height = width - left - right, height - top - bottom
    palette = colors or ["#21618c", "#e67e22", "#178f75", "#a23b72"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
             f'<title id="title">{title}</title><desc id="desc">{x_label}; wartości w legendzie, etykiety serii i kategorie opisane na wykresie.</desc>',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{left}" y="42" font-family="Arial,sans-serif" font-size="25" font-weight="bold" fill="#142333">{title}</text>']
    for tick in range(6):
        value = maximum * tick / 5
        x = left + plot_width * tick / 5
        parts += [f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height-bottom}" stroke="#d9e1ea"/>',
                  f'<text x="{x:.1f}" y="{height-bottom+24}" text-anchor="middle" font-family="Arial" font-size="15" fill="#526170">{value:g}</text>']
    group_height = plot_height / len(labels)
    bar_h = min(24, group_height / (len(series) + .6))
    for ri, label in enumerate(labels):
        cy = top + ri * group_height + group_height / 2
        parts.append(f'<text x="{left-12}" y="{cy+5:.1f}" text-anchor="end" font-family="Arial" font-size="17" fill="#1f2937">{label}</text>')
        for si, (name, values) in enumerate(series):
            value = values[ri]
            y = cy + (si - (len(series)-1)/2) * (bar_h + 4)
            bw = max(0, value) / maximum * plot_width
            parts.append(f'<rect x="{left}" y="{y:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="3" fill="{palette[si%len(palette)]}"/>')
            parts.append(f'<text x="{left+bw+7:.1f}" y="{y+bar_h-3:.1f}" font-family="Arial" font-size="15" fill="#263645">{value:g}</text>')
    parts.append(f'<text x="{left}" y="{height-18}" font-family="Arial" font-size="16" fill="#334155">{x_label}</text>')
    legend_y, cursor = height - 18, left + 440
    for si, (name, _) in enumerate(series):
        parts.append(f'<rect x="{cursor}" y="{legend_y-13}" width="16" height="14" fill="{palette[si%len(palette)]}"/><text x="{cursor+23}" y="{legend_y}" font-family="Arial" font-size="15" fill="#263645">{name}</text>')
        cursor += 115 + len(name) * 9
    path.write_text("\n".join(parts + ["</svg>"]), encoding="utf-8")


def _write_saved_pca_scatter(output: Path) -> bool:
    """Plot the already-saved 32D embeddings and full-catalogue assignments; fit nothing."""
    source = Path("benchmark/clustering-20261212/representations.npz")
    score_ids_path = Path("benchmark/ml-scoring-final2-20261212/file_ids.npy")
    score_labels_path = Path("benchmark/ml-scoring-final2-20261212/cluster_labels.npy")
    if not all(path.is_file() for path in (source, score_ids_path, score_labels_path)):
        return False
    from PIL import Image, ImageDraw, ImageFont
    with np.load(source, allow_pickle=False) as data:
        ids = data["file_ids"].astype(np.int64)
        points = data["fourier_pca32"][:, :2].astype(np.float64)
    full_ids = np.load(score_ids_path, mmap_mode="r", allow_pickle=False)
    full_labels = np.load(score_labels_path, mmap_mode="r", allow_pickle=False)
    positions = np.searchsorted(full_ids, ids)
    if np.any(positions >= len(full_ids)) or not np.array_equal(full_ids[positions], ids):
        raise ValueError("Nie udało się uzgodnić ID zapisanych embeddingów i etykiet katalogu.")
    labels = np.asarray(full_labels[positions], dtype=np.int16)
    width, height, left, right, top, bottom = 1500, 1220, 105, 80, 115, 115
    colors = ["#21618c", "#e67e22", "#178f75", "#a23b72", "#c0392b", "#7d6608", "#5b2c6f", "#566573"]
    xmin,xmax = float(points[:,0].min()),float(points[:,0].max())
    ymin,ymax = float(points[:,1].min()),float(points[:,1].max())
    xspan=max(xmax-xmin,1e-12); yspan=max(ymax-ymin,1e-12)
    def pos(x,y):
        return (left+(x-xmin)/xspan*(width-left-right), height-bottom-(y-ymin)/yspan*(height-top-bottom))
    image = Image.new("RGB",(width,height),"white")
    draw = ImageDraw.Draw(image)
    try:
        font=ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf",20)
        bold=ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf",28)
    except OSError:
        font=bold=ImageFont.load_default()
    draw.text((left,30),"Pierwsze dwa wymiary Fourier-PCA-32 według przypisania klastra",fill="#142333",font=bold)
    draw.rectangle((left,top,width-right,height-bottom),outline="#64748b",width=2)
    draw.text((left+8,height-bottom+18),f"Składowa 1 (bezwymiarowa): {xmin:.3g} … {xmax:.3g}",fill="#334155",font=font)
    y_label=Image.new("RGBA",(300,42),(255,255,255,0))
    ImageDraw.Draw(y_label).text((4,4),"Składowa 2 (bezwymiarowa)",fill="#334155",font=font)
    y_label=y_label.rotate(90,expand=True)
    image.paste(y_label,(16,int(top+(height-top-bottom-y_label.height)/2)),y_label)
    rgb=[tuple(bytes.fromhex(c[1:])) for c in colors]
    for (x,y),label in zip(points,labels):
        px,py=pos(x,y); col=rgb[int(label)%len(rgb)]
        draw.ellipse((px-3,py-3,px+3,py+3),fill=col)
    for i,color in enumerate(colors):
        x=left+i*155; y=height-50
        draw.ellipse((x,y,x+14,y+14),fill=color)
        draw.text((x+22,y-4),f"Klaster {i}",fill="#273746",font=font)
    image.save(output / "rzut_pca_klastry.png",dpi=(300,300))
    # Keep vector export compact by retaining all 12k points as tiny circles.
    plot_w,plot_h=width-left-right,height-top-bottom
    circles=[]
    for (x,y),label in zip(points,labels):
        px,py=pos(x,y)
        circles.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="2.3" fill="{colors[int(label)%8]}"/>')
    legend="".join(f'<text x="{left+i*155+23}" y="{height-37}" font-family="Arial" font-size="17">Klaster {i}</text>' for i in range(8))
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img" aria-labelledby="title desc"><title id="title">Pierwsze dwa wymiary Fourier-PCA-32</title><desc id="desc">12 000 zapisanych kształtów pokolorowanych według etykiety MiniBatchKMeans z pełnego katalogu. Składowa 2 obejmuje {ymin:.3g} do {ymax:.3g}.</desc><rect width="100%" height="100%" fill="white"/><text x="{left}" y="42" font-family="Arial" font-size="27" font-weight="bold">Pierwsze dwa wymiary Fourier-PCA-32 według przypisania klastra</text><rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" fill="none" stroke="#64748b"/><text x="{left}" y="{height-83}" font-family="Arial" font-size="17">Składowa 1 (bezwymiarowa): {xmin:.3g} … {xmax:.3g}</text><text transform="translate(32 {top+plot_h/2}) rotate(-90)" text-anchor="middle" font-family="Arial" font-size="17">Składowa 2 (bezwymiarowa)</text>',*circles,legend,'</svg>']
    (output / "rzut_pca_klastry.svg").write_text("\n".join(svg),encoding="utf-8")
    return True


def build(output: Path) -> dict:
    tables, figures = output / "tables", output / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    write_csv(tables / "grupowanie.csv",
              ["Status", "Metoda", "Reprezentacja", "Próba dopasowania (n)", "Próba silhouette (n)",
               "Punkty uwzględnione silhouette (n)", "Czas dopasowania (s)", "Liczba klastrów",
               "Silhouette", "Udział szumu (%)", "Najmniejszy klaster (n)", "Największy klaster (n)",
               "ARI inne ziarno", "ARI podpr\u00f3ba 80%"],
              [("przerwano — brak wyniku" if t is None else "wykonano",m,r,12000,
                None if t is None else 2000,
                None if t is None else 988 if m=="HDBSCAN" and r=="PCA-32" else 1046 if m=="HDBSCAN" else 2000,
                t,k,s,n,lo,hi,a,b) for m,r,t,s,k,n,lo,hi,a,b in CLUSTERING])
    write_csv(tables / "anomalia_syntetyczna.csv",
              ["Trening normalny (n)", "Test łącznie (n)", "Reprezentacja", "Detektor", "ROC-AUC", "Average Precision", "Precision", "Recall", "F1",
               "Dopasowanie (s)", "Scoring testu (s)"], [(7104,5090,*row) for row in ANOMALIES])
    write_csv(tables / "orientacja_klastrowania.csv",
              ["Reprezentacja", "Liczba kształtów (n)", "ARI po niezależnym obrocie C", "Zmienione etykiety (%)"],
              [("Ważone 684D",12000,.923,15.2),("PCA-32",12000,.909,15.5),
               ("Fourier-PCA-32",12000,1.0,0.0)])
    write_csv(tables / "test_wyszukiwania.csv",
              ["Metoda zamrożona", "Pula kandydatów (n)", "Zapytania testowe (n)", "Pełny top-10 odzyskany (n)", "Recall@10", "Zakres"],
              [("Fourier-PCA-32 + ranking dokładny",2000,100,100,1.0,"Nowe zapytania grupowo odseparowane; ta sama populacja źródłowa")])
    write_csv(tables / "oceny_eksperckie.csv",
              ["Metoda", "Pozycje top-10 ocenione (n)", "Zapytania z ocenami top-10 (n)",
               "Średnia ocena obserwowanych pozycji top-10 (0–3)", "Bootstrap 2,5%", "Bootstrap 97,5%"], EXPERT)
    write_csv(tables / "rozkład_ocen.csv", ["Ocena (0–3)", "Liczba par (n)"], RATINGS)
    write_csv(tables / "autoencoder.csv",
              ["Trening (n)", "Zapytania walidacyjne (n)", "Oceny (n)", "Metoda", "Dopasowanie (s)", "RMSE reprezentacji (warto\u015b\u0107 z raportu)", "Recall@10, pula 2000",
               "Spearman ocen", "AUC ocena \u22652", "Inferencja 50 zapyta\u0144 (s)", "Transformacja 441 413 kszta\u0142t\u00f3w (s)"],
              [(6768,50,500,*row) for row in AUTOENCODER])
    write_csv(tables / "klastry_pelnego_katalogu.csv",
              ["ID klastra", "Liczba kształtów (n)"], list(enumerate(FULL_CLUSTERS)))
    write_csv(tables / "wydajnosc_wyszukiwania.csv",
              ["Przepływ", "Liczba zapytań (n)", "Mediana czasu (s)", "p95 (s)", "Maksimum (s)", "Uwagi"],
              [("Ranking klasyczny, pełna fotometria",20,98.322,119.108,121.066,"Read-only; jeden lokalny przebieg"),
               ("Fourier-PCA-32, pula 2000",20,2.079,2.996,3.034,"Odrębny przebieg; cache i kolejność różne")])
    write_csv(tables / "scoring_pelnego_katalogu.csv",
              ["Liczba kształtów (n)", "Rozmiar partii (n)", "Czas (s)", "Peak RSS (B)", "Zgodność etykiet (%)", "Wartości ponad próg syntetyczny (n)"],
              [(441413,512,46.0745152,211808256,100,278462)])

    charts = [
        ("rozkład_ocen", "Rozkład 500 ocen eksperckich", [str(x) for x,_ in RATINGS],
         [("Liczba par (n)",[n for _,n in RATINGS])], 250, "Liczba ocenionych par (n)"),
        ("oceny_top10", "Średnia ocena obserwowanych pozycji top-10", [x[0] for x in EXPERT],
         [("Ocena (0–3)",[x[3] for x in EXPERT])], 3, "Średnia ocena (0–3)"),
        ("silhouette_grupowanie", "Silhouette na wspólnej próbie (n=2 000)",
         ["KMeans · 684D","KMeans · PCA-32","KMeans · Fourier-32","MiniBatch · 684D","MiniBatch · PCA-32","MiniBatch · Fourier-32","HDBSCAN · PCA-32","HDBSCAN · Fourier-32"],
         [("Silhouette",[.298,.318,.391,.359,.315,.355,.303,.452])], .5, "Silhouette (szum HDBSCAN wykluczony)"),
        ("f1_anomalii", "Wykrywanie kontrolowanych zaburzeń — test", [f"{m} · {r}" for r,m,*_ in ANOMALIES],
         [("F1",[x[6] for x in ANOMALIES])], 1, "F1 (próg wybrany wyłącznie na tune)"),
        ("rozmiary_klastrow", "Liczebność klastrów w eksporcie 441 413 kształtów", [f"Klaster {i}" for i in range(8)],
         [("Liczba kształtów (n)",FULL_CLUSTERS)], 130000, "Liczba kształtów (n)"),
        ("ae_porownanie", "Porównanie reprezentacji (n=50 zapytań; 500 ocen)", [x[0] for x in AUTOENCODER],
         [("Recall@10",[x[3] for x in AUTOENCODER]),("Spearman",[x[4] for x in AUTOENCODER])], 1, "Wartość metryki (bez jednostki)"),
    ]
    for filename,title,labels,series,maximum,x_label in charts:
        _write_svg(figures / f"{filename}.svg",title,labels,series,maximum=maximum,x_label=x_label)
        _draw_chart_png(figures / f"{filename}.png",title,labels,series,maximum=maximum,x_label=x_label)
    if _write_saved_pca_scatter(figures):
        pass

    self_manifest=output / "manifest.json"
    files = sorted(p for p in output.rglob("*") if p.is_file() and p != self_manifest)
    return {p.relative_to(output).as_posix(): {"sha256":sha256(p),"bytes":p.stat().st_size} for p in files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("docs/ml_final_materials"))
    args = parser.parse_args(argv)
    manifest = build(args.output)
    report = {"schema_version":1,"generated_by":"photolab.ml_final_reports",
              "reproduction":"python -m photolab.ml_final_reports --output docs/ml_final_materials",
              "data_source":"Zatwierdzone agregaty z docs/ML_EXPERIMENTS.md, docs/ml_deployment_summary_20261212.json i benchmark/ml_expert_v1/report-20261210/report.json; bez dopasowania modeli i dostępu do bazy.",
              "versions":{"python":platform.python_version(),"numpy":np.__version__,"scikit_learn":sklearn.__version__},
              "files":manifest}
    (args.output / "manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(args.output),"files":len(manifest),"manifest":"manifest.json"},ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

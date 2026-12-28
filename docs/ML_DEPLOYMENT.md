# Integracja zapisanych modeli ML

## Zakres

Aplikacja używa dwóch odrębnych zestawów: MiniBatchKMeans na Fourier-PCA-32 do klasteryzacji i Isolation Forest na własnej Fourier-PCA-32 do statystycznej nietypowości. Każdy PCA został dopasowany w swoim zadaniu; nie jest współdzielony z retrieval ani autoencoderem. Artefakty Joblib, eksport pełnego katalogu, wynik scoringu i identyfikatory reprezentantów pozostają lokalne w `benchmark/`. W Git są manifesty `photolab/model_manifests/*.json` z wersjami, preprocessingiem, konfiguracją i sumami SHA-256 modeli.

Loader weryfikuje manifesty względem plików w Git, hashuje modele przed deserializacją, sprawdza typ i wymiar modeli oraz wymaga zgodnych wersji Python, NumPy i scikit-learn. Nie trenuje modeli podczas uruchomienia Streamlit. Skoring nie zmienia PostgreSQL, statusów jakości, indeksu, klasycznego wyszukiwania ani zamrożonej puli Fourier-PCA-32 2000.

## Odtworzenie modeli z lokalnych artefaktów badawczych

Użyj pustego, nowego katalogu bundle. Polecenie sprawdza projekcję i etykiety MiniBatchKMeans względem surowych wyników, a PCA/IF odtwarza zamrożoną punktację testową przed zapisaniem manifestów:

```powershell
..\PhotometryLab\.venv\Scripts\python.exe -m photolab.ml_deployment package `
  --cluster-sample benchmark/clustering-20261212/representations.npz `
  --anomaly-roots benchmark/anomaly-corrected-final-20261212/roots.npz `
  --anomaly-protocol benchmark/anomaly-corrected-final-20261212/protocol.json `
  --anomaly-results benchmark/anomaly-corrected-final-20261212/corrected-run/results.json `
  --cluster-results benchmark/clustering-20261212/kmeans_results.json `
  --output benchmark/ml-model-bundle-v1 `
  --manifest-dir photolab/model_manifests
```

Pliki modelu trafią do `benchmark/ml-model-bundle-v1/`; manifesty zostaną zapisane równolegle w tym katalogu i w śledzonym `photolab/model_manifests/`. Nie dodawaj katalogu bundle do Git.

## Pełny scoring i checkpoint

```powershell
..\PhotometryLab\.venv\Scripts\python.exe -m photolab.ml_deployment score-export `
  --catalogue benchmark/full-catalogue-export-20261210 `
  --bundle benchmark/ml-model-bundle-final-20261212 `
  --output benchmark/ml-scoring-final2-20261212 `
  --batch-size 512 `
  --reference-labels benchmark/clustering-20261212/full_minibatch_fourier_pca32.npz
```

Wyniki są lokalne: `file_ids.npy`, `cluster_labels.npy`, `anomaly_scores.npy`, `representatives.json`, `report.json` i `checkpoint.json`. Każdy checkpoint zamyka ukończone partie i jest powiązany sumą manifestu eksportu, parą manifestów modeli i rozmiarem batcha. Wznowienie z innym eksportem lub modelem kończy się błędem zgodności.

Zagregowane wyniki i sumy kontrolne bez danych źródłowych są wersjonowane w [`ml_deployment_summary_20261212.json`](ml_deployment_summary_20261212.json).

Reprezentanci klastrów są zapisani z `feature_digest` pochodzącym z metadanych eksportu. UI sprawdza aktualny digest fotometrii i ponownie wyznaczoną etykietę klastra przed rysowaniem galerii; niezgodność ukrywa galerię i nie blokuje pozostałych predykcji. Przekroje C jednego wykresu mają wspólne maksimum normalizacji, a podpis zachowuje rzeczywiste ID klastra.

Peak RSS z pełnego score to szczytowy working set procesu Windows (`GetProcessMemoryInfo.PeakWorkingSetSize`), a nie bieżący odczyt RSS. Wartość dla 441 413 kształtów jest zapisana w lokalnym `report.json`; tabele końcowe: [ML_FINAL_RESULTS.md](ML_FINAL_RESULTS.md). Lokalny, sumowany backup modeli, indeksów i wyników, bez bazy oraz surowych ocen, można zweryfikować poleceniem `python -m photolab.ml_final_backup --verify benchmark/local-final-backup-20261212`.

W przebiegu z 12 grudnia 2026 scoring 441 413 wektorów w batchach po 512 trwał 46,07 s, a szczyt working set procesu wyniósł 211 808 256 B (około 202 MiB). Klastery dokładnie odtworzyły istniejące pełne etykiety: 100% zgodności. Liczebności: 56 720, 118 455, 73 669, 35 254, 42 131, 64 301, 32 400, 18 483. Punktacja IF: minimum 0,328, mediana 0,379, q90 0,493, q95 0,535, q99 0,593, maksimum 0,709. Próg wybrany na syntetycznych perturbacjach przekroczyło 278 462 rekordów; nie są to zidentyfikowane błędy fotometryczne ani ich oszacowana częstość. Hash wyników i checkpointu zapisano w prywatnym `benchmark/ml-scoring-final2-20261212/report.json`.

## Aplikacja i CLI

Od etapu 3C.1 tabela ekranowa rozdziela `Cluster ID`, `Anomaly score`,
`Model threshold`, `Threshold interpretation` i `Data quality status`.
Próg jest odczytywany z `anomaly_manifest.configuration.selected_tune_threshold`.
Równość daje `At model threshold`; brak lub nieskończoność wyniku/progu daje
odpowiednio `Score unavailable` / `Model threshold unavailable`. Wykres wyników
pokazuje wyłącznie porównywalne wyniki i skończony próg. Angielskie podpisy
wyjaśniają niezależność jakości od statystycznej nietypowości. Eksport CSV
zachowuje poprzednie kolumny, kolejność i wartości, w tym PC1/PC2.
Od etapu 3C.2 adapter `pca_figure(frame, *, point_ids, selected_ids=())`
rysuje istniejące PC1/PC2 bez przeliczeń. Kolor zależy od ID klastra 0–7,
a nie kolejności danych. ID punktu identyfikuje wiersz projekcji i nie zależy
od nazwy pliku ani score. Panel nadaje ID `input-1`, `input-2`, … w obrębie
konkretnej projekcji, której cache uwzględnia uporządkowane wejścia i model.
Obecna projekcja nie zawiera tła: wszystkie analizowane oprawy mają taki sam
styl. Adapter wyróżnia wybrane ID, jeśli przekazana projekcja zawiera także
inne punkty. Podpis wyjaśnia ograniczenia redukcji z 32 do dwóch wymiarów.
Współrzędne PCA, reprezentanci i prezentacja score z 3C.1 pozostają bez zmian.

W PowerShell ustaw ścieżki do lokalnego bundle i scoringu, następnie uruchom aplikację:

```powershell
$env:PHOTOLAB_ML_MODEL_DIR = (Resolve-Path '..\PhotometryLab-integration\benchmark\ml-model-bundle-final-20261212').Path
$env:PHOTOLAB_ML_RESULTS_DIR = (Resolve-Path '..\PhotometryLab-integration\benchmark\ml-scoring-final2-20261212').Path
$env:PGOPTIONS = '-c default_transaction_read_only=on'
.\.venv\Scripts\python.exe -m streamlit run app.py `
  --server.address=127.0.0.1 --server.port=8502 `
  --server.headless=true --server.fileWatcherType=none `
  --browser.gatherUsageStats=false
```

To zweryfikowana komenda odbioru Windows z etapu 4A, uruchamiana z katalogu
repozytorium. W tym środowisku artefakty istnieją w sąsiednim checkoutcie
`PhotometryLab-integration`; przy innym rozmieszczeniu wskaż własne istniejące
katalogi bundle i scoringu. Nie kopiuj ani nie odtwarzaj modeli podczas startu.
`PGOPTIONS` wymusza RO wyłącznie dla testowych połączeń; nie przełącza aplikacji
w demo ani nie zmienia uprawnień roli. Zachowano natywny tryb operatorski.

Ścieżki ML są pobierane z **otoczenia procesu**, a nie z ogólnego loadera `.env`.
`database_url()` i `artifact_root()` odczytują z `.env` tylko swoje ustawienia.
Nie kopiuj `.env.docker`: linuxowe `/app/...` i `/sources`, sekret bazy oraz
tryb demo mają inne znaczenie niż natywna konfiguracja Windows. Wynik diagnozy,
porównanie obu runtime i różnicę CRLF/LF w CSV opisuje
[raport 4A](NATIVE_ML_STAGE4A.md). Kod loadera i weryfikacja modeli bez zmian.

Sekcja ML pokazuje projekcję PCA, przypisany klaster z ID 0–7 (takim samym w UI i CLI), punktację IF, status jakości w oddzielnej kolumnie i wykresy rzeczywistych reprezentantów z lokalnej bazy. Punktacja wyraża statystyczną nietypowość. Próg syntetyczny nie jest kryterium błędu; wynik nie zmienia statusu jakości. Brak lub niezgodność zapisanych modeli, indeksu albo bazy daje komunikat, a analiza wgranych plików pozostaje dostępna.

Pojedynczy plik można sprawdzić bez uruchamiania aplikacji:

```powershell
..\PhotometryLab\.venv\Scripts\python.exe -m photolab.ml_inspect `
  path\to\luminaire.ies --bundle benchmark/ml-model-bundle-final-20261212
```

CLI zwraca osobno kontrolę jakości i punktację ML. Nie wysyła danych na zewnątrz ani nie modyfikuje bazy.

Test ręczny z 12 grudnia: rzeczywistą fotometrię reprezentanta zapisano tymczasowo jako równoważny plik IES; ponowne parsowanie odtworzyło cechę w tolerancji `2e-7`, a CLI zwróciło jakość `valid`, klaster i punktację ze znacznikiem, że próg nie jest werdyktem błędu. Odczyt bazy był tylko do odczytu.

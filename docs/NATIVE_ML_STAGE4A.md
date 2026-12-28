# Etap 4A — natywne ML na Windows

28 grudnia 2026. Baseline **954ffad**, gałąź `perf/final-optimization`.
**PASS funkcjonalny dla 1/2/4 opraw po korekcie konfiguracji uruchomienia.**
Bez zmian kodu aplikacji, loadera, zaakceptowanego UI, bibliotek, modeli,
indeksów, artefaktów, bazy i uprawnień. Zmiana obejmuje dokumentację startu.

## Odtworzenie i dokładna przyczyna

Uruchomiono istniejące `.venv` przez zwykły `python -m streamlit run app.py`
na `127.0.0.1:8502`, z dotychczasową natywną konfiguracją i testowym RO bazy.
W trzech niezależnych sesjach z 1/2/4 plikami odtworzono komunikat
`Saved ML models are unavailable or incompatible: Model manifest clustering.json is missing`.
Nie było eksportu ML; wykonanie zatrzymywało się przed inferencją.

W otoczeniu procesu nie ustawiono `PHOTOLAB_ML_MODEL_DIR` ani
`PHOTOLAB_ML_RESULTS_DIR`. Tych kluczy nie było również w miejscowym `.env`.
Fallback wskazuje `benchmark/ml-model-bundle-final-20261212` wewnątrz tego
checkoutu, gdzie nie ma manifestu ani kompletnego bundle. Domyślnego katalogu
scoringu z reprezentantami również nie ma. Rzeczywiste, zamrożone artefakty
znajdują się w sąsiednim `PhotometryLab-integration/benchmark` i właśnie je
Docker montuje pod `/app/benchmark`.

To błąd konfiguracji ścieżek, nie niezgodność runtime, deserializacji ani
mechanizmu wyświetlania. Wystarczyło jawnie wskazać dwa istniejące katalogi
w otoczeniu natywnego procesu. Zachowano weryfikację manifestów, SHA-256,
wersji i typów modeli. Nie było podstaw do poprawiania loadera ani UI.

## Porównanie efektywnego środowiska

| Składnik | Windows `.venv` | Docker z bieżącym kodem |
|---|---|---|
| Python | 3.12.16 | 3.12.16 |
| NumPy | 2.5.5 | 2.5.5 |
| scikit-learn | 1.9.1 | 1.9.1 |
| SciPy | 1.18.1 | 1.18.1 |
| joblib | 1.6.0 | 1.6.0 |
| pandas | 2.3.3 | 2.3.3 |
| Plotly | 6.9.0 | 6.9.0 |
| Streamlit | 1.68.0 | 1.68.0 |
| psycopg / psycopg-binary | 3.3.9 / 3.3.9 | 3.3.9 / 3.3.9 |
| Pillow | 12.3.0 | 12.3.0 |

Manifesty wymagają Python 3.12, NumPy 2.5.5 i scikit-learn 1.9.1 — warunki
spełnione w obu środowiskach. Nie instalowano ani nie zmieniano bibliotek.

| Konfiguracja | Natywna | Docker |
|---|---|---|
| Modele po korekcie | `../PhotometryLab-integration/benchmark/ml-model-bundle-final-20261212` | `/app/benchmark/ml-model-bundle-final-20261212` |
| Scoring / reprezentanci po korekcie | `../PhotometryLab-integration/benchmark/ml-scoring-final2-20261212` | `/app/benchmark/ml-scoring-final2-20261212` |
| Manifesty zaufane | `photolab/model_manifests` z checkoutu | ten sam kod w obrazie |
| Magazyn źródeł | dotychczasowe `.env`: `data/private/rebuild_sources` | istniejący magazyn zamontowany RO jako `/sources` |
| Fourier index / model | zmienne nieustawione | `/app/fourier-index`, `/app/fourier-model`, zasoby RO |
| Baza | dotychczasowe natywne `.env`, tryb operatorski | istniejący sekret, rola RO, demo |
| Ochrona testowych połączeń | `PGOPTIONS=-c default_transaction_read_only=on` | normalny entrypoint wymusza RO |

Potwierdzono ten sam cel bazy bez ujawniania URI i użytkowników oraz
odczyt i integralność próbki z obu magazynów źródeł. Nie potwierdzano pełności
archiwum; ML i galeria reprezentantów korzystają z zapisanych fotometrii bazy.
Nie zmieniono natywnego archiwum, konfiguracji indeksów ani trybu operatorskiego.
Ścieżki Fourier dotyczą osobnego wyszukiwania katalogowego i nie są wymagane
do inferencji klastrów/IF. W 4A nie uruchamiano tego wyszukiwania.

Działające app/Caddy pozostawiono bez zmian. Ich obraz aplikacji zawierał
starsze `app.py`, więc porównanie aktualnego kodu wykonano w dodatkowym,
izolowanym Dockerze na **127.0.0.1:8503**. Potwierdzono identyczny SHA-256
`app.py` względem 954ffad, normalny `ENTRYPOINT [python, deploy/entrypoint.py]`,
rzeczywiste modele/indeksy/bazę i mounty RO. Wersje bibliotek działającego
Dockera również są zgodne z powyższą tabelą.

## Powtarzalna komenda natywna

Z katalogu repozytorium; przykładowe istniejące ścieżki tego stanowiska:

```powershell
Set-Location 'C:\Users\kamil\Desktop\PhotometryLab\PhotometryLab'
$env:PHOTOLAB_ML_MODEL_DIR = (Resolve-Path '..\PhotometryLab-integration\benchmark\ml-model-bundle-final-20261212').Path
$env:PHOTOLAB_ML_RESULTS_DIR = (Resolve-Path '..\PhotometryLab-integration\benchmark\ml-scoring-final2-20261212').Path
$env:PGOPTIONS = '-c default_transaction_read_only=on'
.\.venv\Scripts\python.exe -m streamlit run app.py `
  --server.address=127.0.0.1 --server.port=8502 `
  --server.headless=true --server.fileWatcherType=none `
  --browser.gatherUsageStats=false
```

Następnie dodaj oprawy i zaznacz `Load ML predictions and representatives`.
Zakończenie zwykłego uruchomienia: Ctrl+C. Zmienne są ustawiane dla procesu
uruchamianego z tej sesji PowerShell. `PGOPTIONS` jest ustawieniem odbioru RO,
nie zmianą uprawnień ani przełączeniem aplikacji w demo.

Nie kopiowano `.env.docker` do `.env`, nie zmieniano żadnego prywatnego pliku
konfiguracji. `database_url()` i `artifact_root()` mają własny, ograniczony
odczyt `.env`; ścieżki ML aplikacja czyta z `os.environ`. Linuxowych `/app/...`
i `/sources` nie należy używać jako natywnych ścieżek Windows.

## Odbiór rzeczywistego ML

Playwright / Edge 159.0.4402.78, te same rzeczywiste rekordy w Windows i Dockerze:
1/2/4 oprawy o różnych rozsyłach, odczytane przez istniejącą ścieżkę katalogową.
Prywatna instrumentacja tylko przygotowała zwykły wybór rekordów, zapisywała
wynik rzeczywistej inferencji i kontrolowała RO; nie podmieniała wyników.

- **3/3 zestawy PASS w Windows i 3/3 w Dockerze:** tabela ML, PCA, score,
  próg, osiem rzeczywistych reprezentantów, powiększenie i eksport.
- **Pełne embeddingi 32D, etykiety, score, próg oraz PC1/PC2 identyczne.**
  Porównano 10 unikalnych zapisanych batchy, w tym reprezentantów; wektory
  wejściowe i etykiety dokładnie równe, maksymalna różnica embeddingów i score
  wynosi **0**. Dane wykresów także identyczne.
  Dokładna równość spełnia również istniejące tolerancje numeryczne;
  nie zmieniano ich w aplikacji ani testach.
- **CSV nie są identyczne bajtowo pomiędzy systemami.** Jedyne różnice to
  końce linii: Windows CRLF, Linux LF. Dla 1/2/4 opraw odpowiednio 2/3/5
  zakończeń CRLF; po ich normalizacji wszystkie bajty są identyczne.
  Nie ma różnic kolumn, kolejności, liczb, tekstów, BOM ani separatora.
  Nie zmieniano dotychczasowego eksportera tylko w celu wyrównania EOL.
- Kontrola `fit` nie wykazała żadnej próby treningu podczas uruchomienia
  i używania aplikacji. Ładowano zapisane, zweryfikowane modele.
  Każde obserwowane połączenie testowe potwierdzało `transaction_read_only=on`;
  nie wykonywano zapisów do bazy ani zmian artefaktów.
- Dodatkowy start **bez instrumentacji i przygotowania sesji**, zwykłym CLI
  z dwiema ścieżkami ML: **1/2/4 wgrane pliki PASS**, predykcje,
  reprezentanci i CSV dostępne. Rozwiązanie nie zależy od narzędzi testowych.

## Testy, logi i dowody

- Testy zakresu: **62 passed**, 179,86 s — `test_ml_deployment`,
  `test_ml_app_integration`, `test_ml_presentation`, `test_app_smoke`.
  Testy jednostkowe używają własnych tymczasowych danych; nie trenują
  ani nie nadpisują wdrożonych modeli.
- Pełny `.venv/Scripts/python.exe -m pytest -q`: **545 passed, 8 skipped**,
  331,01 s. Pytest 9.2.0. Pominięto testy jednorazowej bazy PostgreSQL
  wymagające `PHOTOLAB_TEST_DATABASE_URL`; nie wykonywano DDL na bazie RO.
  Czasy tych przebiegów nie są benchmarkiem aplikacji.
- Brak błędów ładowania modeli i inferencji po korekcie, brak błędów JS
  i konsoli w odbiorze. Log Dockera bez wyjątków.
- **Uwaga do logów Windows:** pojawił się `ConnectionResetError: [WinError 10054]`
  w `asyncio._ProactorBasePipeTransport._call_connection_lost` — 2 razy
  w zwykłym przebiegu CLI i 5 w przebiegach obserwowanych. Stos dotyczy
  zamykania połączenia, nie kodu ML. Nie obserwowano utraty wyników ani
  przerwania inferencji. Nie deklarujemy usunięcia tego komunikatu i nie
  zmieniamy z tego powodu asyncio, serwera ani wersji bibliotek.

Prywatne dowody w ignorowanym `deploy/private`: `stage4a-environment.json`,
`stage4a-current-docker-runtime.json`, `stage4a-db-archive.json`,
`stage3a-visual-stage4a-{default,native-pass,docker-pass,normal-cli}.json`,
`stage4a-equivalence.json`, surowe NPZ, trzy pary CSV, screenshoty i logi.
Hashe screenshotów: `stage4a-screenshots.json`; klasyfikacja logów:
`stage4a-log-check.json`. Do Git trafia wyłącznie dokumentacja.

## Zakończenie

Natywny proces testowy zakończony, port 8502 zwolniony. Dodatkowy kontener
8503 i sieć testowa usunięte. Dotychczasowe app/Caddy healthy, te same
kontenery i czasy uruchomienia. Funnel wyłączony (`No serve config`).
Nie zmieniano konfiguracji usług ani PostgreSQL. Bez merge do `main`;
etapu 4B nie rozpoczęto.

# PhotometryLab — MVP version 0.1

Etap 5B.5: [końcowy odbiór autostartu](docs/HOST_AUTOSTART_FINAL_ACCEPTANCE.md) — **PASS**, 02.01.2027.
Nowy boot Windows i samoczynny start Docker/app potwierdzone odczytami i przez
operatora. Ten sam kontener/obraz, always, healthy, E/mounty i PostgreSQL RO;
checker ze smoke PASS. Bez zmian konfiguracji, Funnel wyłączony.

Etap 5B.4: [przywrócenie aplikacji i autostart](docs/HOST_AUTOSTART_RECOVERY.md), 02.01.2027.
Istniejący kontener healthy na 127.0.0.1:8501, polityka `always`; identyczne ID,
obraz, mounty i limity. Checker/smoke, ML, reprezentanci, ranking i eksporty PASS.
Procedury serwisowe i odbiór kolejnego restartu operatora przygotowane. Funnel off.

Historyczny etap 5B.3: [diagnoza autostartu](docs/HOST_AUTOSTART_DIAGNOSIS.md), 02.01.2027.
Restart Windows potwierdzony. App pozostała zatrzymana po żądaniu Compose
z 29.12 (`HasBeenManuallyStopped=true`, `unless-stopped`). Docker, E i PostgreSQL
działają. Propozycja zmiany polityki na `always` wymaga zatwierdzenia; bez zmian
konfiguracji app nadal niedostępna. Funnel wyłączony.

Historyczny [odbiór hosta](docs/HOST_FINAL_ACCEPTANCE.md): bieżący runtime i smoke PASS,
ale odczyty nie potwierdzają nowego restartu Windows. Docker Desktop nadal
AutoStart=false, uruchamiany ręcznie według operatora. Odbiór autostartu i portów
z drugiego urządzenia pozostaje otwarty. Bez zmian usług, Funnel wyłączony.

Etap 5B.2: [minimalne usunięcie blokerów technicznych](docs/PUBLIC_READINESS_STAGE5B2.md).
Obraz `photometrylab:stage5b2-37361de` na 8501: bez szczegółów błędów w demo
i bez mountu ocen indywidualnych. Operator potwierdza licencję na cały katalog;
nie ograniczono danych ani eksportów. Odbiór hosta po restarcie i z drugiego
urządzenia pozostaje po stronie operatora. Funnel wyłączony, 5C nierozpoczęty.

Historyczny etap 5B: [gotowość do publicznego udostępnienia](docs/PUBLIC_READINESS_STAGE5B.md) — **NO-GO publiczny**.
PostgreSQL localhost i Docker RO potwierdzone. Licencja deklarowana przez operatora
wymaga udokumentowania zakresu; szczegóły błędów i gotowość hosta wymagają działań.
Bez zmian aplikacji i usług. Lokalny GO 5A zachowany, Funnel wyłączony, 5C nierozpoczęty.

Etap 5A: [końcowe lokalne wdrożenie i odbiór](docs/FINAL_LOCAL_ACCEPTANCE_STAGE5A.md) — **GO lokalny**.
Obraz z kodem `7d06f32` działa healthy na `127.0.0.1:8501`. Macierz 18 widoków,
zgodność danych z 3D/3E, 2/5 sesji i pytest 568/8; opisano ograniczenie filtra
modelu oraz kontrolę starego/nowego obrazu. Rollback zachowany. Funnel wyłączony.

Etap 4B: [rezygnacja z uwierzytelniania](docs/NO_AUTH_STAGE4B_FINAL.md).
Caddy usunięty z aktywnego wdrożenia; aplikacja demo działa bez logowania
na `127.0.0.1:8501`. Docelowy Funnel kieruje bezpośrednio na ten port,
ale pozostaje wyłączony. Nie wdrożono nowego obrazu aplikacji.

Etap 4A: [natywne ML na Windows](docs/NATIVE_ML_STAGE4A.md).
Przyczyną braku ML były ścieżki do artefaktów w innym checkoutcie. Jawna
konfiguracja startowa naprawia 1/2/4 oprawy bez zmian aplikacji i bibliotek.
Predykcje i embeddingi identyczne z Dockerem; CSV różni wyłącznie CRLF/LF.

Etap 3E.2: [odbiór dziewięciu poprawek spójności interfejsu](docs/UI_CONSISTENCY_STAGE3E_FINAL_2026-12-28.md).
Skróty do sekcji 1–5, identyfikatory score powiązane z tabelą, czytelne metryki
lokalnego rankingu i status demo RO; dane oraz CSV bez zmian. Pytest 545/8.

Etap 3D.1: [rozdzielenie Local comparison i Catalogue similarity search](docs/COMPARISON_RANKING_STAGE3D1_2026-12-28.md).
Osobne zakresy, statusy wyszukiwania i eksporty; metryki i CSV bez zmian.
[Końcowy odbiór 3D.2](docs/COMPARISON_RANKING_STAGE3D_FINAL_2026-12-28.md):
18 widoków, sześć porównań rzeczywistego wyszukiwania z baseline, pełne pule
i CSV identyczne; pytest 540 passed, 8 skipped. Poprawiono dostęp do katalogu,
stan po opróżnieniu zestawu i komunikaty błędów demo. Funnel wyłączony.

Wizualizacje diagnostyczne: [PASS etapu 3A](docs/PHOTOMETRIC_VISUALIZATION_STAGE3A_2026-12-21.md).
Większe wykresy polarne, czytelne legendy i motyw jasny/ciemny; dane i skale bez zmian.

Reprezentanci klastrów: [PASS etapu 3B](docs/CLUSTER_REPRESENTATIVES_STAGE3B_2026-12-28.md).
Osiem rzeczywistych rozsyłów w siatce 4 × 2 / 2 × 4, z powiększeniem bez odczytów i predykcji.

Etap 3C.1: [interpretacja wyników ML](docs/ML_PRESENTATION_STAGE3C1_2026-12-28.md).
Oddzielne ID klastra, anomaly score, próg modelu i jakość danych; predykcje i CSV bez zmian.

Etap 3C.2: [prezentacja PCA](docs/PCA_PRESENTATION_STAGE3C2_2026-12-28.md).
Stałe kolory klastrów 0–7, osobne ID punktów i czytelniejsze opisy; współrzędne bez zmian.
[Końcowy odbiór 3C.3](docs/ML_PRESENTATION_STAGE3C_FINAL_2026-12-28.md):
18 konfiguracji Playwright, zgodność z baseline, izolacja sesji i zerowe
dodatkowe odczyty interakcji prezentacyjnych; pytest 526 passed, 8 skipped.
Odbiór w izolowanym Dockerze 8502; działające usługi bez zmian, Funnel wyłączony.

A prototype application developed for a master's thesis: **“Comparative analysis of photometric files from different manufacturers using artificial intelligence and the implementation of an original software tool.”**

**Zamrożona wersja PhotometryLab (12.12.2026):** odbiór techniczny i użytkowy zakończony; wersja `v1.0.0-thesis` na gałęzi integracyjnej. Zapisane grupowanie MiniBatchKMeans/Fourier-PCA-32 i eksploracyjna punktacja Isolation Forest są w aplikacji. Klastery mają wspólne ID 0–7 w UI i CLI, a status jakości danych jest niezależny od nietypowości statystycznej. Raport wyników: [docs/ML_FINAL_RESULTS.md](docs/ML_FINAL_RESULTS.md). Instrukcja modeli i CLI: [docs/ML_DEPLOYMENT.md](docs/ML_DEPLOYMENT.md). Procedura demonstracji i ochrona ocen: [docs/DEFENSE_DEMO.md](docs/DEFENSE_DEMO.md). Opis zamrożenia: [docs/APP_FREEZE_CANDIDATE.md](docs/APP_FREEZE_CANDIDATE.md).

**Zmiany wyszukiwania przygotowane 16.12.2026.** Ranking LSH zgłasza błąd, gdy nie można odczytać całej wybranej puli; Fourier sprawdza identyfikatory pomiędzy partiami indeksu. Niezależne benchmarki syntetyczne i pełny pomiar całego wyszukiwania pozostają do wykonania. Szczegóły statusu w [dokumentacji wydajności](docs/PERFORMANCE.md#audyt-wyszukiwania-16122026).

Runner `scripts/performance_search.py` ma opcjonalne `--profile-stages` i `--profile-summary`; szczegóły etapów i ograniczenia interpretacji są w [audycie wyszukiwania](docs/SEARCH_PERFORMANCE_AUDIT.md). Profiluj dopiero po uzgodnieniu read-only pomiaru.

**Optymalizacja katalogu zamknięta — [PASS etapu 2F](docs/CATALOGUE_INDEX_009_FINAL_ACCEPTANCE_2026-12-21.md).** Indeks 009 pozostaje na bazie docelowej. Odbiór 8501: 54 kolejne interakcje, po pięć pierwszych wyborów pięciu producentów, izolacja sesji; cele SQL/UI/zaznaczeń spełnione. Aplikacja i Caddy healthy, read-only zachowane. Przyczyny wcześniejszego błędu delta path nie ustalono i nie deklaruje się jego naprawienia.

Historia etapu 2: rzeczywiste plany wskazały skan JSONB przed LIMIT. [Próbę 2C](docs/CATALOGUE_INDEX_009_DEPLOYMENT_2026-12-21.md) wycofano po awarii frontendu. Późniejsze 2E i końcowy odbiór 2F przeszły bez reprodukcji; architektura etapu 1 pozostaje bez zmian.

[Diagnostyka 2D](docs/CATALOGUE_DELTA_PATH_STAGE2D_2026-12-21.md) nie odtworzyła awarii bez 009. Zgodnie z warunkiem zadania kod pozostawiono bez zmian; przygotowano plan odtworzenia na istniejącej bazie izolowanej, wymagający osobnej zgody.

[Izolowany etap 2E](docs/CATALOGUE_DELTA_PATH_STAGE2E_2026-12-21.md): 54 interakcje z testowym 009, ML/rankingiem i izolacją sesji — PASS obserwowanej stabilności. Błędu nie odtworzono ani nie uznano za naprawiony; testowe DDL, instancję i granty wycofano. Instancja 8501 i baza docelowa bez zmian.

**Status badań:** Fourier-PCA-32 z dokładnym rankingiem jest zamrożonym kandydatem wyszukiwania dla lokalnej aplikacji badawczej; nie potwierdza zamienności produktów i nie jest certyfikowanym doborem opraw. Przykłady z `pca32-v5` opisują historyczny eksperyment z ryzykiem przecieku podobnych kształtów po obrocie; są dostępne wyłącznie w archiwum.

Indeks źródłowy PCA-16 użyty przez badany Fourier-PCA-32 może być ładowany w obecnym kodzie tylko na podstawie ściśle ograniczonego, sprawdzonego dopuszczenia wersji. Jego identyfikator, sumy i ograniczenia opisuje [audyt techniczny](docs/ML_TECHNICAL_AUDIT_20261209.md).

Lokalny ekran oceny par: `.venv\Scripts\python.exe -m streamlit run review_app.py`. Pozwala wybrać pilotaż lub oddzielną próbę testową, korzysta z lokalnej bazy PostgreSQL i zapisuje oceny każdego zbioru osobno; szczegóły w [protokole ML](docs/ML_PROTOCOL.md).

Nowa zaślepiona próba ekspercka, o ile istnieją lokalne zweryfikowane pliki `benchmark/ml_expert_v1/`, jest dostępna w tym samym ekranie jako „Nowa ocena ekspercka — 500 par”. Każdy oceniający podaje inny kod (1–32 litery ASCII, cyfry, `_` lub `-`; wielkość liter nie rozróżnia kodów); kolejne wersje jego ocen trafiają do osobnego katalogu `ratings_<kod>/`. Kod należy zachować przy wznowieniu pracy. Metody i wyniki doboru nie są pokazywane, a ekran sprawdza każdą parę względem migawki przed wyświetleniem. Nie należy przenosić lub publikować prywatnych plików próby bez potrzeby.

Jeśli ekran uruchamiany jest z osobnego katalogu integracyjnego, można wskazać istniejącą konfigurację bez kopiowania sekretów: `$env:PHOTOLAB_REVIEW_ENV_FILE = (Resolve-Path ..\PhotometryLab\.env).Path`, a następnie `..\PhotometryLab\.venv\Scripts\python.exe -m streamlit run review_app.py`. Instrukcja zakłada sąsiednie katalogi `PhotometryLab` i `PhotometryLab-integration` oraz istniejącą lokalną bazę.

Eksport cech ML w partiach: `.venv\Scripts\python.exe -m photolab.ml_export --output experiments\runs\export-pilot --batch-size 250 --max-files 1000`. Zapisuje deduplikowane wektory `.npy`, metadane JSONL i manifest; katalog wyjściowy musi być nowy. Domyślny limit obejmuje 10 000 pierwszych zakwalifikowanych plików według ID, więc nie jest próbą reprezentatywną. `--max-files 0` oznacza pełny katalog i wymaga wcześniejszego oszacowania kosztu. Wynik pilota i ograniczenia: [dziennik eksperymentów](docs/ML_EXPERIMENTS.md).

CLI eksportu korzysta z transakcji PostgreSQL `REPEATABLE READ READ ONLY`. Manifest zapisuje liczbę kwalifikujących się plików, cech i fotometrii w tej migawce; dla pełnego eksportu sprawdza liczbę przeskanowanych rekordów. `--env-file <ścieżka>` wskazuje konfigurację bez kopiowania sekretów. Brak manifestu oznacza niedokończony eksport. Odczyt jest ograniczony do istniejących cech o poprawnym statusie jakości; manifest ujawnia liczbę brakujących cech lub fotometrii, lecz sam nie sprawdza oryginalnych bajtów plików.

Partiową budowę indeksu zamrożonego Fourier-PCA-32 z deduplikowanego eksportu zapewnia `python -m photolab.ml_catalogue_index --source <eksport-treningowy> --split <podział> --artifact <artefakt-pca> --fourier <model-fourier> --catalogue <eksport-katalogu> --output <nowy-katalog>`. Sprawdza pochodzenie modelu, sumy eksportu i unikalność rekordów; manifest wyniku powstaje dopiero po zakończeniu. Indeks dotyczy stanu i zakresu przekazanego eksportu, a nie automatycznie całej aktualnej bazy.

Eksperymentalne wyszukiwanie w tym indeksie jest dostępne w sekcji rankingu aplikacji po wybraniu `Fourier-PCA-32 (experimental)` i podaniu katalogów indeksu i modelu, lub w CLI: `python -m photolab.ml_catalogue_search <plik.ies> --index <katalog-indeksu> --fourier <katalog-modelu> --env-file <plik-konfiguracji>`. Kandydaci są filtrowani przed stałym limitem 2000 i szeregowani przez dokładne porównanie z obrotami; bieżące dane wybranych kandydatów są kontrolowane względem indeksu, a wykryta zmiana przerywa wyszukiwanie. Brak lub niespójność metadanych produktu ogranicza filtr wariantów. Kontrola kandydatów nie sprawdza aktualności całej bazy ani rekordów, których nie ma w eksporcie; podobieństwo nie potwierdza zamienności opraw. Wyniki i pomiar kontrolny: [dziennik](docs/ML_EXPERIMENTS.md).

Opcjonalny prototyp rankingu z dokładnymi macierzami `float64` 36×19 można wskazać przez `PHOTOLAB_NUMERIC_INDEX` (katalog z `CURRENT`) albo parametr `numeric_index` API. Pilot i odtwarzalne polecenia opisuje [raport prototypu](docs/NUMERIC_SEARCH_ENGINE_PILOT_2026-12-19.md). Jest to przyspieszenie opcjonalne dla pokrytych pul; przy niepełnym indeksie lub niezgodności wyszukiwanie wraca do istniejącego odczytu PostgreSQL. Pełnego katalogu nie zbudowano.

Rozproszona próbka z całego zakresu ID: `.venv\Scripts\python.exe -m photolab.ml_export --output experiments\runs\export-strata --strata 32 --files-per-stratum 500`. W każdym z 32 równych przedziałów ID wybiera deterministycznie 500 zakwalifikowanych plików według skrótu ID; `--max-files` nie obowiązuje w tym trybie. Nie jest to losowanie warstwowe według producenta ani dowód reprezentatywności wszystkich kształtów. Wyniki większej próby są w [dzienniku eksperymentów](docs/ML_EXPERIMENTS.md).

Podział ograniczonego eksportu: `.venv\Scripts\python.exe -m photolab.ml_split --source experiments\runs\export-pilot --output experiments\runs\split-pilot`. Domyślnie wymaga lokalnych plików obu zamrożonych zbiorów par i wyklucza ich grupy; katalog wyjściowy musi być nowy. Limit: 20 000 unikalnych kształtów, ponieważ grupowanie działa w pamięci RAM. Eksporty sprzed wersji schematu 2 wymagają ponownego utworzenia.

Trening PCA na tym podziale: `.venv\Scripts\python.exe -m photolab.ml_train_export --source experiments\runs\export-pilot --split experiments\runs\split-pilot --output experiments\runs\pca-export-pilot --components 32`. Zapisuje indeks NPZ, metadane i `run.json`; model dopasowuje tylko na części treningowej. Część testowa nie ma obliczonych metryk. Nowy katalog wyjściowy jest wymagany.

Porównanie PCA-8/16/32/64/128 na tym samym podziale: `.venv\Scripts\python.exe -m photolab.ml_compare_pca --source experiments\runs\export-pilot --split experiments\runs\split-pilot --output experiments\runs\pca-comparison`. Zapisuje modele, `summary.csv`, `per_query.csv` i `comparison.json`. Mierzy odzyskanie dokładnego rankingu RMSE w części walidacyjnej, bez oceny części testowej; zakres wniosków opisuje [dziennik eksperymentów](docs/ML_EXPERIMENTS.md).

Opcja `--query-count 100` wybiera zapytania równomiernie z uporządkowanej listy walidacyjnej, co pozwala objąć pełny zakres ID większej próby.

Porównanie pełnego rankingu RMSE, PCA i LSH na identycznym lokalnym katalogu: `.venv\Scripts\python.exe -m photolab.ml_compare_retrieval --artifact experiments\runs\pca-comparison\pca-16 --output experiments\runs\retrieval-comparison --query-count 100`. Wyniki CSV/JSON mierzą odzyskanie dokładnego top-10 i czas lokalnych operacji; nie obejmują latencji PostgreSQL ani oceny eksperckiej. Wyniki pilota: [dziennik eksperymentów](docs/ML_EXPERIMENTS.md).

Opcja `--candidate-sizes 25 50 100 200 500 1000` rozszerza porównanie na większe pule. Podgrupy według formatu i jakości można policzyć poleceniem `.venv\Scripts\python.exe -m photolab.ml_retrieval_subgroups --export experiments\runs\export-strata --per-query experiments\runs\retrieval-comparison\per_query.csv --output experiments\runs\retrieval-comparison\subgroups.csv`.

Opcja `--rotation-pca` dodaje wariant badawczy sprawdzający 36 obrotów zapytania w przestrzeni istniejącego modelu PCA, bez zmiany indeksu bazy. Jego wyniki walidacyjne i koszt opisuje [dziennik eksperymentów](docs/ML_EXPERIMENTS.md); nie jest jeszcze oceniony na niezależnym teście ani skalowany do pełnego katalogu.

Koszt skanu wariantu obrotowego można odtworzyć poleceniem `.venv\Scripts\python.exe -m photolab.ml_rotation_scaling --artifact experiments\runs\pca-comparison\pca-16 --output experiments\runs\rotation-scaling --query-count 3`. Używa powtórzonych rzeczywistych embeddingów wyłącznie do pomiaru kosztu obliczeń; nie mierzy trafności ani latencji pełnej bazy.

Trening osobnej reprezentacji niezmienniczej względem obrotu C: `.venv\Scripts\python.exe -m photolab.ml_fourier_pca --artifact experiments\runs\pca16-rotation-current-20261207 --output experiments\runs\fourier-pca --query-count 100`. Wykorzystuje 361 modułów FFT istniejącej ważonej siatki, dopasowuje PCA tylko na treningu i zapisuje modele NPZ oraz wyniki CSV/JSON. Moduły FFT tracą fazę, więc wynik służy wyłącznie do doboru kandydatów przed dokładnym rankingiem; szczegóły w [dzienniku eksperymentów](docs/ML_EXPERIMENTS.md).

Większy indeks badawczy można przygotować i ocenić poleceniem `python -m photolab.ml_large_index --source <eksport-treningowy> --split <podział> --artifact <artefakt-pca> --fourier <model-fourier> --large-export <większy-eksport> --output <nowy-katalog> --size 50000 --query-count 100`. Model pozostaje bez zmian; indeks NPZ i wyniki dotyczą eksportu, a nie zapytań online do pełnej bazy.

Audyt rzeczywistej kwerendy LSH: `.venv\Scripts\python.exe -m photolab.ml_lsh_online_audit --artifact experiments\runs\pca-comparison\pca-16 --output experiments\runs\lsh-online-audit --query-count 30 --limit 100`. Raportuje czas i liczbę różnych skrótów kształtu w surowej puli. Ranking katalogowy wybiera teraz unikalne kształty i pomija kształt wzorca; przy silnie zduplikowanych pasmach może zwrócić mniej kandydatów niż podany limit.

Opcja audytu `--unique-shapes` mierzy także adaptacyjne uzupełnianie puli: jeśli pierwszy odczyt zawiera za mało unikalnych kształtów, kwerenda jest raz ponawiana z limitem 20 000 surowych rekordów. `rank_catalogue` korzysta z tej zasady domyślnie.

Pełny koszt lokalnego wyszukiwania LSH: `.venv\Scripts\python.exe -m photolab.ml_catalogue_timing --artifact experiments\runs\pca-comparison\pca-16 --output experiments\runs\catalogue-timing --query-count 20 --candidates 100`. Kontrola składu większego eksportu względem niezależnej próbki bazy: `.venv\Scripts\python.exe -m photolab.ml_population_compare --export experiments\runs\export-strata --output experiments\runs\population-compare.json`. Wyniki i ograniczenia: [dziennik eksperymentów](docs/ML_EXPERIMENTS.md).

Migawka aktualnej fotometrii i cech istniejącej próby: `.venv\Scripts\python.exe -m photolab.ml_snapshot --pairs benchmark\ml_holdout_pairs.csv --queries benchmark\ml_holdout_queries.csv --snapshot benchmark\ml_holdout_snapshot_current.json`. Dodanie `--verify` porównuje bazę i pliki z migawką oraz sprawdza historyczne skróty. Migawka zawiera dane prywatne i pozostaje poza Git; przedstawia stan z chwili jej wykonania, nie odtwarza fotometrii z chwili wcześniejszych ocen.

Porównanie dwóch migawek i niezależne przeliczenie ich bieżących cech: `.venv\Scripts\python.exe -m photolab.ml_snapshot_audit --before benchmark\ml_holdout_snapshot_current_20261207.json --after benchmark\ml_holdout_snapshot_postfix_20261208.json --output benchmark\snapshot-audit.json`. Raport wskazuje zmienione pola oraz różnice między zapisanym wektorem a cechą wyliczoną z fotometrii; nie zmienia bazy.

Kontrola niezależności dwóch istniejących prób bez połączenia z bazą: `.venv\Scripts\python.exe -m photolab.ml_review_independence --left-snapshot benchmark\ml_pilot_snapshot_current_20261207.json --left-pairs benchmark\ml_candidate_pairs.csv --right-snapshot benchmark\ml_holdout_snapshot_current_20261207.json --right-pairs benchmark\ml_holdout_pairs.csv --output benchmark\independence-report.json`. Raport wykrywa wspólne pliki, znane produkty i bliskie kształty po obrocie; liczy brakujące metadane. Potrzebne są zgodne pliki par i kompletne migawki, a katalog `benchmark` pozostaje prywatny.

Ocena porównawcza: `.venv\Scripts\python.exe -m photolab.ml_evaluate --snapshot benchmark\ml_holdout_snapshot_postfix_20261208.json --pilot-snapshot benchmark\ml_pilot_snapshot_postfix_20261208.json --pilot-pairs benchmark\ml_candidate_pairs.csv --output benchmark\new-evaluation.json`. Sprawdza obie migawki, wyklucza całe zapytania z wykrytym nakładaniem prób oraz grupy treningowe bliskie ocenianym rozsyłom; RMSE, cosinus i PCA sprawdzają 36 obrotów. Brak danych produktu nadal ogranicza izolację. Zakres wniosków opisuje [raport](docs/ML_HOLDOUT_RESULTS.md).

Pierwszy offline moduł PCA i eksploracji metod bez nadzoru: `.venv\Scripts\python.exe -m photolab.ml_train --sample-size 2000 --components 32 --output experiments\runs\pca32-v5`, następnie `python -m photolab.ml_explore --artifact experiments\runs\pca32-v5`, `python -m photolab.ml_stability --artifact experiments\runs\pca32-v5` oraz `python -m photolab.ml_benchmark --artifact experiments\runs\pca32-v5`. Trening wymaga lokalnych plików par do wykluczenia ręcznie ocenionych kształtów. Artefakty nie są dodawane do Git. Kontrakt, wyniki i ograniczenia: [docs/ML_SPEC_PROGRESS.md](docs/ML_SPEC_PROGRESS.md).

**Korekta podziału ML:** stare artefakty `pca32-v5` i `split-strata-32x500-20261206` mogą zawierać rozsyły niemal identyczne po obrocie C po obu stronach podziału. Ich wyniki walidacyjne mają status historyczny. Aktualny podział `split-strata-rotation-20261206` i powtórzone pomiary opisuje [dziennik eksperymentów](docs/ML_EXPERIMENTS.md). Nowe uruchomienia `ml_split` grupują bliskie rozsyły po obrocie bez zmiany wersji cechy w bazie.

Nowy plik można sprawdzić w zapisanym indeksie bez ponownego treningu: `.venv\Scripts\python.exe -m photolab.ml_search ścieżka\do\oprawy.ies --artifact experiments\runs\pca32-v5`. Wynik dotyczy tylko podzbioru zapisanego w artefakcie.

Audyt metadanych, ryzyka podobnych kształtów między treningiem a walidacją oraz udziałów formatów i jakości względem zakwalifikowanych rekordów katalogu: `.venv\Scripts\python.exe -m photolab.ml_sample_audit --artifact experiments\runs\pca32-v5 --output experiments\runs\pca32-v5\population_audit.json`. Wyniki i ograniczenia opisuje [postęp specyfikacji ML](docs/ML_SPEC_PROGRESS.md).

The application has an English interface and runs **locally**. It requires no account or external API. It imports IES (.ies) and EULUMDAT (.ldt) files, aligns luminous intensity distributions, displays similarity rankings and visualizations, and includes saved MiniBatchKMeans clustering and Isolation Forest unusualness results.

**Similarity in distribution shape does not establish luminaire equivalence.** PhotometryLab is a research prototype. It is not certified lighting design software or an automated replacement selection system.

## Project documentation

Instrukcja odtworzenia zapisanych modeli grupowania i anomalii, pełnego scoringu,
checkpointów oraz uruchomienia sekcji ML znajduje się w
[docs/ML_DEPLOYMENT.md](docs/ML_DEPLOYMENT.md). Punktacja anomalii oznacza
statystyczną nietypowość; syntetyczny próg nie ustala błędu ani nie zmienia
raportu jakości.

Interfejs prowadzi przez jedną stronę: katalog lub upload, jakość wybranej
oprawy, diagnostykę, porównanie oraz eksperymentalną eksplorację ML. Wybrana
oprawa jest wybierana w sekcji 2 dla jakości danych i diagnostyki w sekcji 3;
ten sam wybór wyznacza również wzorzec porównania w sekcji 4.
Na początku strony znajduje się krótki opis celu aplikacji i pięć kroków
prowadzących przez kolejne sekcje.

Porównanie dwóch opraw zawiera mapę różnic kandydata względem wzorca po wyrównaniu
obrotu C. Skala kształtu normalizuje każdą oprawę do własnego maksimum; skala
bezwzględna w cd jest dostępna tylko przy wiarygodnym przeliczeniu obu plików.
Mapa korzysta z interpolowanej siatki porównawczej C co 10° i γ od 0° do 90° co 5°.
Nałożone przekroje C0–C180 i C90–C270 pokazują oba rozsyły po wyrównaniu obrotu,
z maksimum i granicami FWHM tam, gdzie można wyznaczyć jedną spójną wiązkę.
Nad wykresami wyrównanymi są dwa wykresy biegunowe obok siebie z maksimum,
kierunkiem maksimum i światłością na osi. Zachowują natywne orientacje C obu
plików i używają wspólnej skali promieniowej: cd, jeśli oba pliki na to
pozwalają, albo normalizacji do natywnego maksimum.
Schemat stożka wiązki jest dostępny dla pojedynczej oprawy i dwóch opraw
obok siebie w porównaniu. Pokazuje wybrane odległości, projekcję szerokości
FWHM przekroju C oraz przybliżony luks na osi. Elipsy oznaczają średnicę
tylko przy symetrii obrotowej; w pozostałych przypadkach podpisana jest
szerokość przekroju, bez sugerowania okrągłej plamy światła.
FWHM na tym wykresie pochodzi z siatki porównawczej i może różnić się od diagnostyki
wyliczanej na natywnych kątach pliku.
Profil błędu względem γ pokazuje RMS różnic znormalizowanego natężenia ze wszystkich
36 płaszczyzn C dla każdego kąta po wyrównaniu obrotu. Używa równych wag płaszczyzn
C; w odróżnieniu od ogólnego RMSE rankingu nie stosuje wagi sin(γ).
Wykres strumienia strefowego porównuje obliczony strumień w przedziałach γ co 30°.
Wymaga przeliczenia obu plików na cd; strefy górnej półprzestrzeni pojawiają się
tylko przy pokryciu 0–180° przez oba pliki. To wynik numerycznej całki rozsyłu,
nie deklarowany przez producenta strumień oprawy.

Przygotowany worker importu ZIP z podfolderów i punktem wznowienia opisano w
[dokumentacji importu](docs/BULK_IMPORT.md); wymaga migracji `006`.
Ponowny import może uzupełnić wynik dla wcześniej odrzuconego pliku, który
odczytuje nowszy parser; nie nadpisuje istniejącej zapisanej fotometrii.
Przy ponownym imporcie cechy nie są tworzone z nowego odczytu: indeksowanie
uzupełnia je na podstawie zapisanej fotometrii. Istniejące dane wymagają osobnej
kontrolowanej migracji po zmianie parsera. Dla LDT przeliczenie bezwzględne
wykorzystuje łączny strumień pojedynczego zestawu; dla wielu zestawów pozostaje
niedostępne. Niezerowe, niejednostkowe współczynniki balastu IES wymagają
weryfikacji i wyłączają wartości bezwzględne.
Procedurę kontrolowanego ponownego przetwarzania opisuje
[instrukcja migracji danych](docs/REPROCESSING_PL.md), wraz z wynikami kontroli
lokalnego katalogu z 8 grudnia 2026 r. i ograniczeniami niezależnej walidacji.

`Catalogue and data quality` zawiera read-only podgląd domyślnego checkpointu workera ZIP;
znaczenie liczników i ograniczenia opisuje [import wsadowy](docs/BULK_IMPORT.md).

W zakładce `Catalogue and data quality` można wybrać producenta z listy, filtrować numer
katalogowy, odświeżyć dane po imporcie z osobnego procesu oraz dodawać i usuwać
pojedyncze oprawy w zestawie porównawczym sesji.

- [Import ZIP i trwały katalog](docs/BULK_IMPORT.md) — migracja `006`, zestawy
  IES/LDT/JSON/JPG/PNG, centralny katalog i wymagania przechowywania danych.

- [Marka i numer katalogowy](docs/PRODUCT_METADATA.md) — odczyt z IES/LDT,
  oznaczenia w interfejsie i zgodność z wcześniej zapisanymi rekordami.

- [Diagnostyka fotometryczna](docs/PHOTOMETRIC_DIAGNOSTICS.md) — sekcja dashboardu
  `Photometric diagnostics`: wykres biegunowy, FWHM, projekcja wiązki, schemat
  szerokości w kolejnych odległościach, luks na osi, przekroje C0/C90, mapa
  rozsyłu i mapa natywnego pokrycia pomiarów dla pojedynczej oprawy.

Multiple ZIP uploads and sequential directory import are described in
[Import wsadowy](docs/BULK_IMPORT.md).

- [Import wsadowy](docs/BULK_IMPORT.md) — wiele plików lub ZIP, migracja `004`,
  limity, wspólne partie i historia raportów CSV.
- [Indeks cech dla dużego katalogu](docs/FEATURE_INDEX.md) — migracja `005`,
  przetwarzanie wsadowe i przybliżone wskazywanie kandydatów.
- [Benchmark indeksu cech](docs/BENCHMARK.md) — syntetyczny pomiar kosztu
  obliczeń i recall puli LSH bez zapisu do bazy.

- [Magazyn źródeł i kopie zapasowe](docs/SOURCE_STORAGE.md) — konfiguracja,
  pobieranie oryginałów, integralność i ponowne parsowanie.

- [Project brief and requirements](docs/PROJECT_BRIEF.md) — thesis scope and research principles.
- [Development roadmap](docs/ROADMAP.md) — stages P0–P4 and completion criteria; auditing the photometric layer is the priority.
- [Target architecture and PostgreSQL plan](docs/ARCHITECTURE.md) — current state, storage model, and implementation order.
- [Agent instructions](AGENTS.md) — rules for working on code and documentation.
- [Initial task template](CODEX_START.md) — guidance for handing the project over to an agent.

## Quick start on Windows (PowerShell)

The easiest option is to extract the ZIP archive and double-click `START_WINDOWS.bat` (Python 3.10+ must be installed). Alternatively, run these commands from the project directory:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```

Open the address shown in the terminal, usually `http://localhost:8501`.

Linux/macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

The application requires **Python 3.10 or later** and the libraries listed in `requirements.txt`. Installing or updating dependencies may require internet access. File analysis runs locally and requires no external API. `START_WINDOWS.bat` invokes the dependency installer on every launch; with an existing environment, you can run the Streamlit command above directly.

If `py -3` fails to launch the interpreter, check your Python installation and the `py` launcher. If `python` works, you can use `python -m venv .venv`. The remaining commands use the interpreter in `.venv` directly, so activating the environment is unnecessary.

## Current features

Korekta demo (2026-11-10): próbka asymetryczna używa odległości kątowej od
odchylonej osi wiązki i zachowuje spójność biegunów. Parametry sigma w nazwach
próbek nie oznaczają FWHM. Opis i wpływ na odtwarzalność benchmarków:
[diagnostyka fotometryczna](docs/PHOTOMETRIC_DIAGNOSTICS.md).

1. Import multiple files and report errors rather than silently skipping files.
2. Read IES LM-63 Type C files (`TILT=NONE`) and EULUMDAT LDT files (`Isym` symmetry codes 0–4).
3. Expand distribution symmetry and interpolate onto a common grid: C from 0° to 350° in 10° steps, γ from 0° to 90° in 5° steps.
4. Compare **distribution shape**, normalized to the maximum on the comparison grid, using cosine similarity and RMSE weighted by `sin(γ)`. Optional C rotation in 10° steps.
5. Luminaire rankings, C0/C90 curve plots, distribution heatmaps, and ranking export to CSV.
6. Exploratory PCA (2D), KMeans clustering, and optional anomaly flags using Isolation Forest (with at least 8 files).
7. Numerical estimates of downward luminous flux when intensities can be reliably converted to cd, kept separate from flux metadata.
8. Synthetic samples, including an LDT example, for automated tests and development.
9. A quality report that classifies every imported file as correct, limited, incomplete, unsupported, or damaged; it explicitly separates readiness for shape comparison from readiness for an absolute downward-flux estimate and can be exported to CSV.

## How the ranking works

Comparison covers only the lower hemisphere: C = 0–350° in 10° steps (36 planes), γ = 0–90° in 5° steps (19 angles). Luminous intensities are interpolated linearly using the symmetry stored in the data model. Each matrix is then divided by its own maximum **after interpolation onto this grid**. Normalization removes intensity scale differences; it does not compare luminaire flux or power.

A file is comparison ready only when its weighted shape has a positive norm. The current point weights are proportional to `sin(γ)`, so emission confined to the γ=0° sample is excluded from ranking and indexing. Finite solid-angle cell weights remain a research alternative and would require a separately versioned feature definition.

For normalized values `x_i`, `y_i` and weights `w_i = sin(γ_i) / Σ sin(γ_i)`, summed over all grid points:

- Cosine similarity: `Σ(w_i x_i y_i) / sqrt(Σ(w_i x_i²) Σ(w_i y_i²))`; higher values indicate greater similarity, and 1 indicates matching vector directions.
- RMSE: `sqrt(Σ(w_i (x_i − y_i)²))`; lower values indicate smaller differences, and 0 indicates identical matrices.

These metrics are dimensionless and do not represent a percentage of luminaire equivalence. Weights at γ = 0° are zero. Discrete `sin(γ)` weights approximate solid-angle contributions; they do not exactly integrate individual grid cells.

With rotation alignment enabled, the candidate matrix is shifted along the C axis by 0–350° in 10° steps. The rotation with the lowest RMSE is selected, followed by the higher cosine similarity (using a numerical tolerance of `1e-12`). Ties retain the first rotation found. The reported angle describes the shift applied to the candidate data. Candidates are ranked by ascending RMSE, descending cosine similarity, and then filename.

The interactive PCA, KMeans and Isolation Forest embedding uses the original C orientation. The retrieval feature is canonicalized over C rotations, while pair ranking can search rotations. Interpret clusters with this orientation difference in mind; changing the embedding would change experimental results.

## Units and luminous flux

- **IES:** the matrix is in `cd` after applying the `candela multiplier`. Header flux, when available, is stored as source luminous flux rather than verified luminaire luminous flux.
- **LDT:** the matrix is in `cd/klm`; conversion to `cd` uses the lamp count, lamp flux, and conversion factor fields. For multiple lamp sets, the code sums their reference fluxes and issues a warning. This interpretation requires verification against reference files. Shape comparison remains possible when the conversion scale is unavailable.

Parser obsługuje LDT z jedną płaszczyzną C przy zadeklarowanej symetrii
obrotowej oraz równomierną siatkę IES bez powtórzonego punktu 360° (np.
0–345° co 15°). Na granicy 0° stosowana jest interpolacja okresowa; krok siatki
ogranicza dokładność. Nie dowodzi to pełnej zgodności z wszystkimi wariantami
formatów. Zerowy współczynnik konwersji LDT nadal powoduje odrzucenie pliku.
- **Estimated downward luminous flux:** a numerical approximation of the integral `I(C, γ) sin(γ) dγ dC` for γ = 0–90°, with angles in radians. The code uses trapezoidal integration on a grid with C steps of 5° and γ steps of 2.5°. The result in lumens is available when the gamma range is covered and conversion to `cd` is known. It is neither a manufacturer declaration nor the total luminaire luminous flux.

## Key limitations of version 0.1

- **The application does not automatically select equivalent replacements.** Similar distributions may have different flux, power, geometry, color characteristics, or mounting requirements. Replacing luminaires requires lighting design calculations and verification for the specific installation.
- Comparison is limited to the lower hemisphere, γ = 0–90°. The code rejects sampling outside the measured gamma range and distributions with no emission on the comparison grid. For LDT `Isym=2`, `Isym=3`, and `Isym=4`, it also requires the symmetry-defining boundary C planes (respectively 0–180°, 90–270°, and 0–90°); it does not infer missing boundary values by interpolation. This is not complete validation of every possible C grid or manufacturer extension.
- IES: only Type C (`photometric type = 1`) and `TILT=NONE`. `TILT=INCLUDE`, external TLT files, and Type A or B photometry are unsupported.
- LDT: the parser assumes the classical EULUMDAT structure. Manufacturer extensions and unusual lamp sets may require separate tests. Conversion from cd/klm to cd relies on lamp and flux fields whose quality must be verified.
- Header parameters do not automatically establish luminaire luminous flux. Power and flux should be checked against the product datasheet.
- PCA, KMeans, and Isolation Forest are **unsupervised learning** methods. They do not provide reliable classification guarantees or demonstrate the quality of similarity results. Validation on diverse real data is required.
- `DEMO_*` examples are **synthetic** and do not come from manufacturers. They must not serve as empirical evidence for thesis experiments.
- Imported files have a 5 MB limit. The local PostgreSQL catalogue stores photometry and quality reports, with filtering and comparison selection. Original bytes are archived locally by SHA-256. User accounts, CAD/DIALux integration and automatic deletion are not implemented.
- Results in the current interface are identified by filenames. The interface assigns distinct names when collisions occur, and the analysis layer still excludes candidates whose filename matches the reference filename. A future catalogue import will use the SHA-256 identifier instead.
- Support for symmetry codes in the parser does not prove full format compliance. Independent tests and real reference files are required.

## Proposed thesis experiments

The research dataset should contain real files from several manufacturers, with documented licenses or terms of use. Record each luminaire's functional category, symmetry, flux, power, manufacturer, type, and intended use. Manually assess proposed replacements as a reference.

Compare cosine similarity, RMSE, and justified ML methods on the same dataset using a protocol defined in advance. Euclidean distance is a proposed additional experimental metric, not a separate option in the current interface. Calculate Precision@k/Recall@k only when labels or expert judgments of relevant similarity are available. Measure computation time and the effects of grid resolution, rotation, symmetry, and data anomalies; document incorrect similarity results. Evaluating potential replacements requires separate criteria and labels.

Record data provenance and usage rights, code and library versions, and grid, normalization, and rotation settings. The current ML module uses `random_state=42`: PCA has 2 components, KMeans uses `n_init=10`, and Isolation Forest uses `n_estimators=100` and `contamination=0.15`. These settings describe the implementation, not validated research performance.

## Architecture

```text
app.py                 Streamlit UI
photolab/models.py     Photometric data model and validation
photolab/parsers.py    IES/LDT parsing
photolab/analysis.py   Interpolation, similarity, luminous flux, and ML
photolab/demo.py       Synthetic demonstration data generation
tests/                 Automated parser and metric tests
examples/              Exported IES/LDT examples
```

## Tests

Interfejs wymaga Streamlit >=1.51 (parametr `width="stretch"` dla tabel i wykresów).
Brakujące wartości liczbowe w tabeli jakości są puste, również w eksporcie CSV;
nie są zastępowane zerami ani tekstem w kolumnach liczbowych.

Przeglądarka katalogu: zaznacz `Browse saved catalogue` w panelu bocznym.
Filtry producenta i modelu wyszukują fragment tekstu bez rozróżniania wielkości
liter. Strony zawierają do 50 pozycji z zapisaną fotometrią. Wybór pozycji
dołącza je do istniejących wykresów i rankingu po kliknięciu `Add selected to
comparison`; do 20 wybranych rekordów pozostaje w sesji podczas zmiany strony
i filtrów. Plik obecny w zestawie jest rozpoznawany po SHA-256.
Wczytane pozycje otrzymują oznaczenie `[DB id]`, aby rozróżnić jednakowe nazwy.
Przeglądanie wymaga migracji do `003`; nie ma nowej migracji dla przeglądarki.

Trwała fotometria: migracja `003` dodaje tabelę `photolab.photometries`.
Uruchom `python -m photolab.database` przed zapisem z interfejsu.
Zwykłe uruchomienie pomija kosztowną migrację producentów `008`; jej wdrożenie
wymaga osobnej zgody i jawnej flagi. Preflight, kontrolę spójności i rollback
opisuje [instrukcja migracji producentów](docs/MANUFACTURER_SEARCH_MIGRATION.md).
Przycisk zapisu zachowuje teraz również natywne kąty, macierz, jednostki
i metadane oprawy. API `load_stored_photometry(url, file_id)` odtwarza model.
Starsze rekordy wymagają ponownego wgrania i zapisania pliku, aby uzupełnić
fotometrię. Zapis w interfejsie archiwizuje też oryginalne bajty w prywatnym magazynie.

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Linux/macOS:

```bash
.venv/bin/python -m pytest -q
```

Tests cover synthetic parser and calculation cases and a mocked Streamlit interface test. The interface test does not replace checking the application in a browser. Passing the test suite does not establish support for every IES/LDT variant or effectiveness on manufacturer data.

## Technical references used for the implementation

- [IES LM-63 format documentation and symmetry rules](https://web.mit.edu/4.455/software/lightscape/Docs/Lightscape%20User%20Guide.pdf).
- [EULUMDAT fields and data layout](https://docs.agi32.com/PhotometricToolbox/Content/Open_Tool/eulumdat_file_format.htm).
- [EULUMDAT symmetry reduction, encoding, and examples](https://github.com/123VincentB/eulumdat-py/blob/main/docs/eulumdat_format.md).

Technical documentation supports format implementation but does not replace obtaining access to the full standards when required for final compliance verification.

Docker Compose: [lokalna aplikacja demo i historia odbioru](docs/DOCKER_DEMONSTRATION.md).

Historyczny wariant [Cloudflare Tunnel + Access](docs/CLOUDFLARE_DEPLOYMENT.md) nie jest częścią obecnego wdrożenia bez uwierzytelniania.

Docelowy wariant bez uwierzytelniania użytkowników: [Tailscale Funnel bezpośrednio do aplikacji](docs/TAILSCALE_FUNNEL_DEPLOYMENT.md), z publicznym HTTPS w `ts.net`. Po przyszłym włączeniu każdy internauta będzie mógł korzystać z dostępnych funkcji i eksportów.

Konta, bcrypt i DPAPI nie są zależnością startu. [Historyczne przygotowanie Basic Auth](docs/FUNNEL_FINAL_PREPARATION.md) zachowano wyłącznie jako historię. Bieżące ryzyka i odbiór opisuje [raport bez uwierzytelniania](docs/NO_AUTH_STAGE4B_FINAL.md). Funnel nadal pozostaje wyłączony.

Katalog: [pilotaż indeksu 009 i rollback](docs/CATALOGUE_INDEX_009_PILOT_2026-12-21.md)
na bazie izolowanej zakończono PASS. Późniejsze docelowe DDL było zatwierdzone,
ale końcowy odbiór 2C wymusił rollback; szczegóły i bloker UI opisano powyżej.

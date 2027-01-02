# Plan rozwoju PhotometryLab

2 stycznia 2027. **Etap 5B.5: [końcowy odbiór autostartu](HOST_AUTOSTART_FINAL_ACCEPTANCE.md) — PASS.**
Boot Windows 09:12:57.500 UTC i start app 09:13:28.703 UTC potwierdzone;
operator potwierdził brak ręcznego startu Dockera/kontenera. Identyczne ID,
obraz, Created, mounty i konfiguracja; always, healthy, E i PostgreSQL RO.
Przygotowany kolektor i aktualny checker ze smoke PASS. Bez zmian kodu/konfiguracji,
pełnego pytest i benchmarków. Funnel wyłączony, publikacja nieaktywowana.

2 stycznia 2027. **Etap 5B.4: [przywrócenie app](HOST_AUTOSTART_RECOVERY.md).**
Zatwierdzono i zastosowano wyłącznie services.app.restart=always w Compose
i przez docker update; docker start wznowił istniejący kontener. ID/obraz/Created,
mounty i limity zachowane. Healthy, checker ze smoke i celowany Playwright PASS.
Bez build/recreate, zmian kodu i pełnego pytest/benchmarków. Procedury serwisowe,
rollback i odczytowy odbiór po następnym restarcie przygotowane. Windows nie
restartowano, Funnel off; przyszły odbiór autostartu pozostaje do wykonania.

2 stycznia 2027. **Etap 5B.3: [diagnoza autostartu](HOST_AUTOSTART_DIAGNOSIS.md).**
Nowy boot Windows potwierdzony. App zatrzymana od 29.12 przez klienta Compose,
HasBeenManuallyStopped=true; unless-stopped zachowuje ten stan po restarcie.
Docker AutoStart=true (operator potwierdza start samoczynny), Tailscale
ForceDaemon=true, E i PostgreSQL RO dostępne. Nie zmieniono konfiguracji ani
nie uruchomiono app. Propozycja app restart=always z rollbackiem do zatwierdzenia.
Usługa nadal niedostępna, Funnel wyłączony.

29 grudnia 2026. **[Odbiór infrastruktury hosta](HOST_FINAL_ACCEPTANCE.md):**
aktualny checker ze smoke i celowany Playwright PASS. Nowego restartu Windows
nie potwierdzono: LastBootUpTime/zdarzenie 12 wskazują 18 grudnia, uptime około
11 dni. Docker Desktop AutoStart=false, operator potwierdził ręczne uruchomienie.
Bez zmian kodu/obrazu/usług. Autostart po restarcie i testy portów z drugiego
urządzenia pozostają otwarte. Lokalny GO zachowany, Funnel wyłączony.

29 grudnia 2026. **Etap 5B.2:** [minimalne poprawki techniczne](PUBLIC_READINESS_STAGE5B2.md).
Demo ukrywa szczegóły błędów, a mount benchmarku obejmuje tylko osiem potrzebnych
plików modeli i reprezentantów. Bez zmian wyników naukowych i katalogu. Operator
potwierdza licencję na cały katalog; dokument nie był niezależnie weryfikowany.
Obraz `photometrylab:stage5b2-37361de` wdrożony na loopback 8501 z rollbackiem.
Funnel pozostaje wyłączony, 5C nierozpoczęty. Pytest 573 passed, 8 skipped.

29 grudnia 2026. **Etap 5B:** [gotowość publiczna](PUBLIC_READINESS_STAGE5B.md) —
**NO-GO publiczny**, niezależnie od lokalnego GO 5A. PostgreSQL localhost,
Docker RO i zabezpieczenia CORS/XSRF potwierdzone. Operator potwierdza licencję,
ale jej dokument i zakres pozostają do weryfikacji. Odtworzono ścieżkę artefaktu
w komunikacie; szczegóły błędów klienta, autostart, dysk USB i odbiór zewnętrzny
wymagają działań/decyzji. Pytest 568 passed, 8 skipped. Aplikacja i usługi bez zmian,
Funnel wyłączony. Nie rozpoczęto 5C. Poniższe wpisy zachowują status historyczny.

29 grudnia 2026. **Etap 5A:** [GO lokalnego wdrożenia](FINAL_LOCAL_ACCEPTANCE_STAGE5A.md).
Zweryfikowano 102 źródła obrazu z baseline 7d06f32 i odtworzono wyłącznie app
na loopback 8501. 18 konfiguracji, zgodność CSV/wykresów 3D/3E, anonimowy checker
oraz 2/5 aktywnych sesji PASS; pytest 568 passed, 8 skipped. Wolniejszy filtr
modelu opisano z kontrolą starego/nowego obrazu; bez wykazanej dodatkowej regresji
wdrożenia. Stary obraz/rollback zachowane, klon kontrolny usunięty. Demo/RO/limity
bez zmian, app healthy, Funnel wyłączony. 5B nierozpoczęty.

29 grudnia 2026. **Zmiana decyzji 4B:** [brak uwierzytelniania](NO_AUTH_STAGE4B_FINAL.md).
Zakończono diagnostykę Basic Auth i anulowano wymóg ręcznego logowania.
Caddy zatrzymany i usunięty; poprzednia konfiguracja prywatnie zarchiwizowana.
Docelowy Funnel prowadzi wprost do `127.0.0.1:8501`, bez kont/bcrypt/DPAPI.
Funnel wyłączony, istniejący obraz aplikacji bez restartu i wdrożenia.
Tryb demo, baza i mounty RO oraz limity zachowane. Etapu 5 nie rozpoczęto.

28 grudnia 2026. **Etap 4B:** [odbiór Caddy](CADDY_AUTH_STAGE4B.md).
Automatycznie oba rzeczywiste konta, HTTP/WebSocket, upload, ML, eksporty
i izolacja sesji PASS; anonimowy i nieautoryzowany dostęp przez 8080 odrzucany.
Ręczny odbiór operatora oczekuje na potwierdzenie, więc 4B pozostaje otwarty.
Nie wdrażano obrazu na 8501, bez restartów i zmian kont; Funnel wyłączony.
Etapu 5 nie rozpoczęto.

28 grudnia 2026. **Etap 4A:** [diagnoza natywnego ML](NATIVE_ML_STAGE4A.md).
Odtworzono brak manifestu w domyślnym katalogu; istniejące modele i scoring
wskazano przez dwie zmienne otoczenia Windows. Bez zmian loadera, UI, bibliotek
ani artefaktów. Odbiór 1/2/4 rzeczywistych opraw: identyczne embeddingi 32D,
etykiety, score, próg i wykresy względem aktualnego Dockera. CSV: tylko CRLF/LF.
Zwykły natywny CLI bez instrumentacji również PASS. Port 8502 zwolniony,
działające app/Caddy bez zmian, Funnel wyłączony. Testy zakresu 62 passed;
pełny pytest 545 passed, 8 skipped. 4B nierozpoczęty.

28 grudnia 2026. **Etap 3E.2:** wdrożono dziewięć zatwierdzonych ustaleń
[audytu 3E.1](UI_CONSISTENCY_STAGE3E1_2026-12-28.md).
[Odbiór](UI_CONSISTENCY_STAGE3E_FINAL_2026-12-28.md): 8 konfiguracji i 2 próby
1550 px z długimi/powtarzającymi się nazwami; 17 CSV identycznych bajtowo,
wykresy i obliczenia bez zmian. Pytest 545 passed, 8 skipped. Testowe środowisko
usunięte; app/Caddy healthy, Funnel wyłączony. 4A nierozpoczęty.

28 grudnia 2026. **Etap 3D.1:** rozdzielono Local comparison i Catalogue
similarity search, dodano jawne stany wyników i osobne nazwy eksportów.
Metody, parametry, CSV i fragment/cache zachowane. Testy zakresu 59/59
oraz krótki smoke Docker PASS. [Raport](COMPARISON_RANKING_STAGE3D1_2026-12-28.md).
[Odbiór 3D.2](COMPARISON_RANKING_STAGE3D_FINAL_2026-12-28.md): PASS lokalny.
18 konfiguracji na rzeczywistych oprawach, sześć porównań LSH/Fourier
z baseline: identyczne pełne pule, surowe metryki, rotacje i CSV.
Minimalne poprawki przewijania, stanu po opróżnieniu zestawu i błędów demo;
pytest 540/8. Kontener i sieć usunięte, app/Caddy healthy, Funnel wyłączony.
Stan w chwili zamknięcia 3D: 3E nierozpoczęty.

28 grudnia 2026. **Etap 3C.1:** adapter prezentacji ML z osobnymi polami
Cluster ID, Anomaly score, Model threshold i Data quality status. Próg pochodzi
z artefaktu; braki i nieskończoności mają jawny status, równość osobną interpretację.
Predykcje i CSV bez zmian. [Zakres i testy](ML_PRESENTATION_STAGE3C1_2026-12-28.md).
28 grudnia 2026. **Etap 3C.2:** adapter PCA z osobnymi ID punktów,
stałymi kolorami klastrów 0–7, legendą i hover. Cache sesji zachowany;
współrzędne, etykiety, liczba punktów i CSV bez zmian. Testy zakresu 57/57
i smoke Docker PASS. [Raport](PCA_PRESENTATION_STAGE3C2_2026-12-28.md).
[Końcowy odbiór 3C.3](ML_PRESENTATION_STAGE3C_FINAL_2026-12-28.md): PASS lokalny.
18 konfiguracji Playwright na izolowanym Dockerze 8502, zgodność danych i CSV
z `a7c5494`, zachowane 3A/3B, katalog, izolacja sesji i pomiary zerowych odczytów
interakcji prezentacyjnych. Pełny pytest 526/8. Kontener testowy usunięty;
app/Caddy healthy bez zmian. Funnel wyłączony; 3D nierozpoczęty.

28 grudnia 2026. **Etap 3B zakończony:** responsywna siatka ośmiu rzeczywistych
reprezentantów i buforowane powiększenie bez SQL, odczytów i predykcji.
[Odbiór Docker i regresja 491/8](CLUSTER_REPRESENTATIVES_STAGE3B_2026-12-28.md).

21 grudnia 2026. **Etap 3A zakończony:** poprawiono prezentację diagnostyki
fotometrycznej bez zmiany danych, skal i porównania. Odbiór Docker obejmuje
18 wariantów układu/motywu i pełną regresję: 484 zaliczone, 8 pominiętych.
[Raport](PHOTOMETRIC_VISUALIZATION_STAGE3A_2026-12-21.md).

19 grudnia 2026. Dodano opcjonalny prototyp mmap do dok?adnego rankingu z macierzy fotometrycznych `float64` 36?19. Pilota? obejmuje wy??cznie pule utrwalone w benchmarkach; kompletno?? ca?ego katalogu, osi?gni?cie cel?w wydajno?ci i zgoda na indeks pe?ny pozostaj? wymagane. Szczeg??y: [raport prototypu](NUMERIC_SEARCH_ENGINE_PILOT_2026-12-19.md).

Aktualny harmonogram projektu i badań do 27 grudnia 2026 znajduje się w [planie ML](ML_ROADMAP.md); starsze daty i zadania poniżej są historyczne.

16 grudnia 2026. Przygotowano zmiany kontroli kompletności LSH i Fourier oraz obliczeń obrotów. Niezależny audyt syntetyczny i [pełny pomiar](PERFORMANCE.md#audyt-wyszukiwania-16122026) na tych samych 20 zapytaniach Fourier i 5 LSH pozostają otwarte; po zakończeniu odtwarzania porównać pule, top 50 i p95.

16 grudnia 2026. Dodano profil etapów wyszukiwania i test proxy połączeń w benchmark runnerze. Lekkie testy są lokalne; odczyt PostgreSQL, pełna regresja i pomiary wydajności nadal oczekują. Plan diagnostyki: [SEARCH_PERFORMANCE_AUDIT.md](SEARCH_PERFORMANCE_AUDIT.md).

10 grudnia: powstał partiowy generator indeksu Fourier oraz eksperymentalna ścieżka wyszukiwania w aplikacji i CLI; pełny eksport, kontrola aktualności całego katalogu i szersza weryfikacja pozostają zadaniami otwartymi.

12 grudnia: wykonano spójny pełny eksport kwalifikujących się rekordów, zbudowano indeks 441 413 unikalnych kształtów i sprawdzono metadane wszystkich reprezentantów wobec bazy. Zakres kontroli i jej ograniczenia opisuje [dziennik](ML_EXPERIMENTS.md).

Nowa specyfikacja ML: [ML_SPEC_AGENT.md](../ML_SPEC_AGENT.md). Pierwszy przyrost offline PCA, hybrydowego rankingu, KMeans/HDBSCAN/Isolation Forest/LOF i pomiarów na 2000 kształtach opisano w [ML_SPEC_PROGRESS.md](ML_SPEC_PROGRESS.md). Trening całego katalogu, niezależna ocena klastrów i anomalii oraz pełna integracja wyników ML z UI pozostają otwarte; dashboard ma już podgląd rankingu z próbnego indeksu.

Po scaleniu dashboardu z `main` artefakt PCA przebudowano do wersji lokalnej `pca32-v4` zgodnej z aktualnym kontraktem. Pierwszą ocenę stabilności KMeans i HDBSCAN zapisano w [ML_SPEC_PROGRESS.md](ML_SPEC_PROGRESS.md); interpretacja fotometryczna grup pozostaje otwarta.

Pilotaż ML (2026-12-06): audyt lokalnej bazy, odtwarzalny dobór 16 zapytań i 96 par oraz komplet ręcznych ocen opisano w [ML_PROTOCOL.md](ML_PROTOCOL.md) i [ML_PILOT_RESULTS.md](ML_PILOT_RESULTS.md). Wyniki pilotażu nie są końcowym pomiarem trafności.

Próba testowa (2026-12-06): przygotowano 16 nowych zapytań i 128 par wybranych przez RMSE, cosinus, LSH i pseudolosową kontrolę; szczegóły w [ML_PROTOCOL.md](ML_PROTOCOL.md).

Aktualizacja (2026-12-06): oceniono 128/128 par i wykonano ograniczone porównanie rankingów RMSE, cosinusa i PCA-16. Wyniki oraz istotny wpływ sposobu doboru kandydatów opisano w [ML_HOLDOUT_RESULTS.md](ML_HOLDOUT_RESULTS.md). Dalszy etap: protokół oceny wyników metod z pełnego katalogu; obecna próba nie wystarcza do końcowych wniosków o skuteczności wyszukiwania.

Ten dokument definiuje proponowaną kolejność działań, a nie zadania wykonane. Aktualny stan wyjściowy: MVP 0.1, 13 testów automatycznych przechodziło 2026-10-10 w środowisku przekazania.

Aktualizacja dokumentacji (2026-10-10): w [README](../README.md) doprecyzowano normalizację, metryki, obrót, ranking, jednostki i ograniczenia walidacji zakresu C. Jest to opis obecnej implementacji, nie ukończenie audytu P0 ani potwierdzenie zgodności formatowej.

## P0 — jakość danych i poprawność obliczeń [NASTĘPNE]

- [x] Schemat szerokości wiązki i natężenia na osi w kolejnych odległościach;
  pozostaje niezależna walidacja na danych referencyjnych.

- [x] Korekta generatora asymetrycznego demo: spójność obu biegunów,
  maksimum odchylonej wiązki i regresja działania diagnostyki FWHM/luksów.
  Nie stanowi to walidacji danych producentów ani pełnego audytu raportu jakości.

Pierwszy przyrost: parser LDT odrzuca niepełne zakresy C dla `Isym=2/3/4`.
Dodano cztery przypadki regresyjne odrzucania brakujących granic oraz trzy
przypadki poprawnych nierównomiernych siatek, obejmujące odbicia i C=0/360°.
Próbki są syntetyczne; pozostały audyt i walidacja na plikach producentów
pozostają do wykonania.

- [ ] Audyt parserów IES/LDT i funkcji `sample()` w kontekście obsługiwanych symetrii, jednostek, kątów oraz błędów.
- [ ] Zestaw testów numerycznych: brak ekstrapolacji, przejścia kątowe C=0/360, rotacja, normalizacja, typowe i nietypowe siatki, referencyjny rozsył izotropowy i strumień analityczny.
- [x] Regresja LDT: kolejność danych `Isym=3` (C=270°→90°) oraz odmowa importu przy braku płaszczyzny brzegowej dla `Isym=2–4`.
- [x] Diagnostyka plików: klasyfikacja `poprawny`/`z ograniczeniami`/`niekompletny`/`nieobsługiwany`/`uszkodzony`, jawne ostrzeżenia oraz eksport raportu jakości do CSV.
- [ ] Posiadanie kilku **rzeczywistych** plików różnych producentów jako odrębnej bazy testowej z potwierdzonym prawem użycia; bez dodawania ich do publicznego repozytorium automatycznie.

**Warunek ukończenia:** poprawność kluczowych obliczeń potwierdzona testami i co najmniej kilkoma ręcznie zweryfikowanymi plikami referencyjnymi; wszelkie braki dokumentowane.

## P1 — katalog i przetwarzanie większej skali

- [x] Dodawanie opraw do porównań bezpośrednio z głównego katalogu i usuwanie
  pojedynczych pozycji z zestawu sesji; wspólny limit z panelem bocznym.

- [x] Pierwszy panel obserwacji workera ZIP w Streamlit: read-only checkpointy,
  statusy i raport pojedynczej partii. Nie steruje workerem i nie szacuje czasu.
- [ ] Trwały rejestr kompletnej kolejki oraz wiarygodne łączne postępy i kontrola
  aktywności workera; panel nie obejmuje niestandardowych checkpointów.

- [x] Wybór producenta, wyszukiwanie numeru katalogowego i odświeżanie także
  bezpośrednio w głównej zakładce `Saved catalogue`.

- [x] Czytelne sterowanie zapisem ZIP w panelu bocznym, lista producentów,
  wybór istniejących stron i prezentacja numerów katalogowych / opisów.
- [ ] Zmierzyć koszt dokładnego liczenia rekordów, list producentów i paginacji
  na bazie 1,5–3 mln pozycji; bieżące wyniki są buforowane do 60 sekund, ale
  zapytania `contains`, `DISTINCT`, `COUNT` oraz `OFFSET` nie gwarantują skali.

- [x] Pierwszy etap zestawów ZIP: migracja `006`, powiązanie fotometrii z JSON
  i obrazami w zakresie jednego archiwum, podgląd i centralny trwały katalog.
- [ ] Trwała kolejka, odporność na przerwanie pomiędzy zapisem fotometrii a
  zestawem oraz bezpieczny import 28 tys. ZIP-ów po pomiarze na próbce.

- [x] Pierwszy etap metadanych produktów: osobny numer katalogowy z IES/LDT,
  marka i numer na listach oraz w wynikach Streamlit; starsze rekordy pozostają
  czytelne bez zgadywania źródła ich pola opisu.
- [ ] Powiązanie IES/LDT ze zdjęciami i JSON w partiach ZIP, trwała kolejka,
  kontrolowane uzupełnienie metadanych starszych rekordów i walidacja pochodzenia.

- [x] Wielokrotny wybór ZIP oraz sekwencyjny import katalogu ZIP przez CLI.
- [ ] Trwała kolejka ZIP z automatycznym wznawianiem po przerwaniu.
  Dostępne są lokalne checkpointy ukończonych archiwów; niepewne operacje
  wymagają ręcznej kontroli, a atomowe wznowienie na poziomie plików nadal nie istnieje.

- [x] Wersjonowany indeks cech kształtu, przebudowa indeksu w małych
  transakcjach oraz kandydaci LSH z dokładnym rankingiem końcowym (migracja `005`).
- [ ] Benchmark na reprezentatywnej kopii bazy dla 1,5–3 mln plików:
  czas importu, rozmiar tabel i indeksów, czas kandydatów, recall względem
  pełnego rankingu na oznaczonej próbce oraz obciążenie PostgreSQL.
  Dostępny jest pierwszy benchmark syntetyczny algorytmu indeksu
  (`photolab.benchmark`): zapisuje JSON/CSV, pracuje partiami i nie dotyka
  PostgreSQL. Nie zastępuje on jeszcze pomiaru na reprezentatywnej kopii bazy.
  Dostępna jest także diagnostyka tylko do odczytu istniejącej bazy
  (`photolab.database_benchmark`); mierzy rozmiar relacji i zapytania LSH,
  lecz nie tworzy reprezentatywnego zbioru testowego.

- [x] Kod importu wielu plików/ZIP, wspólna partia, limity i historia raportów
  (migracja `004`); wymaga weryfikacji ręcznej w środowisku użytkownika.

- [x] Magazyn oryginałów według SHA-256, integracja importu, pobieranie,
  kontrola integralności i podgląd ponownego parsowania.

- [x] Przeglądarka PostgreSQL: filtry producenta/modelu, strony po 50 rekordów,
  wybór zapisanej fotometrii do porównania oraz rozróżnienie nazw w interfejsie.

- [x] Kod zapisu i odczytu natywnej fotometrii w PostgreSQL (migracja `003`),
  powiązanie z SHA-256 oraz integracja z ręcznym zapisem w Streamlit.
- [ ] Weryfikacja zapisu i odczytu fotometrii na rzeczywistej bazie testowej.

- [ ] Import wsadowy katalogów/ZIP (bezpiecznie, limity rozmiaru), raport błędów i deduplikacja po SHA-256.
- [ ] Rozdzielenie identyfikatora oprawy od nazwy pliku i producenta.
- [ ] Prosty trwały magazyn metadanych (np. SQLite), tylko gdy konieczny po pomiarze skali.
- [ ] Eksport cech i danych do CSV/Parquet z identyfikatorem źródła, wersją algorytmu i parametrami siatki.
- [ ] Benchmark wydajności od 100 do 1000+ plików; bez obietnicy wydajności bez testu.

**Warunek ukończenia:** powtarzalny import zbioru, statystyki jakości, brak cichych pominięć i zapisane pochodzenie danych.

## P2 — porównania fotometryczne

- [x] Diagnostyka jednej oprawy: przekroje biegunowe C0–C180/C90–C270,
  FWHM na natywnych kątach, projekcja granic wiązki, przybliżenie luksów na osi
  i eksport CSV. Definicje i ograniczenia: [PHOTOMETRIC_DIAGNOSTICS.md](PHOTOMETRIC_DIAGNOSTICS.md).
- [ ] Walidacja diagnostyki i kątów FWHM na niezależnych plikach referencyjnych
  oraz kartach producentów (z uwzględnieniem definicji osi i szerokości).

- [ ] Jawne alternatywy metryk (np. cosinus, RMSE, korelacja/Pearson z opisem ograniczeń); porównywalne warunki testu.
- [ ] Zbadać wrażliwość rankingu na siatkę, symetrię, orientację oprawy, szum danych i dopuszczalne obroty.
- [ ] Rozdzielić `shape similarity` od filtrów potencjalnych zamienników (metadane i wymagania użytkownika).
- [ ] Wizualizacja 3D lub pełnej bryły tylko przy poprawnie zdefiniowanych danych i kątach.

**Warunek ukończenia:** porównania weryfikowalne numerycznie i interpretowalne dla projektanta.

## P3 — uczenie maszynowe i eksperyment naukowy

- [ ] Hipotezy i protokół ewaluacji z punktami odniesienia (baseline).
- [ ] Zbiór danych producentów, opis klas/etykiet lub ekspercki zestaw istotnych podobieństw.
- [ ] Przegląd cech: surowa znormalizowana siatka, deskryptory rozsyłu, wybrane cechy fizyczne.
- [ ] Ocena KMeans/IsolationForest/PCA jako metod eksploracyjnych, alternatywnie inne metody, jeżeli uzasadnione.
- [ ] Precision@k, Recall@k lub inne adekwatne miary wyłącznie przy dostępnej prawdzie odniesienia; ocena stabilności modeli i czasu pracy.
- [ ] Reprodukowalny eksperyment z seed, konfiguracją, wersją kodu i zapisanymi wynikami.

**Warunek ukończenia:** wyniki porównujące metody na prawdziwych danych, analiza błędów i ograniczeń.

## P4 — finalizacja produktu i pracy

- [x] Połączenie katalogu zapisanych opraw i raportu jakości bieżącego zestawu
  w jednej zakładce interfejsu.

- [ ] Dopracowane komunikaty, instrukcja instalacji i eksport raportu porównawczego.
- [ ] Scenariusze testów użyteczności dla projektantów oświetlenia.
- [ ] Wykresy/tabele do rozdziałów pracy, metodyka, architektura, omówienie ograniczeń.
- [ ] Kontrola poprawności terminologii, źródeł, praw do danych i rzetelności wniosków.

**Warunek ukończenia:** odtwarzalna procedura od wejściowych plików po tabele/wykresy i wnioski w pracy magisterskiej.

## Notatka dla agenta

Nie zaczynaj fazy P3 od trenowania „zaawansowanej AI” na ośmiu próbkach `DEMO_*`. Największy zysk na tym etapie przyniesie rzetelna walidacja P0 i porządek w zbiorze P1.
# Audyt techniczny 2026-12-07

Poprawiono przeliczenie pojedynczego zestawu LDT, zabezpieczono niejednostkowe
współczynniki IES, stan nawigacji ocen, zerową normę, wykluczenie SHA-256
referencji i spójność nowych cech przy ponownym imporcie. Istniejące dane nie
zostały zmigrowane. Pozostają do wykonania kontrolowana migracja i weryfikacja
pozostałych ustaleń audytu, w tym testy na niezależnych danych producentów,
badania przecieku, recall i wydajności oraz walidacja konwencji formatów.

Audyt integracyjny z 9 grudnia 2026, obejmujący zgodność 11 211 cech, oryginałów i ograniczenia danych bezwzględnych, opisuje [raport techniczny](ML_TECHNICAL_AUDIT_20261209.md). Jeden konkretny historyczny indeks źródłowy dopuszczono na podstawie kontroli sum kodu i plików; pozostałych artefaktów to dopuszczenie nie obejmuje.

## Stan końcowy PhotometryLab ML — 12 grudnia 2026

Etapy badań i integracji ML zostały wykonane. Końcowe źródło wyników, tabela mapowania materiałów do rozdziałów 5–8, ograniczenia i status testów znajduje się w [ML_FINAL_RESULTS.md](ML_FINAL_RESULTS.md). Zamrożony kandydat aplikacji i kryteria odbioru opisano w [APP_FREEZE_CANDIDATE.md](APP_FREEZE_CANDIDATE.md). Dalsze zmiany do 27 grudnia ograniczyć do korekt wykrytych w regresji, kontroli naukowej tekstu oraz problemów blokujących uruchomienie. Nie uruchamiać nowych eksperymentów ani nie zmieniać zakresu.

## Odbiór techniczny i demonstracja — 12 grudnia 2026

- [x] Ujednolicić ID klastrów 0–7 w interfejsie i CLI.
- [x] Ujednolicić język sekcji ML z resztą anglojęzycznego UI; zachować rozdzielenie jakości i nietypowości.
- [x] Dodać procedurę demonstracji na obronie oraz zasady ochrony ocen indywidualnych: [DEFENSE_DEMO.md](DEFENSE_DEMO.md).
- [x] Końcowa regresja i testy ścieżek brakujących modeli, indeksu oraz niedostępnego katalogu: 362 testy zaliczone.

## Końcowy profil wydajności i demonstracja lokalna — 19 grudnia 2026

Aktualny profil pełnych ścieżek Fourier/LSH, AppTest, diagnoza wąskich gardeł oraz plan optymalizacji i udostępnienia przez Docker + Cloudflare Tunnel znajduje się w [raporcie etapu końcowego](FINAL_OPTIMIZATION_PROFILE_2026-12-19.md). PostgreSQL, modele i magazyn pozostają lokalne; publiczny deployment nie został wykonany.

Docker Compose / Cloudflare Access: [deployment readiness](DOCKER_DEMONSTRATION.md).

Cloudflare: przygotowano [instrukcję Access i odbioru zewnętrznego](CLOUDFLARE_DEPLOYMENT.md), przypięto obraz cloudflared po digestcie oraz ograniczono liczbę uploadów i równoległych wyszukiwań w trybie demo. Publiczny start pozostaje zablokowany do konfiguracji konta i osobnej zgody użytkownika.

Historyczny wariant Funnel + Caddy i konta Basic Auth opisuje [końcowe przygotowanie](FUNNEL_FINAL_PREPARATION.md). Zastąpiono go decyzją z 29 grudnia 2026: [Funnel bez uwierzytelniania](TAILSCALE_FUNNEL_DEPLOYMENT.md), bezpośrednio do portu 8501. Publicznej publikacji nadal nie aktywowano.

Odbiór Docker: budowa Linux, healthcheck, testy Edge 2/5 sesji i zgodność predykcji Windows/Linux przeszły. Regresja: 438 passed, 8 skipped. Szczegóły: [wyniki Docker](DOCKER_DEMONSTRATION.md).

20.12.2026: etap 1 interakcji katalogu odebrany na przebudowanym obrazie Docker — fragmenty, cache sesji, liczności 008, zachowanie wyboru i izolacja dwóch sesji. Ciepłe cele spełnione; pierwszy odczyt producenta pozostaje etapem 2. Regresja: 470 passed, 8 skipped. [Wyniki](PERFORMANCE.md#interakcje-katalogu--etap-1-20122026).

Etap 2: [EXPLAIN/A-B i projekt 009](CATALOGUE_FIRST_PAGE_STAGE2_2026-12-20.md). Zalecany jeden B-tree (dokładny producent, file_id); brak wdrożenia DDL i brak zmian aplikacji. Cel pierwszego odczytu ≤2 s pozostaje do weryfikacji po osobno zatwierdzonej budowie. Regresja: 475 passed, 8 skipped.

21.12.2026: [pilotaż 009 i rollback](CATALOGUE_INDEX_009_PILOT_2026-12-21.md)
na istniejącej bazie testowej PASS; cel SQL <0,3 s spełniony. GO do wdrożenia
docelowego po osobnej zgodzie; produkcja bez 009, odbiór UI pozostaje otwarty.

Późniejszy [odbiór 2C](CATALOGUE_INDEX_009_DEPLOYMENT_2026-12-21.md): zatwierdzono
i wykonano docelowe 009; budowa i SQL PASS, ale błąd frontendu TRILUX
przerwał Playwright. Wykonano rollback, stan końcowy bez 009. NO-GO do czasu
wyjaśnienia błędu delta path i pełnego ponownego odbioru UI.

[Etap 2D](CATALOGUE_DELTA_PATH_STAGE2D_2026-12-21.md): pełna sekwencja bez 009
z bezpośrednim wyborem TRILUX nie wywołała pageerror. Brak spekulacyjnej
zmiany fragmentów; przygotowano plan izolowanego odtworzenia z 009.

[Etap 2E](CATALOGUE_DELTA_PATH_STAGE2E_2026-12-21.md): zatwierdzony eksperyment
na istniejącej bazie testowej, 54 interakcje z 009 — PASS obserwowanej
stabilności, bez reprodukcji i bez spekulacyjnej naprawy. Pięć zaznaczeń
z licznikami: zero SQL/odczytów/ML/Plotly. Instancję 8502 usunięto,
009 i tymczasowe granty cofnięto; cel pozostał bez zmian.

- [x] [Końcowy etap 2F](CATALOGUE_INDEX_009_FINAL_ACCEPTANCE_2026-12-21.md):
  docelowy 009 wdrożony i pozostawiony. 19 przypadków zgodności, 54 kolejne
  interakcje 8501, 25 pierwszych wyborów producentów i izolacja — PASS.
  Cele czasowe spełnione, zerowe odczyty zaznaczeń potwierdzone osobno.
  Regresja 475 passed, 8 skipped. Optymalizacja katalogu zamknięta; nie
  deklaruje się ustalenia przyczyny ani naprawienia wcześniejszej awarii.

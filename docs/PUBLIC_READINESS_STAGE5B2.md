# PhotometryLab — minimalne usunięcie blokerów technicznych, etap 5B.2

Data: 29 grudnia 2026. Baseline `37361de`, gałąź `perf/final-optimization`.

**PASS w zatwierdzonym zakresie 5B.2.** Nowy obraz działa healthy lokalnie
na 8501. Blokery ujawniania błędów i szerokiego mountu benchmarku usunięto.
Nie jest to aktywacja publikacji ani odbiór hosta po restarcie i z drugiego
urządzenia; te działania pozostają po stronie operatora.

## Zakres i decyzja operatora

Zrealizowano zatwierdzone ograniczenie informacji o błędach oraz mountów
benchmarku. Nie dodano logowania, Caddy, zależności ani rate limitingu.
Nie zmieniono modeli, metod, indeksów, danych, parametrów naukowych ani
wyników obliczeń. Funnel pozostaje wyłączony; nie rozpoczęto 5C.

**Deklaracja operatora:** posiadana licencja obejmuje cały katalog udostępniany
przez PhotometryLab. Zgodnie z uzupełnioną decyzją operatora nie ograniczono
katalogu, oryginałów IES/LDT, grafik, metadanych ani eksportów i nie tworzono
osobnego zbioru publicznego. Jest to przyjęta deklaracja operatora, odrębna od
niezależnej weryfikacji dokumentu licencyjnego, której w tym etapie nie
wykonano. Nie rozstrzygamy praw licencyjnych za operatora. Wyłączenie
indywidualnych ocen eksperckich zostało zachowane i technicznie wzmocnione.

## Minimalne zmiany

1. `deploy/entrypoint.py` uruchamia demo z `--client.showErrorDetails=none`.
   Nie zmienia konfiguracji natywnego trybu operatorskiego. CORS i XSRF
   pozostają aktywne; pozostałe flagi normalnego entrypointu bez zmian.
2. `app.py::_render_ml_tab`: historyczny PCA zwraca stały komunikat
   „Historical PCA index is unavailable or incompatible. Contact the operator.”
   Wyjątek i traceback pozostają w lokalnym logu backendu.
3. Ten sam przegląd wykazał dwa dodatkowe rzeczywiste ujawnienia: ścieżkę
   brakującego modelu w wyjątku loadera i brakującego pliku reprezentantów
   w komunikacie fallback. W demo usunięto te szczegóły, zachowując logowanie.
   Predykcje pozostają dostępne przy niedostępnych reprezentantach. Nie
   zastępowano poprawnych komunikatów walidacji użytkownika ogólnymi błędami.
4. `compose.yaml` montuje tylko katalog zamrożonego bundle modeli (6 plików)
   oraz `representatives.json` i `report.json` scoringu. Wszystko RO,
   `create_host_path=false`. Nie montuje całego benchmarku ani katalogu
   `ml_expert_v1`; nie usuwa plików z hosta. Ścieżki używane przez modele
   i reprezentantów zachowano. Mounty źródeł i Fourier pozostają bez zmian.

Przejrzano pozostałe bezpośrednio interpolowane wyjątki dostępne w demo.
Operacje katalogowe zwracają już sanitowane `DatabaseError`, magazyn źródeł
sanituje błędy odczytu, a podgląd obrazów błędy dekodowania. Ich komunikatów
nie zmieniano. Import i zapis operatorski pozostają niedostępne w demo.
Nie jest to nowy szeroki audyt wszystkich możliwych błędów aplikacji.

Prywatnym logiem jest lokalny log kontenera, dostępny operatorowi przez Docker,
z istniejącą rotacją json-file 10 MB × 3. Nie jest serwowany przez aplikację.
Nie umieszczono jego zawartości ani prywatnych konfiguracji w Git lub raporcie.

## Testy i dowody

Przed zmianami: 32 testy właściwe dla ML/demo/deployment PASS. Po zmianach:
36 testów celowanych PASS, w tym 5 nowych testów regresji. Pełny pytest:
**573 passed, 8 skipped, 33,13 s**.

Nowe testy `tests/test_demo_error_privacy.py` obejmują:

- AppTest dla rzeczywistych typów błędów modeli, reprezentantów i historycznego
  PCA: brak ścieżki/szczegółu w komunikacie demo, zachowany traceback w logu;
- dostępne predykcje i niezmieniony CSV przy błędzie reprezentantów;
- wykonanie entrypointu ze stubem DB/exec: `showErrorDetails=none`, XSRF i RO;
- kontrakt mountów: brak nadrzędnego benchmarku, wyłącznie wymagane cele.

Zbudowano `photometrylab:stage5b2-37361de`, ID
`sha256:77781f273b5c642179a9b4acd5d8c78a11da4c25a8889c739205378af6692a59`.
Tag wskazuje baseline; obraz zawiera opisane, przetestowane poprawki 5B.2.
Porównano 100 plików źródłowych obrazu z rzeczywistym drzewem roboczym
(normalizacja CRLF/LF): zgodność pełna. Wszystkie 8 udostępnionych plików
artefaktów ma identyczne SHA-256 jak poprzedni kontener.

Izolowany kontener na `127.0.0.1:8502` korzystał z normalnego entrypointu,
rzeczywistej bazy RO, źródeł, modeli i indeksów. Stary kontener 8501 działał
podczas tego odbioru. Wynik izolowany PASS przed wdrożeniem na 8501.

| Kontrola | Wynik |
| --- | --- |
| Dwa stałe wejścia IES/LDT, pełna inferencja | Identyczne etykiety, pełne embeddingi 32D, score i próg, bez tolerancji przybliżonej |
| CSV jakości, diagnostyki, FWHM, dystansu, ML i lokalnego rankingu | 6 eksportów bajt po bajcie identycznych ze starym 8501 |
| Dane wykresów | 25 kanonicznych zestawów danych identycznych; PCA, score, diagnostyka, ranking i reprezentanci |
| Osiem reprezentantów | Poprawny odczyt, walidacja i osiem wykresów w siatce |
| LSH / Fourier-PCA-32 | Po jednym jawnym wyszukiwaniu w izolacji, wyniki i eksporty dostępne; bez nowego benchmarku |
| Eksport wykresu | Rzeczywiste pobranie PNG przez modebar Plotly |
| Historyczny PCA | Odtworzony brak artefaktu; stały komunikat bez ścieżki, szczegóły potwierdzone wyłącznie w prywatnym logu |
| Konfiguracja efektywna | showErrorDetails none, CORS true, XSRF true, static serving false |
| Indywidualne oceny | Nieobecne w filesystemie nowego kontenera; scoring udostępnia tylko dwa wymagane JSON |

Pierwszy przebieg prywatnego sterownika zatrzymał się na próbie wybrania już
aktywnej metody LSH; poprawiono sterownik, nie aplikację. Pierwszy przebieg
na wdrożeniu miał timeout oczekiwania na pobranie PNG po wymuszonym kliknięciu;
ponowiono normalne kliknięcie widocznego przycisku. Wynik końcowy i granice
odbioru podano niżej. Nie powtarzano 18 konfiguracji ani badań naukowych.

Odbiór wdrożonego 8501 zakończony **PASS**: ponownie identyczne 6 CSV i dane
25 wykresów, poprawny PNG i bezpieczny komunikat PCA. Aktualny checker bez
uwierzytelniania z dwiema sesjami PASS: upload, ML, lokalny ranking, eksporty
i izolacja wyników; 0 błędów przeglądarki. Końcowe kontrole protokołu:
lokalny WS 101, symulowany planowany Host/Origin na backendzie 101, obcy
Origin WS 403 i PUT uploadu bez XSRF 403. Nie jest to zewnętrzny HTTPS/WSS.
Nie zwrócono badanych plików konfiguracji/sekretu/katalogu ocen przez HTTP.
Nie wykryto błędów JS/delta path ani wzorców nieobsłużonego błędu backendu
w badanym przebiegu; traceback celowo wywołanego PCA zachowano prywatnie.

Prywatne dowody w ignorowanym `deploy/private/`:
`stage5b2-image.json`, `stage5b2-build.log`,
`stage5b2-runtime-isolated.json`, `stage5b2-runtime-deployed.json`,
`stage5b2-full-inference-parity.json`, `stage5b2-isolated-backend.log`,
`stage3a-visual-stage5b2-baseline.json`,
`stage3a-visual-stage5b2-isolated.json`,
`stage3a-visual-stage5b2-deployed.json`, `stage5b2-noauth-checker.json`,
`stage5b2-final.json`, `stage5b2-rollback-validation.json`,
odpowiednie CSV/PNG i wcześniejsze nieudane przebiegi sterownika. Nieudanych
prób nie usunięto ani nie oznaczono jako PASS.

## Wdrożenie i rollback

Przed odtworzeniem aplikacji zachowano stary obraz jako
`photometrylab:rollback-stage5b2-20261229` oraz dokładne prywatne plany Compose:
`stage5b2-rollback-compose.json` i `stage5b2-deploy-compose.json`.
Rollback odtwarza poprzedni obraz i poprzednie mounty; nie wymaga zmian DB.
Plan zweryfikowano względem Compose baseline, sprawdzono jego poprawność
konfiguracji i dostępność zachowanego obrazu, bez wykonywania rollbacku.
Przywróciłby także poprzednie ograniczenia prywatności, więc Funnel musi
pozostać wyłączony. Nie wykonywano rollbacku bez potrzeby ani restartu PostgreSQL.

Po PASS izolacji odtworzono wyłącznie usługę app na `127.0.0.1:8501`.
Tag lokalny `photometrylab-app` wskazuje też nowy obraz, aby zwykłe Compose
nie wybierało starego obrazu z pamięci. Caddy nie odtwarzano. Plan rollbacku
pozostaje dostępny operatorowi na tym hoście:

```powershell
.venv\Scripts\python.exe deploy/private/stage5b2_ops.py rollback
```

Nie wykonywać rollbacku profilaktycznie. W razie rzeczywistej regresji po
odtworzeniu sprawdzić healthy, loopback i demo/RO; publikacja pozostaje wyłączona.

## Krótka checklista operatora

Do wykonania w uzgodnionym oknie — komputer nie był restartowany w 5B.2:

1. Przed restartem potwierdzić wyłączony Funnel i zachowany rollback. Potwierdzić
   w Docker Desktop start po zalogowaniu; wpis Run i poprzednie `AutoStart=false`
   nie wystarczają jako dowód faktycznego autostartu. Nie zakładać działania
   Docker Desktop przed logowaniem.
2. Potwierdzić Automatic dla PostgreSQL/Tailscale i Windows Run Unattended
   Tailscale. Zachować brak uśpienia/hibernacji przy zasilaniu sieciowym.
3. Po restarcie sprawdzić dostępność C i E (USB), tę samą literę E oraz dostęp
   Docker do mountów. Nie tworzyć zastępczych pustych katalogów artefaktów.
4. Potwierdzić app healthy, właściwy obraz, `unless-stopped` i wyłącznie
   loopback 8501. Uruchomić checker poniżej; bez importu, migracji i aktywacji Funnel.
5. Otworzyć lokalnie nową sesję: mały upload IES/LDT, ML/PCA/8 reprezentantów,
   lokalny ranking i eksport. Potwierdzić brak szczegółów błędu historycznego PCA.
6. Z drugiego własnego urządzenia LAN oraz tailnet sprawdzić odmowę portów
   5432, 8501 i 8080. Sprawdzić router: brak DMZ, przekierowań i niezamierzonych
   mapowań UPnP/NAT-PMP/PCP. Nie otwierać portów w celu uzyskania PASS.

```powershell
# Na hoście aplikacji, z repozytorium:
.venv\Scripts\python.exe scripts/check_funnel_security.py
tailscale serve status --json
tailscale funnel status
Get-NetTCPConnection -State Listen -LocalPort 5432,8501,8080 -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort

# Na drugim urządzeniu Windows; podstawić własny adres LAN, potem tailnet:
Test-NetConnection -ComputerName '<adres-hosta>' -Port 5432
Test-NetConnection -ComputerName '<adres-hosta>' -Port 8501
Test-NetConnection -ComputerName '<adres-hosta>' -Port 8080
```

Oczekiwane: SQL tylko localhost/::1, app tylko 127.0.0.1, brak 8080,
`TcpTestSucceeded=False` na drugim urządzeniu, puste trasy Serve/Funnel.
Próby z tego samego hosta nie zastępują odbioru z drugiego urządzenia.

Końcowy stan: app healthy, zero restartów/OOM, demo i PostgreSQL RO,
rootfs/mounty RO, 8 CPU / 12 GiB / 256 PID, CORS/XSRF zachowane. Usunięto
tymczasowy kontener 8502 i jego sieć; Caddy nieobecny, trasy Serve/Funnel
puste, domyślny plan `activated=false`. Dowody pozostają prywatne.

5B.2 nie rozwiązuje automatycznie ryzyka wielu anonimowych sesji i kosztownych
operacji. Pozostają istniejące limity kontenera/uploadu i semafor wyszukiwania,
bez nowego rate limitingu. Operator zachowuje decyzję o publikacji i akceptacji
ryzyka. Odbiór zewnętrzny HTTPS/WSS wymaga późniejszej, osobnej zgody.

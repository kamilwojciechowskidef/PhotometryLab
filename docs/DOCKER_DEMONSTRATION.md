# Demonstracja Docker i Cloudflare Access

Status po uruchomieniu: Docker Desktop jest zainstalowany w profilu użytkownika, poza PATH. Silnik 29.10.2, Desktop 4.103.0, Compose 5.8.1. Obraz Python 3.12.16 z przypiętymi pakietami Linux został zbudowany. Poprzednie ustalenie o braku Dockera było skutkiem sprawdzania standardowej lokalizacji zamiast celu skrótu Start Menu.

Walidacja: Compose config i budowa obrazu przeszły. Healthcheck kontenera jest healthy. Rzeczywiste testy Edge potwierdziły upload IES/LDT, eksport CSV i izolację dwóch oraz pięciu kontekstów przeglądarki. Dane sesji są rozdzielone; próbki nie stanowią długotrwałego testu obciążenia. Raporty i screenshoty pozostają w ignorowanym `deploy/private`.

## Polityka restartu i obsługa serwisowa — aktualnie 5B.4

Od 2 stycznia 2027 `services.app.restart: always`; tę samą politykę zastosowano
przez `docker update` do istniejącego kontenera i uruchomiono go bez recreate/build.
App healthy. Sam `docker stop` nie wyłącza jej trwale na kolejne restarty silnika.
Trwałe wyłączenie wymaga `restart: 'no'` w aktywnym Compose, `docker update
--restart=no photometrylab-app-1` i dopiero `docker stop photometrylab-app-1`.
Powrót wymaga spójnego przywrócenia `always` w Compose i kontenerze oraz startu.
Pełna [procedura serwisowa, rollback i odbiór po restarcie operatora](HOST_AUTOSTART_RECOVERY.md).
Funnel pozostaje wyłączony. Poniższe historyczne pomiary nie zastępują nowego odbioru.

## Aktualizacja wdrożenia 5B.2 — 29 grudnia 2026

Aktualny wariant nie używa Caddy ani uwierzytelniania; Funnel pozostaje wyłączony.
Odbiór i checklistę hosta opisuje [raport 5B.2](PUBLIC_READINESS_STAGE5B2.md).
Demo uruchamia Streamlit z `client.showErrorDetails=none`; szczegóły obsłużonych
błędów ML trafiają do lokalnego logu kontenera, nie do komunikatu użytkownika.
Nie udostępniać tego logu publicznie. Pozostaje rotacja json-file 10 MB × 3.

`BENCHMARK_STORAGE` nadal wskazuje dotychczasowy katalog nadrzędny, ale Compose
montuje z niego wyłącznie `ml-model-bundle-final-20261212` oraz
`ml-scoring-final2-20261212/representatives.json` i `report.json`, każde RO.
Nie montuje całego benchmarku ani indywidualnych ocen ekspertów. Ścieżki modeli
w kontenerze, indeksy i wyniki pozostają zgodne. Nie zmieniaj `.env` ani danych.
Starsze pomiary i warianty wdrożenia poniżej stanowią zapis historyczny.

## Przygotowanie lokalne

Na tym hoście CLI jest w `%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin`; dodaj ten katalog do PATH bieżącej sesji PowerShell przed poleceniami Docker (wymagany również `docker-credential-desktop`). Po zatwierdzeniu restartu ustawiono `.wslconfig` na 16 GB; faktyczna VM Docker wymagała dodatkowo ustawień `MemoryMiB=16384`, `Cpus=8` w Docker Desktop. Silnik potwierdził 8 CPU i 16 831 655 936 B RAM. Limit kontenera to 8 CPU/12 GiB; OMP i OPENBLAS pozostają po 2 wątki. Montowanie katalogów wymagało zatwierdzenia okien Filesharing przez użytkownika.

Prywatny `.env.docker` wskazuje pełny magazyn na E:, katalog benchmarków integracyjnych z modelami/scoringiem oraz osobne mounty indeksu i modelu Fourier. Istniejący manifest magazynu ma PASS, 4 296 756 plików, 59 166 766 708 B; trzy punktowe odczyty IES zgodziły się z SHA-256 i rozmiarami bazy. Nie powtarzano inwentaryzacji ani odtwarzania. Zwykły `.env` nie został zmieniony; Compose nie używa `rebuild_sources`.

1. Zainstaluj Docker Desktop z backendem WSL2/Linux containers. PostgreSQL pozostaje usługą Windows.
2. Na lokalnym hoście utworzono już rolę `photolab_demo` z losowym hasłem w prywatnym sekrecie. SELECT działa, UPDATE jest odrzucany nawet po przełączeniu transakcji na read-write. Audyt potwierdził brak efektywnych praw zapisu do tabel i CREATE w schematach użytkownika oraz brak własnych funkcji SECURITY DEFINER. Skrypt `deploy/provision_reader.sql` jest procedurą dla nowego środowiska; nie wykonuj ponownie CREATE ROLE. Po migracji 008 nadano już SELECT na nowej tabeli.
3. Utwórz ignorowany katalog `deploy/private`. W `database_url` zapisz URL z rolą `photolab_demo` i hostem `host.docker.internal`; hasło zakoduj zgodnie z regułami URL. Nie używaj konta postgres. Plik udostępnij wyłącznie właścicielowi i Docker Desktop.
4. W prywatnym pliku `.env.docker` ustaw `DATABASE_URL_SECRET`, `SOURCE_STORAGE`, `BENCHMARK_STORAGE`, `FOURIER_INDEX`, `FOURIER_MODEL` jako bezwzględne ścieżki Windows (preferowane ukośniki `/`). `BENCHMARK_STORAGE` to istniejący katalog zawierający zamrożone modele, scoring i model Fourier. `SOURCE_STORAGE` musi wskazywać pełny, wcześniej zweryfikowany magazyn, nigdy niepełny `rebuild_sources`. Compose nie utworzy brakujących katalogów.
5. Jeśli połączenie z hosta Docker wymaga zmiany PostgreSQL listen_addresses/pg_hba lub zapory, uzgodnij osobną, ograniczoną regułę dla sieci Docker i konkretnej roli. Nie otwieraj PostgreSQL dla Internetu ani portu na routerze.

```powershell
docker compose --env-file .env.docker config --quiet
docker compose --env-file .env.docker build app
docker compose --env-file .env.docker up -d app
docker compose --env-file .env.docker ps
```

Otwórz `http://127.0.0.1:8501`. Fourier: automatyczna konfiguracja z Compose. Wersje NumPy/scikit-learn/SciPy/joblib odpowiadają istniejącemu środowisku Windows; samo przypięcie wersji nie dowodzi zgodności wyników Linux. Weryfikuj predykcje na zapisanych przykładach bez treningu. Indeks numeryczny pozostaje wyłączony. Kontener działa jako UID 10001, z systemem plików read-only, tmpfs, limitami 8 CPU/12 GB i healthcheckiem. Aktualna polityka app to `always`; sam status unhealthy nie wymusza restartu.

Tryb `PHOTOLAB_DEMO_MODE=1` ukrywa import ZIP, monitor importu i zapis uploadów. Upload IES/LDT pozostaje analizą w pamięci sesji. Rola tylko do odczytu i read-only mounts stanowią dodatkową ochronę. W kontenerze nie ma entrypointów CLI importera, reprocessingu ani administracji; standardowy start zawsze uruchamia aplikację.

## Odbiór wymagany po uruchomieniu Dockera

Testy rzeczywistej przeglądarki odtwarza `scripts/docker_browser_smoke.py` (Playwright 1.66.1, zainstalowana przeglądarka Edge, wyniki do ignorowanego katalogu):

```powershell
.venv\Scripts\python.exe scripts/docker_browser_smoke.py --sessions 2 --features --catalogue --output deploy/private/browser-catalogue.json
.venv\Scripts\python.exe scripts/docker_browser_smoke.py --sessions 5 --features --docker "$env:LOCALAPPDATA/Programs/DockerDesktop/resources/bin/docker.exe" --output deploy/private/browser-five.json
```

Edge 159.0.4402.55, dwie sesje: pierwszy widok 4,21–4,38 s; upload IES/LDT do gotowego rankingu i eksportu 4,81–6,80 s; pokazanie ML 0,73 s; 16 wykresów Plotly. Pięć sesji równocześnie: pierwszy widok 7,05–9,18 s, upload/render 10,90–16,41 s; pokazanie ML w jednej z tych sesji 1,18 s. Eksporty CSV zawierały tylko pliki swojej sesji. Sześć próbek `docker stats` dało maksimum 41,87% CPU i 486,1 MiB RAM; są to maksima próbek, nie gwarantowane chwilowe szczyty. Pięć sesji testowało upload/render/eksport; nie wykonywano pięciu równoczesnych kosztownych wyszukiwań katalogowych. Brak OOM, healthcheck healthy, wszystkie mounty read-only, UID 10001, indeks numeryczny wyłączony.

Porównanie Windows/Linux na trzech identycznych IES/LDT z istniejącymi modelami dało zgodne etykiety, embeddingi i anomaly score (maksymalna różnica 0). Loader sprawdził sumy artefaktów; niczego nie trenowano ani nie przebudowywano. Jest to test zgodności trzech przykładów, nie dowód dla całej populacji.

Końcowy smoke bez równoległej regresji, świeże sesje przeglądarki i rozgrzane artefakty: LSH 1,64 s, Fourier 8,60 s, katalog 2,52 s. Wcześniejszy pierwszy odczyt katalogu trwał 45,34 s, a Fourier pod obciążeniem równoległej regresji 72,10 s; nie należy traktować tych serii jako porównywalnego benchmarku. Test czeka na wynik charakterystyczny dla Fourier, a nie pozostający na ekranie przycisk eksportu poprzedniego LSH. Potwierdzono poprawne eksporty obu wyszukiwań, diagnostykę/wykresy, JSON i grafikę powiązanego produktu. Odczyty PostgreSQL pochodzą z roli demonstracyjnej. W tym historycznym pomiarze 008 nie była jeszcze wdrożona; aktualny status jest podany niżej.

Pełna regresja po zmianach: 438 passed, 8 skipped, 327,40 s (częściowo równolegle z testem przeglądarki). Wyniki prywatne: `browser-two.json`, `browser-five.json`, `browser-catalogue-confirmed.json`, `browser-final-idle.json`, `linux-ml-parity.json`. Aplikacja jest uruchomiona lokalnie na `http://127.0.0.1:8501`. Funkcjonalny odbiór lokalny: GO; cel wydajności Fourier pozostaje niespełniony. Długi pierwszy odczyt katalogu i opóźnienia Windows bind mounts wymagają uwzględnienia w demonstracji. Tunel nie został uruchomiony; publikacja nadal wymaga osobnej zgody.

W dwóch niezależnych kontekstach przeglądarki (np. normalnym i incognito) załaduj różne IES/LDT. Potwierdź rozdzielenie uploadów, wybranego wzorca, wyników i zestawu katalogowego po rerunach. Sprawdź katalog, źródła i grafikę, diagnostykę, wykresy, Fourier, LSH i zapisane predykcje. Zweryfikuj brak przycisków zapisu oraz odmowę SQL INSERT/UPDATE przez rolę demonstracyjną na izolowanej bazie. Kontroluj logi i mounty przez `docker inspect`. Zmierz w przeglądarce od kliknięcia do kompletnego wyniku, osobno pierwszy i kolejne odczyty; AppTest nie zastępuje tego pomiaru. Do zatwierdzenia sesji potrzebny rzeczywisty test, nie tylko inspekcja kodu.

## Publiczne udostępnienie — Funnel bez uwierzytelniania

Decyzja z 29 grudnia 2026: [Funnel bezpośrednio do 127.0.0.1:8501](TAILSCALE_FUNNEL_DEPLOYMENT.md).
Caddy usunięto; konta, bcrypt i DPAPI nie są zależnością startu. Funnel pozostaje
wyłączony. [Raport zmiany](NO_AUTH_STAGE4B_FINAL.md) oddziela odbiór istniejącego
obrazu od wdrożenia aktualnego kodu. W tym etapie nie budowano i nie wdrażano
nowego obrazu; powyższe historyczne polecenia `build/up` nie są częścią tej zmiany.

Anonimowy dostęp lokalny, uploady, ML, ranking i eksporty sprawdza aktualny
`scripts/check_funnel_security.py --smoke --catalogue-search`. Skrypt publikacji
bez `--activate` wyłącznie waliduje plan. Po przyszłym włączeniu każdy internauta
będzie mógł korzystać z funkcji i pobierać dostępne dane.

Historia [Cloudflare Tunnel i Access](CLOUDFLARE_DEPLOYMENT.md) pozostaje do wglądu,
ale nie jest aktualną instrukcją wdrożenia ani alternatywą uruchamianą razem
z Funnel. Nie zmieniano nieaktywnego profilu Cloudflare w bazowym Compose.

Tryb demo nadal ogranicza uploady do 5 plików po 5 000 000 B i dopuszcza jedno
wyszukiwanie katalogowe naraz w procesie. Baza i montowania pozostają RO.
To ograniczenia kosztu i zapisu, nie kontrola dostępu do odczytu danych.

## Baza i migracja 008

Migracja 008 została wdrożona na bazie docelowej po osobnej zgodzie użytkownika. Wyniki, czasy i kontrola uprawnień: [odbiór migracji](MIGRATION_008_TARGET_ACCEPTANCE_2026-12-19.md). Procedura dla nowych środowisk i rollback: [instrukcja migracji](MANUFACTURER_SEARCH_MIGRATION.md).

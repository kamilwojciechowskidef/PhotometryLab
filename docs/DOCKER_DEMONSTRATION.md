# Demonstracja Docker i Cloudflare Access

Status: przygotowano konfigurację, uruchomienie kontenera jest zablokowane brakiem Docker Desktop/CLI na tym hoście. Nie wykonano testów kontenera, przeglądarki ani dwóch sesji; czasy użytkownika pozostają niezmierzone. Obrazy bazowe i dostępność Linux wheels dla przypiętych wersji wymagają sprawdzenia podczas budowy. Nie deklarujemy gotowości do publicznego udostępnienia.

Walidacja lokalna: pełna regresja 438 passed, 8 skipped; AppTest trybu demonstracyjnego potwierdza dostęp do katalogu i brak kontrolek importu oraz zapisu. Python entrypoint przechodzi kompilację. `docker compose config`, budowa obrazu i healthcheck nie były uruchomione z powodu braku Dockera. AppTest nie jest testem przeglądarkowym.

## Przygotowanie lokalne

1. Zainstaluj Docker Desktop z backendem WSL2/Linux containers. PostgreSQL pozostaje usługą Windows.
2. Administrator wykonuje osobno `deploy/provision_reader.sql` na potwierdzonej bazie `photolab_sql_restore`, ustawia hasło interaktywnie przez `\password photolab_demo`. Skrypt nie był wykonywany przez agenta. Sprawdź również uprawnienia odziedziczone przez PUBLIC i SECURITY DEFINER; rola demonstracyjna nie może mieć dostępu do funkcji zapisujących dane. Po migracji ponów GRANT SELECT dla nowych tabel.
3. Utwórz ignorowany katalog `deploy/private`. W `database_url` zapisz URL z rolą `photolab_demo` i hostem `host.docker.internal`; hasło zakoduj zgodnie z regułami URL. Nie używaj konta postgres. Plik udostępnij wyłącznie właścicielowi i Docker Desktop.
4. W prywatnym pliku `.env.docker` ustaw `DATABASE_URL_SECRET`, `SOURCE_STORAGE`, `BENCHMARK_STORAGE`, `FOURIER_INDEX` jako bezwzględne ścieżki Windows (preferowane ukośniki `/`). `BENCHMARK_STORAGE` to istniejący katalog zawierający zamrożone modele, scoring i model Fourier. `SOURCE_STORAGE` musi wskazywać pełny, wcześniej zweryfikowany magazyn, nigdy niepełny `rebuild_sources`. Compose nie utworzy brakujących katalogów.
5. Jeśli połączenie z hosta Docker wymaga zmiany PostgreSQL listen_addresses/pg_hba lub zapory, uzgodnij osobną, ograniczoną regułę dla sieci Docker i konkretnej roli. Nie otwieraj PostgreSQL dla Internetu ani portu na routerze.

```powershell
docker compose --env-file .env.docker config --quiet
docker compose --env-file .env.docker build app
docker compose --env-file .env.docker up -d app
docker compose --env-file .env.docker ps
```

Otwórz `http://127.0.0.1:8501`. W rankingu Fourier wpisz `/app/fourier-index` oraz `/app/benchmark/perf-stage2-20261212/fourier-model`. Wersje NumPy/scikit-learn/SciPy/joblib odpowiadają istniejącemu środowisku Windows; samo przypięcie wersji nie dowodzi zgodności wyników Linux. Weryfikuj predykcje na zapisanych przykładach bez treningu. Indeks numeryczny pozostaje wyłączony. Kontener działa jako UID 10001, z systemem plików read-only, tmpfs, limitami 4 CPU/8 GB i healthcheckiem. Restart `unless-stopped` obejmuje zakończenie procesu; sam status unhealthy nie wymusza restartu.

Tryb `PHOTOLAB_DEMO_MODE=1` ukrywa import ZIP, monitor importu i zapis uploadów. Upload IES/LDT pozostaje analizą w pamięci sesji. Rola tylko do odczytu i read-only mounts stanowią dodatkową ochronę. W kontenerze nie ma entrypointów CLI importera, reprocessingu ani administracji; standardowy start zawsze uruchamia aplikację.

## Odbiór wymagany po uruchomieniu Dockera

W dwóch niezależnych kontekstach przeglądarki (np. normalnym i incognito) załaduj różne IES/LDT. Potwierdź rozdzielenie uploadów, wybranego wzorca, wyników i zestawu katalogowego po rerunach. Sprawdź katalog, źródła i grafikę, diagnostykę, wykresy, Fourier, LSH i zapisane predykcje. Zweryfikuj brak przycisków zapisu oraz odmowę SQL INSERT/UPDATE przez rolę demonstracyjną na izolowanej bazie. Kontroluj logi i mounty przez `docker inspect`. Zmierz w przeglądarce od kliknięcia do kompletnego wyniku, osobno pierwszy i kolejne odczyty; AppTest nie zastępuje tego pomiaru. Do zatwierdzenia sesji potrzebny rzeczywisty test, nie tylko inspekcja kodu.

## Cloudflare Tunnel + Access — dopiero po osobnej akceptacji

W Cloudflare Zero Trust utwórz aplikację Access dla docelowej domeny, politykę Allow z jawną listą adresów e-mail promotora/operatora i domyślną odmową dla pozostałych. Włącz uwierzytelnianie OTP lub uzgodniony IdP. Nie twórz polityki Bypass. Ustaw krótki czas sesji. Skonfiguruj named Tunnel z public hostname kierującym na `http://app:8501`; WebSocket musi działać. Zapisz token w prywatnym pliku wskazanym przez `TUNNEL_TOKEN_SECRET`. Sprawdź dostępność i digest obrazu cloudflared przed uruchomieniem; przypięty tag nie został lokalnie pobrany ani sprawdzony.

Po zatwierdzeniu przez użytkownika: `docker compose --env-file .env.docker --profile tunnel up -d cloudflared`. Do tego czasu uruchamiaj wyłącznie usługę `app`. Usługa tunelu nie publikuje portów. Przed udostępnieniem sprawdź z zewnętrznej sieci odmowę dla niezalogowanego i nieautoryzowanego użytkownika oraz dostęp promotora. Zatrzymanie tunelu: `docker compose --env-file .env.docker --profile tunnel stop cloudflared`.

## Baza i migracja 008

Preflight z 19.12: docelowa baza `photolab_sql_restore`, migracje do 007, brak tabeli 008 i znacznika, zero konfliktujących blokad, estymacja 1 493 510 wierszy, relacja 16 985 743 360 B. Użyte konto administracyjne służyło wyłącznie odczytowi preflightu. Migracja nie została wykonana. Procedura wdrożenia i rollback: `MANUFACTURER_SEARCH_MIGRATION.md`; wymagane osobne zatwierdzenie i ponowne potwierdzenie braku importerów bezpośrednio przed wykonaniem. `lock_timeout` ogranicza oczekiwanie na blokadę, nie czas backfillu; wielowierszowe transakcje mogą powodować deadlock wymagający retry całej transakcji.

Aktualna konfiguracja aplikacji nadal wskazuje `data/private/rebuild_sources`. Odczyt docelowego magazynu na E: oraz odtworzonego magazynu lokalnego został odrzucony przez uprawnienia środowiska. Nie potwierdzono poprawnej ścieżki pełnego magazynu, nie zmieniono `.env`. Jest to bloker odbioru obok braku Dockera i roli demonstracyjnej. Plan zasilania Windows: Oszczędzanie energii; zalecana zmiana na Zrównoważony przez użytkownika.

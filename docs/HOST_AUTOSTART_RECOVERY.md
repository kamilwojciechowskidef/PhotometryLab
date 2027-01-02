# PhotometryLab — przywrócenie aplikacji i polityka autostartu, etap 5B.4

Data: 2 stycznia 2027. Baseline `8ec1627`, gałąź `perf/final-optimization`.

**PASS przywrócenia aplikacji i wdrożenia zatwierdzonej polityki.** Istniejący
kontener działa healthy na `127.0.0.1:8501`, z polityką `always`. Nie przebudowano
obrazu ani nie odtworzono kontenera. Odbiór automatycznego startu po **kolejnym**
restarcie Windows oczekuje na osobisty restart wykonany przez operatora.
Funnel pozostaje wyłączony; nie restartowano Windows.

## 1. Wykonana zmiana i zachowanie tożsamości

Przed zmianą zapisano prywatny inspect i efektywny Compose. Aplikacja była
`exited`, z polityką `unless-stopped`, zgodnie z diagnozą 5B.3.

W `compose.yaml` zmieniono **wyłącznie `services.app.restart`**:

```diff
-    restart: unless-stopped
+    restart: always
```

Porównanie efektywnego Compose przed/po potwierdziło, że tylko ta wartość
uległa zmianie. Nie zmieniono polityki historycznego profilu cloudflared.
Zastosowano zatwierdzone polecenia do istniejącego kontenera:

```powershell
docker update --restart=always photometrylab-app-1
docker start photometrylab-app-1
```

Kontener wystartował **2027-01-02 08:50:29.769 UTC / 09:50:29.769 CET**
i osiągnął healthy. Wyniki porównania:

| Kryterium | Wynik |
| --- | --- |
| ID kontenera i ID obrazu | Identyczne przed/po i zgodne z zaakceptowanym wdrożeniem 5B.2 |
| Obraz | `photometrylab:stage5b2-37361de`, `sha256:77781f273b5c642179a9b4acd5d8c78a11da4c25a8889c739205378af6692a59` |
| `Created` | Bez zmian: 2026-12-29 14:08:48.361 UTC |
| HostConfig | Identyczny po wyłączeniu zatwierdzonego pola RestartPolicy |
| RestartPolicy | `Name=always`, MaximumRetryCount 0 |
| Mounty i Config | Wszystkie 7 mountów oraz pełna konfiguracja kontenera identyczne |
| Stan | Running / healthy, restart count 0, OOM false |
| Publikacja portu | Wyłącznie `127.0.0.1:8501:8501`, HTTP aplikacji i healthcheck dostępne |
| Limity i uprawnienia | 8 CPU / 12 GiB / 256 PID, rootfs RO, mounty RO, cap_drop ALL, no-new-privileges |

Pełne ID kontenera i szczegóły konfiguracji zachowano prywatnie. Obraz,
entrypoint, kod aplikacji, dane, modele i indeksy nie zmieniły się.
Nie zmieniono PostgreSQL, zapory ani Tailscale. Nie wykonywano Compose up,
recreate ani build.

## 2. Odbiór funkcjonalny

Aktualny checker:

```powershell
.venv\Scripts\python.exe scripts/check_funnel_security.py --smoke `
  --output deploy/private/stage5b4-noauth-smoke.json
```

**PASS:** dwie niezależne sesje, upload IES/LDT, ML, ranking lokalny, eksporty
i izolacja wyników; 0 błędów przeglądarki. Rzeczywista rola PostgreSQL RO,
bez uprawnień administracyjnych, zapisu tabel, CREATE i niezatwierdzonych
funkcji SECURITY DEFINER objętych kontrolą.

Celowany przebieg istniejącego sterownika Playwright na jednym stałym
zestawie dwóch plików IES/LDT również **PASS**:

- ML, PCA i anomaly score, osiem zweryfikowanych reprezentantów;
- lokalny ranking oraz sześć CSV: jakości, diagnostyki, FWHM, dystansu, ML i rankingu;
- pobranie PNG przez rzeczywisty modebar Plotly;
- CSV bajt po bajcie i dane 25 wykresów identyczne z zaakceptowanymi dowodami;
- brak wykrytych błędów JS/delta path i utraty stanu, 0 `pageerror` / błędów konsoli.

Odczyt efektywnych ustawień z flag rzeczywistego procesu potwierdził:
demo=1, CORS=true, XSRF=true, `client.showErrorDetails=none`, static serving=false.
Hashe ośmiu wymaganych plików modeli i reprezentantów są identyczne z 5B.2;
indywidualne oceny ekspertów pozostają poza mountem benchmarku.

Zgodnie z zakresem nie powtarzano pełnego pytest, macierzy UI, benchmarków
ani treningu. Kod aplikacji pozostaje niezmieniony. Caddy nieobecny, Serve `{}`,
Funnel off, domyślny plan `activated=false`.

Dowody prywatne w ignorowanym `deploy/private/`:
`stage5b4-before.json`, `stage5b4-compose-before.json`, `stage5b4-update.json`,
`stage5b4-start.json`, `stage5b4-after.json`, `stage5b4-runtime.json`,
`stage5b4-noauth-smoke.json`, `stage3a-visual-stage5b4-recovery.json`,
odpowiednie CSV/PNG oraz `stage5b4-final.json`. Historycznych raportów nie zmieniano.

## 3. Bieżące zasady restartu i trwałe wyłączenie serwisowe

`always` wznawia app po starcie silnika, także gdy wcześniej jawnie ją
zatrzymano. Sam `docker stop` zatrzyma ją teraz, ale nie jest trwałym
wyłączeniem obejmującym następny restart silnika. Sam status `unhealthy`
nie wymusza restartu. Semantykę opisuje
[dokumentacja Docker](https://docs.docker.com/engine/containers/start-containers-automatically/).

**Poniższa procedura serwisowa jest instrukcją na przyszłość; nie wykonywano jej
w 5B.4.** Aby usługa pozostała wyłączona również po restarcie hosta/silnika:

1. Zaplanować przerwę i potwierdzić wyłączoną publikację. W aktywnej konfiguracji
   ustawić tylko `services.app.restart: 'no'` — wartość YAML w cudzysłowie.
2. Zastosować ją do istniejącego kontenera i zatrzymać app:

   ```powershell
   docker update --restart=no photometrylab-app-1
   docker stop photometrylab-app-1
   docker inspect --format '{{.HostConfig.RestartPolicy.Name}} {{.State.Status}}' photometrylab-app-1
   ```

   Oczekiwane: `no exited`. Spójna zmiana Compose zapobiega przywróceniu `always`
   przy następnym wdrożeniu. Jawne `docker start` lub Compose up nadal mogą
   uruchomić usługę, więc nie wykonywać ich podczas wyłączenia serwisowego.
3. Powrót: przywrócić w Compose `services.app.restart: always`, wykonać
   `docker update --restart=always photometrylab-app-1`, następnie
   `docker start photometrylab-app-1` i checker ze smoke. Zachować Funnel off.

## 4. Rollback polityki 5B.4

Przywrócić wyłącznie `services.app.restart: unless-stopped` w Compose i wykonać:

```powershell
docker update --restart=unless-stopped photometrylab-app-1
```

To cofa politykę, zachowując możliwość pozostawienia zdrowej app uruchomionej.
Jeżeli operator wymaga również powrotu do stanu zatrzymania sprzed 5B.4,
po cofnięciu polityki wykonać `docker stop photometrylab-app-1`. Odtworzy to
stan jawnego zatrzymania respektowany przez `unless-stopped` po restarcie.
Rollback nie wymaga zmiany obrazu, odtwarzania kontenera ani zmian bazy.
Nie wykonywano go w tym odbiorze.

## 5. Przygotowany odbiór po następnym restarcie Windows

**Restart wykonuje osobiście operator, w uzgodnionym oknie.** Obecny boot
Windows pozostaje z 2027-01-02 08:32:40.500 UTC. Dzisiejszy jawny start app
nie stanowi jeszcze dowodu jej samoczynnego powrotu po kolejnym boot.

Przed restartem zachować `stage5b4-final.json` i `stage5b4-after.json`.
Zawierają bieżące ID kontenera/obrazu, Created, StartedAt, konfigurację i czas
odniesienia. Nie nadpisywać ich przed zakończeniem odbioru.

1. Operator wybiera Windows **Uruchom ponownie**. Po zalogowaniu nie uruchamia
   ręcznie Docker Desktop ani kontenera i nie wydaje Compose up/start.
2. Pozwala usługom i Docker Desktop wystartować. E musi być dostępny pod tą
   samą literą; bez tworzenia zastępczych pustych katalogów mountów.
3. Uruchamia przygotowany na tym hoście prywatny, wyłącznie odczytowy kolektor:

   ```powershell
   .venv\Scripts\python.exe deploy/private/stage5b4_postreboot_check.py
   ```

   Skrypt zapisuje osobny raport z datą. Sprawdza nowy LastBootUpTime po
   punkcie odniesienia, nowy StartedAt app po boot, te same ID/Created/obraz,
   healthy, always, identyczne mounty/Config/limity, RO i puste trasy Funnel.
   Nigdy nie uruchamia ani nie aktualizuje kontenera. Jeśli Docker/app nie
   wystartują, zachowuje FAIL i kategorię blokady. Nie naprawia stanu.
4. Operator potwierdza brak ręcznej ingerencji oraz wykonuje aktualny checker:

   ```powershell
   .venv\Scripts\python.exe scripts/check_funnel_security.py --smoke `
     --output deploy/private/stage5b4-postreboot-smoke.json
   tailscale serve status --json
   tailscale funnel status
   ```

5. Zamknięcie odbioru wymaga dowodów nowego boot i samoczynnego startu,
   PASS smoke, zachowania E/mountów/demo/RO/limitów i wyłączonego Funnel.
   `PASS_READ_ONLY_CHECKS` kolektora samo nie zastępuje potwierdzenia operatora
   ani smoke. Jeśli wynik FAIL, najpierw zebrać ps/inspect/logi/czasy/listenery,
   zanim ktokolwiek uruchomi app ręcznie.

Kolektor przygotowano bez wykonywania restartu i bez deklarowania tego
przyszłego odbioru jako PASS. Kontrole portów z drugiego urządzenia i decyzja
o publicznym HTTPS/WSS pozostają osobnymi warunkami publikacji. Funnel nadal off.

# PhotometryLab — diagnostyka nieudanego autostartu, etap 5B.3

Data: 2 stycznia 2027. Baseline `a9e1467`, gałąź `perf/final-optimization`.
Dowody zbierano od 08:38 UTC, tj. 09:38 Europe/Warsaw.

**Przyczyna potwierdzona:** kontener został wcześniej jawnie zatrzymany przez
klienta Compose i zachował `HasBeenManuallyStopped=true`. Obowiązująca polityka
`unless-stopped` respektuje ten stan także po restarcie silnika Docker.
Dlatego aplikacja nie uruchomiła się i nie ma listenera 8501.

**Naprawy nie zastosowano.** Aplikacja pozostaje `exited`, port 8501 niedostępny.
Propozycja minimalnej trwałej poprawki i rollbacku znajduje się poniżej i wymaga
zatwierdzenia. Nie zmieniono kodu, konfiguracji, polityki restartu, obrazu,
modeli, indeksów, danych, PostgreSQL ani zapory. Funnel pozostaje wyłączony.

## 1. Stan przed ingerencją i chronologia

Przed testami diagnostycznymi zapisano `docker ps -a`, pełny inspect aplikacji,
logi kontenera, logi Docker Desktop/silnika, efektywny Compose, stan Windows,
procesów/usług, dysku E i listenerów oraz konfigurację tras Tailscale.
Nie uruchomiono zatrzymanego kontenera aplikacji.

| Zdarzenie | Czas UTC | Czas lokalny CET |
| --- | --- | --- |
| Ostatni start aplikacji przez Compose podczas 5B.2 | 2026-12-29 14:08:49.261 | 29.12, 15:08:49.261 |
| Żądanie API `POST …/containers/<id>/stop`, klient `compose/v5.8.1` | 2026-12-29 19:40:53.326 | 29.12, 20:40:53.326 |
| Log silnika `stopping restart-manager` dla tego samego ID | 2026-12-29 19:40:53.326 | 29.12, 20:40:53.326 |
| Zakończenie kontenera, exit 0 | 2026-12-29 19:40:54.726 | 29.12, 20:40:54.726 |
| Rzeczywisty start Windows, LastBootUpTime | 2027-01-02 08:32:40.500 | 02.01, 09:32:40.500 |
| Kernel-General Event ID 12, RecordId 10896 | 2027-01-02 08:32:41.293 | 02.01, 09:32:41.293 |
| Proces Tailscale | 2027-01-02 08:32:52.165 | 02.01, 09:32:52.165 |
| Proces PostgreSQL / start postmastera | 2027-01-02 08:32:52.455 / 08:32:53.430 | 02.01, 09:32:52.455 / 09:32:53.430 |
| Docker Desktop / backend | 2027-01-02 08:33:16.508 / 08:33:16.707 | 02.01, 09:33:16.508 / 09:33:16.707 |
| Silnik Docker zakończył inicjalizację | 2027-01-02 08:33:19.155 | 02.01, 09:33:19.155 |

Nowy restart Windows jest potwierdzony również uptime około 368 s w pierwszym
odczycie. W odróżnieniu od poprzedniego odbioru są to rzeczywiście nowe czasy
startu systemu i usług.

Stan kontenera w pierwotnym `docker ps -a`: `Exited (0) 3 days ago`.
Inspect potwierdza:

- `Running=false`, `Restarting=false`, exit code **0**, restart count **0**;
- `OOMKilled=false`, brak błędu silnika w `State.Error`;
- `StartedAt` i `FinishedAt` nadal z 29 grudnia — bez startu aplikacji po nowym boot;
- polityka **`unless-stopped`**;
- health status `unhealthy`, ale pięć zachowanych prób healthchecka z 29 grudnia
  przed zatrzymaniem ma exit 0 i failing streak 0. Nie ma nowych prób z 2 stycznia.
  Ten status zatrzymanego kontenera nie dowodzi nowej awarii działającej aplikacji;
- ten sam kontener i obraz co w 5B.2:
  `photometrylab:stage5b2-37361de`,
  `sha256:77781f273b5c642179a9b4acd5d8c78a11da4c25a8889c739205378af6692a59`.

## 2. Dowód przyczyny

Archiwalny log silnika zawiera żądanie zatrzymania, zatrzymanie restart-managera
i odpowiedź na żądanie `/stop`. ID pasuje do bieżącego kontenera. Zapisany stan
silnika odczytany RO z `config.v2.json` potwierdza:

```json
{
  "HasBeenManuallyStopped": true,
  "HasBeenStartedBefore": true,
  "RestartCount": 0
}
```

To bezpośrednio wyjaśnia pozostawienie kontenera wyłączonego po starcie Docker.
Log identyfikuje klienta Compose; nie ustalono tożsamości osoby lub skryptu,
który wysłał żądanie. Nie przypisujemy go operatorowi bez dodatkowych dowodów.

Docker dokumentuje, że `unless-stopped` zachowuje stan jawnego zatrzymania
po restarcie daemonu. `always` wznowi ręcznie zatrzymany kontener przy kolejnym
starcie daemonu; samo ręczne zatrzymanie nie powoduje natychmiastowego wznowienia.
[Dokumentacja polityk restartu Docker](https://docs.docker.com/engine/containers/start-containers-automatically/).

Nie ma dowodu, że przyczyną tej awarii była kolejność PostgreSQL/Docker,
niedostępność E albo błąd modeli. PostgreSQL wystartował przed Dockerem,
nie odnotowano nowego uruchomienia entrypointu aplikacji, a kontrola dostępności
poniżej zakończyła się powodzeniem. Nie proponujemy zmian retry entrypointu
ani usług zależnych na podstawie tej awarii.

## 3. Autostart usług i dostępność zależności

| Kontrola | Rzeczywisty wynik |
| --- | --- |
| Docker Desktop | Działa, `AutoStart=true`, wpis HKCU Run istnieje. Operator potwierdził: **„Uruchomił się sam”** |
| PostgreSQL | Running / Automatic, nowy proces i postmaster po bieżącym boot |
| Tailscale | Running / Automatic, nowy proces po boot, backend Running/Online |
| Run Unattended | Odczyt prefs: `ForceDaemon=true`, `WantRunning=true`, `LoggedOut=false`; tryb jest skonfigurowany. Nie wykonywano osobnego testu wylogowania |
| E | USB, Healthy / Online, dostępny pod literą E; około 342,48 GiB wolnego |
| Wszystkie 7 mountów aplikacji | Dostępne w teście z Dockera, każde RO; sekret bazy odczytywalny |
| Modele i reprezentanci | Osiem wymaganych plików ma identyczne SHA-256 jak w 5B.2 |
| Fourier | Katalog indeksu i modelu dostępny; manifest oraz model PCA odczytywalne |
| Źródła | Magazyn dostępny; jeden rzeczywisty plik zweryfikowany według rozmiaru i SHA-256 |
| PostgreSQL z sieci aplikacji | Połączenie rzeczywistą rolą demo działa, transakcja RO, rola bez admina, praw zapisu tabel i CREATE |
| Listenery | PostgreSQL tylko `127.0.0.1:5432` i `[::1]:5432`; brak listenera 8501 oraz 8080 |
| Limity zapisane dla aplikacji | 8 CPU / 12 GiB / 256 PID, rootfs RO, cap_drop ALL, no-new-privileges; bez zmian |
| Caddy / Funnel | Caddy nieobecny, Serve `{}`, Funnel `No serve config` |

Pole `ForceDaemon` odpowiada preferencji Windows unattended w
[kodzie klienta Tailscale](https://github.com/tailscale/tailscale/blob/main/cmd/tailscale/cli/up.go).
Zakres tego trybu opisuje [dokumentacja Tailscale](https://tailscale.com/docs/how-to/run-unattended).
Nie zmieniano ustawień Docker Desktop ani Tailscale.

Po zabezpieczeniu stanu użyto **dwóch jednorazowych kontenerów diagnostycznych
z istniejącego obrazu**, bez publikowania portów. Pierwszy odczytał wyłącznie
jeden plik metadanych daemonu RO, bez sieci, socketu Docker i dodatkowych
capabilities. Drugi jako zwykły użytkownik obrazu sprawdził mounty RO oraz
połączenie RO w tej samej sieci co aplikacja. Oba usunięto przez `--rm`.
Kontener PhotometryLab nie został uruchomiony ani odtworzony. Porównanie
przed/po potwierdziło identyczny stan, restart count, konfigurację i mounty aplikacji.

## 4. Minimalna trwała poprawka — do zatwierdzenia

Proponowana zmiana: **wyłącznie `services.app.restart` z `unless-stopped` na
`always` w Compose**, zastosowana również do istniejącego kontenera przez
`docker update`. Obraz, entrypoint, artefakty i baza pozostają bez zmian.

Ta decyzja zmienia zachowanie operacyjne: aplikacja zatrzymana jawnie wróci
po następnym starcie silnika Docker. Jeżeli wymagane jest dłuższe wyłączenie
serwisowe, operator musi je zaplanować z uwzględnieniem tej polityki.
Zachowanie `unless-stopped` wymagałoby jawnego wznowienia po każdym celowym
zatrzymaniu; pojedynczy `docker start` przywróciłby usługę, ale pozostawiłby
ten sam scenariusz przyszłego braku autostartu.

**Plan po osobnej zgodzie — poniższych poleceń teraz nie wykonywano:**

1. Zachować obecne dowody i zmienić tylko linię `restart` usługi app w Compose.
2. Zastosować politykę do obecnego kontenera i kontrolowanie wznowić aplikację:

   ```powershell
   docker update --restart=always photometrylab-app-1
   docker start photometrylab-app-1
   ```

3. Sprawdzić healthy, 127.0.0.1:8501, demo/RO/limity/CORS/XSRF i wykonać
   aktualny checker ze smoke:

   ```powershell
   .venv\Scripts\python.exe scripts/check_funnel_security.py --smoke `
     --output deploy/private/stage5b3-recovery-smoke.json
   ```

4. W uzgodnionym oknie wykonać kontrolowany restart Windows i odebrać
   automatyczny start Docker oraz app bez ręcznego Compose/start. Funnel off.
   Nie jest potrzebna przebudowa ani odtwarzanie obrazu.

**Rollback proponowanej poprawki:** przywrócić wyłącznie
`services.app.restart: unless-stopped` i wykonać:

```powershell
docker update --restart=unless-stopped photometrylab-app-1
```

To cofa zmianę polityki i może pozostawić zdrową aplikację uruchomioną.
Jeżeli operator wymaga dokładnego powrotu do dzisiejszego stanu wyłączenia,
po cofnięciu polityki jawnie zatrzymać app:

```powershell
docker stop photometrylab-app-1
```

Ten ostatni krok ponownie ustawi stan celowego zatrzymania i wyłączy dostęp.
Rollback nie wymaga zmian danych, bazy ani obrazu. Żaden z tych kroków nie
został wykonany w 5B.3.

## 5. Dowody, ograniczenia i stan końcowy

Prywatny katalog dowodów: `deploy/private/stage5b3-20270102T083840Z/`.
Zawiera stdout/stderr/metadane `docker ps -a`, inspect/logs/info/events,
odczyty Windows i efektywnego Compose, 24 ograniczone kopie logów Desktop
(maks. 2 MiB na plik) wraz z indeksem, czasy i SHA-256 kopii, wyniki probe,
`persisted-summary.json`, `probe-summary.json` i `finish-summary.json`.
Pliki zawierające prywatną konfigurację nie trafiają do Git ani terminala agenta.

Bufor `docker events` w pierwotnym odczycie był pusty; nie stanowi kompletnej
historii. Przyczynę potwierdzono zachowanym logiem API i flagą daemonu.
Nie ustalono inicjatora historycznego zatrzymania poza nazwą klienta Compose;
nie jest to brak dowodu mechanizmu obecnej awarii. Nie wykonano pełnego skanu
magazynu, inferencji, treningu, benchmarków ani smoke niedziałającej aplikacji.

**Wynik diagnostyki: przyczyna ustalona. Wynik dostępności: FAIL, świadomie
bez naprawy do czasu zgody.** Końcowy odczyt potwierdza nadal `exited`, exit 0,
restart count 0, `unless-stopped`, brak HTTP 8501, niezmienione mounty i konfigurację.
Docker działa; kontenery diagnostyczne usunięte; Caddy nieobecny, Funnel wyłączony.
Następny krok: decyzja operatora o proponowanej zmianie polityki i kontrolowanym
przywróceniu usługi. Publikacja nie została aktywowana.

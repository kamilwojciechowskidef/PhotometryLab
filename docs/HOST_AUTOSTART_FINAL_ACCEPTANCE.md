# PhotometryLab — końcowy odbiór autostartu, etap 5B.5

Data: 2 stycznia 2027. Baseline `55ae6c4`, gałąź `perf/final-optimization`.
Odbiór wykonano około 11:18–11:21 UTC / 12:18–12:21 Europe/Warsaw.

**PASS — zamknięto odbiór automatycznego startu w sprawdzonym cyklu restartu
Windows.** Docker Desktop i istniejący kontener app wystartowały samoczynnie,
aplikacja jest healthy na `127.0.0.1:8501`. Operator potwierdził brak ręcznego
uruchamiania. Checker ze smoke zakończył się PASS. Funnel pozostaje wyłączony.

Nie zmieniono kodu aplikacji, Compose, konfiguracji hosta ani usług. Nie
wykonywano start/update/up/recreate/build kontenera, restartów usług,
benchmarków ani pełnego pytest. Czynności ograniczono do odczytów, wymaganego
smoke oraz zapisu prywatnych dowodów i dokumentacji.

## 1. Nowy restart i samoczynny start

Uruchomiono wskazany, przygotowany w 5B.4 kolektor:

```powershell
.venv\Scripts\python.exe deploy/private/stage5b4_postreboot_check.py
```

Wynik: **`PASS_READ_ONLY_CHECKS`**. Raport:
`deploy/private/stage5b4-postreboot-20270102T111816Z.json`.
Punktów odniesienia `stage5b4-final.json` i `stage5b4-after.json` nie nadpisywano.

| Zdarzenie / kontrola | Rzeczywisty wynik UTC |
| --- | --- |
| Poprzedni boot z 5B.4 | 2027-01-02 08:32:40.500 |
| Nowy LastBootUpTime Windows | **2027-01-02 09:12:57.500** |
| Nowe zdarzenie Kernel-General ID 12 | 2027-01-02 09:12:58.061, RecordId 11151 |
| Proces Tailscale | 2027-01-02 09:13:08.307 |
| Proces PostgreSQL / postmaster | 2027-01-02 09:13:08.386 / 09:13:08.704 |
| Docker Desktop / backend | 2027-01-02 09:13:25.088 / 09:13:25.593 |
| Nowy StartedAt app | **2027-01-02 09:13:28.703** |
| Nowy boot po punkcie odniesienia 5B.4 | PASS |
| Start app po nowym boot, różny od jawnego startu z 5B.4 | PASS |

Nowy boot to 10:12:57.500 CET, a start app 10:13:28.703 CET. Uptime około
7603 s w odczycie uzupełniającym jest zgodny z tą datą startu systemu.
Docker ma `AutoStart=true`; PostgreSQL i Tailscale są Running / Automatic.
Tailscale jest online, z `ForceDaemon=true`.

Operator odpowiedział w trakcie odbioru:
**„Tak — Docker i aplikacja uruchomiły się samoczynnie”** na pytanie o brak
ręcznego otwierania Docker Desktop oraz brak `docker start` / `docker compose up`.
Potwierdzenie operatora uzupełnia odczyty czasów; sam status healthy nie był
traktowany jako wystarczający dowód autostartu.

## 2. Kontener, mounty, E i baza

| Kryterium | Wynik |
| --- | --- |
| ID kontenera, ID obrazu i Created | **Identyczne z 5B.4**; kontenera nie odtworzono |
| Obraz | `photometrylab:stage5b2-37361de`, `sha256:77781f273b5c642179a9b4acd5d8c78a11da4c25a8889c739205378af6692a59` |
| Restart policy | **always** |
| Stan | Running / healthy, restart count 0, OOM false |
| Config i HostConfig | Identyczne z punktem odniesienia 5B.4 |
| Wszystkie 7 mountów | Identyczne, RO; katalogi źródeł, modeli, scoringu i Fourier odczytywalne |
| Dysk E | Ta sama litera, USB, Healthy / Online |
| Źródła | Punktowy odczyt rzeczywistego pliku zweryfikowany według rozmiaru i SHA-256 |
| PostgreSQL | Połączenie z Dockera działa; transakcja i rola RO, bez admina, praw zapisu tabel, CREATE i niezatwierdzonych SECURITY DEFINER objętych kontrolą |
| Listenery | SQL tylko `127.0.0.1:5432` i `[::1]:5432`; app tylko `127.0.0.1:8501`; brak 8080 |
| Demo i zabezpieczenia | demo=1, CORS=true, XSRF=true, `client.showErrorDetails=none` |
| Limity | Zachowane: 8 CPU / 12 GiB / 256 PID, rootfs RO, cap_drop ALL, no-new-privileges |
| Funnel i Caddy | Serve `{}`, Funnel `No serve config`, Caddy nieobecny |

Pełne ID i szczegóły mountów zapisano prywatnie. Nie wykonywano pełnego skanu
magazynu źródeł. Końcowy odczyt potwierdził ten sam StartedAt podczas odbioru,
healthy oraz brak restartów/OOM i zmian konfiguracji.

## 3. Wymagany checker ze smoke

```powershell
.venv\Scripts\python.exe scripts/check_funnel_security.py --smoke `
  --output deploy/private/stage5b5-noauth-smoke.json
```

**PASS:** dwie niezależne sesje (2 i 1 plik), upload IES/LDT, ML, ranking
lokalny, eksporty jakości/ML/rankingu oraz izolacja wyników. Działały HTTP,
WebSocket i pobrania eksportów bez logowania. Nie wykryto błędów przeglądarki.
Nie uruchamiano benchmarków ani kosztownego wyszukiwania katalogowego.

Dowody prywatne w ignorowanym `deploy/private/`:

- `stage5b4-postreboot-20270102T111816Z.json` — przygotowany kolektor;
- `stage5b5-evidence.json` — boot, procesy/usługi, E, mounty, baza i deklaracja operatora;
- `stage5b5-app-inspect.json` — pełny prywatny inspect;
- `stage5b5-noauth-smoke.json` — aktualny checker ze smoke;
- `stage5b5-funnel-status.txt`, `stage5b5-final.json` — stan końcowy i wyłączony Funnel.

## 4. Zamknięcie

**5B.5: PASS.** Odbiór potwierdza samoczynny powrót usługi po wykonanym
przez operatora pełnym restarcie Windows, z zachowaniem tożsamości kontenera,
obrazu, polityki, danych i ograniczeń. Obowiązują procedury serwisowe i rollback
z [5B.4](HOST_AUTOSTART_RECOVERY.md).

Wynik dotyczy odebranego cyklu restartu. Nie zastępuje osobnych kontroli portów
z drugiego urządzenia ani decyzji o publicznym udostępnieniu i późniejszego
odbioru zewnętrznego HTTPS/WSS. Nie aktywowano Funnel ani kolejnego etapu.

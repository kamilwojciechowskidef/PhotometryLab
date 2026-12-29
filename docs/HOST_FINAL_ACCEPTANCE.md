# PhotometryLab — końcowy odbiór infrastruktury hosta

Data: 29 grudnia 2026. Baseline `3d41677`, gałąź `perf/final-optimization`.
Odczyty wykonano około 15:12–15:18 UTC (16:12–16:18 Europe/Warsaw).

**Bieżące działanie lokalne: PASS. Końcowy odbiór po restarcie: niezamknięty.**
Dane tego hosta nie potwierdzają nowego restartu Windows po 5B.2. Docker
Desktop ma `AutoStart=false`, a operator potwierdził jego ręczne uruchomienie.
Nie można uznać całego łańcucha powrotu usługi po restarcie za automatyczny.
Funnel pozostaje wyłączony; nie udzielono GO publicznego w tym odbiorze.

Nie zmieniono kodu aplikacji, obrazu, autostartu, usług, PostgreSQL, zapory,
modeli, indeksów ani danych. Nie wykonywano `docker compose up`, `docker start`,
restartów usług, treningu ani benchmarków. Użyto wyłącznie odczytów i celowanych
prób funkcjonalnych; nie naprawiano automatycznie autostartu.

## 1. Rzeczywisty stan restartu i autostartu

Operator zgłosił restart komputera. Na pytanie kontrolne odpowiedział:
**„Uruchomiono ręcznie tylko Docker Desktop”** — bez ręcznego uruchamiania
kontenera lub Compose. Ten opis zachowano oddzielnie od pomiarów.

| Dowód | Rzeczywisty odczyt UTC | Wniosek |
| --- | --- | --- |
| Windows `Win32_OperatingSystem.LastBootUpTime` | 2026-12-18 11:08:54.500 | Brak potwierdzenia świeżego restartu systemu |
| Najnowszy Kernel-General, Event ID 12 | 2026-12-18 11:08:55.059, RecordId 8894 | Niezależny odczyt dziennika potwierdza tę samą datę startu |
| Licznik `Win32_PerfFormattedData_PerfOS_System.SystemUpTime` | 965 158 s, około 11,17 dnia | Zgodny z datą 18 grudnia |
| PostgreSQL `pg_postmaster_start_time()` | 2026-12-20 10:16:31.892 | Proces bazy nie wskazuje nowego startu po 5B.2 |
| Proces usługi Tailscale | 2026-12-19 18:42:10.754 | Bieżący proces jest starszy od 5B.2 |
| Pierwszy proces Docker Desktop / backend | 2026-12-29 11:22:12.694 / 11:22:12.751 | Start sprzed wdrożenia 5B.2 |
| Kontener app `Created` / `StartedAt` | 2026-12-29 14:08:48.361 / 14:08:49.261 | Aktualny start odpowiada utworzeniu kontenera podczas 5B.2 |

Kolejny odczyt najnowszych zdarzeń startu Windows nadal wskazał 18 grudnia;
starsze zdarzenia pochodzą z 16 i 15 grudnia. Nie stwierdzono nowego zdarzenia
startu odpowiadającego zgłoszonemu restartowi. Przyczyny rozbieżności nie ustalono.

PostgreSQL i Tailscale są **Running / Automatic**. Potwierdza to aktualny stan
i konfigurację startu usług, ale nie ich odbiór po nowym restarcie. Docker
Desktop działa, jednak jego ustawienie `AutoStart=false` pozostaje bez zmian;
wpis HKCU Run istnieje, HKLM Run nie ma wpisu Docker. Sam wpis Run nie znosi
wyniku ustawienia ani deklaracji ręcznego startu. Nie znaleziono usługi
`com.docker.service`; Docker Desktop działa w dotychczasowym wariancie instalacji.

**Autostart kontenera po nowym restarcie nie został potwierdzony.** Zgadza się
ID kontenera z odbiorem 5B.2, polityka `unless-stopped` i stan healthy, lecz
brak nowego `StartedAt` po rzeczywistym restarcie. Deklarowany brak ręcznego
Compose jest odnotowany; bez obserwacji nowego cyklu startu silnika nie daje
podstaw do PASS tego kryterium.

Do zamknięcia: operator powinien potwierdzić/włączyć w Docker Desktop start
po zalogowaniu i następnie uzgodnić pełny restart Windows „Uruchom ponownie”.
Po zalogowaniu nie uruchamiać ręcznie Dockera ani kontenera przed zebraniem
dowodów. Potwierdzić nowy LastBootUpTime, nowe zdarzenie ID 12 oraz start
silnika i kontenera po tej chwili. Jeśli silnik nie wystartuje, najpierw
zapisać stan i czasy. Docker Desktop startujący po logowaniu nie daje
automatycznie gwarancji dostępności przed logowaniem.

Tailscale jest online i ma aktywny profil; tryb Windows Run Unattended nadal
wymaga potwierdzenia przez operatora. Brak rozstrzygającej wartości w odczycie
prefs nie został uznany za potwierdzenie tego trybu.

## 2. Bieżący kontener, dysk i artefakty

Obraz `photometrylab:stage5b2-37361de`, ID
`sha256:77781f273b5c642179a9b4acd5d8c78a11da4c25a8889c739205378af6692a59`.
Zgadza się z obrazem zaakceptowanym w 5B.2; nie budowano nowego obrazu.

| Kontrola | Stan bieżący |
| --- | --- |
| App | healthy, ten sam kontener co 5B.2, restart count 0, OOM false |
| Restart policy | `unless-stopped`; wymaga działającego silnika Docker |
| Binding | Wyłącznie `127.0.0.1:8501:8501` |
| Uprawnienia i limity | Demo=1, rootfs RO, wszystkie trwałe mounty RO, 8 CPU / 12 GiB / 256 PID, cap_drop ALL, no-new-privileges |
| Streamlit | `client.showErrorDetails=none`, CORS true, XSRF true, static serving false |
| E | NTFS, Healthy / Online, USB, ta sama litera; około 342,46 GiB wolnego miejsca |
| Modele | Rzeczywisty bundle ładuje się; 8 plików modeli i reprezentantów ma identyczne SHA-256 jak w 5B.2 |
| Indeksy | Skonfigurowane pliki manifestu indeksu Fourier i modelu PCA dostępne; nie przebudowywano indeksów ani nie wykonywano benchmarku |
| Źródła | Mount dostępny; punktowy odczyt źródła zgodny z SHA-256 i rozmiarem |
| Dane eksperckie | Indywidualne oceny niezamontowane w benchmarku kontenera; pozostały tylko zatwierdzone artefakty |
| Zasilanie | AC: sleep 0 i hibernate 0; odczyt bez zmiany ustawień |

Dostępność E i mountów jest potwierdzona **teraz**. Ich dostępność po nowym,
udokumentowanym restarcie nadal wymaga odbioru. Nie wykonywano pełnego skanu
magazynu źródeł. Nie znaleziono działającego procesu importera w kontroli
obejmującej istniejące entrypointy importu.

## 3. PostgreSQL i ekspozycja sieciowa

- Efektywne `listen_addresses=localhost`, `pending_restart=false`.
- Listenery PostgreSQL wyłącznie `127.0.0.1:5432` oraz `[::1]:5432`.
- Rzeczywiste połączenie z Dockera działa. Checker potwierdza rolę RO, brak
  uprawnień administracyjnych, zapisu tabel, CREATE oraz niezatwierdzonych
  funkcji SECURITY DEFINER objętych kontrolą.
- Aplikacja wyłącznie `127.0.0.1:8501`. Brak listenerów 8080 i 8502.
- Caddy nieobecny. Tailscale Running/Online, trasy Serve `{}`, Funnel
  `No serve config`; domyślny plan ma `activated=false`.
- Profile zapory aktywne, brak wpisów portproxy. Odczyt lokalny nie zastępuje
  kontroli z innego urządzenia ani przeglądu przekierowań routera.

Nie otwierano portów, nie zmieniano HBA ani uprawnień bazy. Nie aktywowano Funnel.

## 4. Aktualny checker i celowany smoke

Wykonano:

```powershell
.venv\Scripts\python.exe scripts/check_funnel_security.py --smoke `
  --output deploy/private/host-final-noauth-smoke.json
```

**PASS:** dwie niezależne sesje, upload IES/LDT, ML, ranking lokalny, eksporty
oraz izolacja wyników; HTTP i ramki WebSocket działają. Sesje miały odpowiednio
2 i 1 plik, eksporty nie zawierały danych drugiej sesji; 0 błędów przeglądarki.
Nie użyto flagi kosztownego wyszukiwania katalogowego.

Dodatkowy celowany przebieg istniejącego sterownika Playwright na jednym
stałym zestawie dwóch wejść zakończył się **PASS**:

- ML, PCA, anomaly score i osiem rzeczywistych reprezentantów;
- ranking lokalny oraz sześć CSV: jakości, diagnostyki, FWHM, dystansu, ML i rankingu;
- rzeczywiste pobranie PNG przez modebar Plotly;
- te CSV bajt po bajcie oraz dane 25 wykresów identyczne z dowodem 5B.2;
- stały, bezpieczny komunikat niedostępnego historycznego PCA;
- 0 `pageerror`, 0 błędów konsoli, brak wykrytych błędów delta path i utraty stanu.

Nie powtarzano pełnego pytest, treningu, benchmarków naukowych ani macierzy UI.
Kod aplikacji nie zmienił się. Te wyniki potwierdzają działanie bieżącego runtime,
nie udowadniają automatycznego powrotu usługi po nowym restarcie Windows.

Dowody prywatne w ignorowanym `deploy/private/`:
`host-final-windows.json`, `host-final-inventory.json`,
`host-final-boot-followup.json`, `host-final-noauth-smoke.json`,
`stage3a-visual-host-final.json`, odpowiadające CSV/PNG,
`host-final-port-checks.ps1` i końcowy `host-final-finish.json`.
Nie umieszczono w Git prywatnych adresów, hostname, URI bazy ani konfiguracji.
Końcowy odczyt potwierdził niezmienione ID/czas startu kontenera, obraz,
mounty i limity; app healthy, zero restartów/OOM, Caddy absent, Funnel off.

## 5. Dokładne polecenia z drugiego urządzenia

Przygotowano **prywatny `deploy/private/host-final-port-checks.ps1`** z sześcioma
gotowymi poleceniami `Test-NetConnection`, zawierającymi rzeczywisty odczytany
adres LAN tego hosta i jego IPv4 Tailscale. Nie zawiera sekretów. Operator
może skopiować wyłącznie ten skrypt na drugie własne urządzenie Windows;
nie kopiować `.env`, sekretów ani pozostałych dowodów. Uruchomić jego polecenia
interaktywnie, bez zmieniania polityki wykonania PowerShell.

Na drugim urządzeniu w tym samym LAN sprawdzić trzy porty celu LAN; następnie
na urządzeniu należącym do uprawnionego tailnet sprawdzić trzy porty celu
Tailscale. Przed testem potwierdzić prawidłowy adres, aktywność hosta i łączność
LAN/tailnet — sama niedostępność hosta nie dowodzi ochrony portów.

Pełny wariant interaktywny, bez publikowania prywatnych adresów w Git:

```powershell
# Na DRUGIM urządzeniu Windows. Wprowadzić adresy ze skryptu prywatnego.
$photolabLanTarget = Read-Host 'PhotometryLab host LAN IPv4'
Test-NetConnection -ComputerName $photolabLanTarget -Port 5432 -InformationLevel Detailed
Test-NetConnection -ComputerName $photolabLanTarget -Port 8501 -InformationLevel Detailed
Test-NetConnection -ComputerName $photolabLanTarget -Port 8080 -InformationLevel Detailed

$photolabTailnetTarget = Read-Host 'PhotometryLab host Tailscale IPv4'
Test-NetConnection -ComputerName $photolabTailnetTarget -Port 5432 -InformationLevel Detailed
Test-NetConnection -ComputerName $photolabTailnetTarget -Port 8501 -InformationLevel Detailed
Test-NetConnection -ComputerName $photolabTailnetTarget -Port 8080 -InformationLevel Detailed
```

Oczekiwane: **`TcpTestSucceeded=False` we wszystkich sześciu kontrolach**.
Wyniki zapisać prywatnie wraz z datą, wskazaniem urządzenia i sieci. Ostrzeżenie
o braku odpowiedzi ICMP nie zastępuje wyniku TCP. W razie `True` wstrzymać
publikację i ustalić drogę dostępu; nie zmieniać automatycznie zapory.
Sprawdzić również router: brak DMZ i niezamierzonych mapowań portów
(ręcznych, UPnP/NAT-PMP/PCP). Testów z drugiego urządzenia nie wykonano z agenta.

## 6. Pozostałe warunki GO publicznego

| Kryterium | Wynik | Warunek zamknięcia |
| --- | --- | --- |
| Rzeczywisty restart po 5B.2 | Niepotwierdzony; trzy źródła wskazują start Windows 18 grudnia | Udokumentować nowy pełny restart tego hosta |
| Automatyczny start Docker Desktop | FAIL dla odbioru bez ingerencji: AutoStart false, operator uruchamiał ręcznie | Ustawić/potwierdzić autostart i odebrać po restarcie bez ręcznego startu |
| PG/Tailscale po nowym restarcie | Running/Automatic teraz; odbiór po restarcie niepotwierdzony | Potwierdzić nowe czasy startu i online, w tym Run Unattended |
| Automatyczny powrót kontenera | Polityka poprawna, brak nowego cyklu startu | Potwierdzić start kontenera po starcie silnika, bez Compose/start operatora |
| Obraz, healthy, demo/RO/limity/CORS/XSRF | PASS bieżącego stanu | Zachować przy ponownym odbiorze |
| E/mounty/artefakty/źródła | PASS bieżącego stanu | Potwierdzić dostępność po rzeczywistym restarcie |
| Checker, upload, ML, reprezentanci, ranking i eksporty | PASS | Zachować; powtórzyć krótki smoke po nowym restarcie |
| Porty z drugiego urządzenia i router | Oczekuje na operatora | Sześć kontroli TCP, weryfikacja routera i zapis dowodów |
| Licencja | Operator potwierdził objęcie całego katalogu; odrębne od niezależnej weryfikacji dokumentu | Deklaracja z 5B.2 zachowana; bez ograniczania katalogu i eksportów |
| Ryzyko publicznej usługi anonimowej | Istniejące limity, brak nowego rate limitingu | Decyzja operatora o akceptacji ryzyka dostępności i jawności eksportów |
| Funnel / Caddy | Funnel off, Caddy absent | Pozostawić tak do osobnej decyzji; następnie zewnętrzny odbiór HTTPS/WSS |

Lokalny GO pozostaje zachowany. Ten raport nie zamyka warunku infrastrukturalnego
po restarcie i nie aktywuje publikacji. Najbliższy krok to wyjaśnienie rozbieżności
restartu i odbiór autostartu oraz testy portów z drugiego urządzenia.

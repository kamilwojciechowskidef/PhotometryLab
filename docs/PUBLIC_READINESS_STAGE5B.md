# PhotometryLab — gotowość do publicznego udostępnienia, etap 5B

**Uzupełnienie 5B.2:** operator potwierdza, że posiadana licencja obejmuje cały
katalog udostępniany przez PhotometryLab, w tym oryginały, grafiki, metadane
i eksporty. Nie ograniczamy zbioru. Jest to deklaracja operatora, odrębna od
niezależnej weryfikacji dokumentu licencyjnego, której nie wykonano. Oceny
indywidualne ekspertów pozostają wyłączone. Aktualny odbiór poprawek:
[raport 5B.2](PUBLIC_READINESS_STAGE5B2.md). Poniższe wyniki zachowują stan
historycznego audytu 5B.

Data: 29 grudnia 2026. Baseline: `39f54e9`, gałąź `perf/final-optimization`.
Obraz działający: `photometrylab:stage5a-7d06f32`.

**Wynik: NO-GO dla publikacji.** Lokalny GO z 5A pozostaje aktualny. Brakuje
udokumentowanej weryfikacji praw do anonimowego udostępniania podłączonego zbioru
(operator potwierdził licencję, lecz nie podał jeszcze dokumentu i zakresu); odtworzono
ujawnienie względnej ścieżki artefaktu w komunikacie, a szczegółowe błędy
Streamlit pozostają włączone. Gotowość po restarcie i część kontroli sieciowych
wymagają odbioru operatora. Techniczny PASS checkera nie stanowi zgody na publikację.

Nie aktywowano Funnel, nie zmieniono aplikacji, obrazu, konfiguracji usług,
zapory, PostgreSQL, danych, modeli ani indeksów. Nie restartowano komputera
ani usług. Nie rozpoczęto 5C. Wszystkie proponowane zmiany poniżej są planem,
nie wykonanymi działaniami.

## 1. Metoda i granice dowodów

Wykonano odczyt efektywnej konfiguracji Windows, Docker, PostgreSQL i Tailscale,
zapytania inwentaryzacyjne w transakcjach RO oraz ograniczone próby HTTP,
WebSocket i przeglądarkowe na lokalnym `127.0.0.1:8501`. Wykorzystano istniejący
sterownik Playwright/Streamlit i wcześniejsze audyty sieci. Nie powtarzano
regresji naukowej, benchmarków katalogowych ani macierzy UI 3A–3E.

Dowody są w ignorowanym `deploy/private/`:

- `stage5b-database.json`: rzeczywiste ustawienia i reguły HBA, migracje, schemat;
- `stage5b-host.json`: usługi, listenery, zapora, portproxy, zasilanie i dyski;
- `stage5b-runtime.json`: kontener, RO, efektywne opcje Streamlit, Tailscale i plan;
- `stage5b-data-inventory.json`: dokładne liczebności i ograniczona próba kluczy metadanych;
- `stage3a-visual-stage5b-safety-final.json`: końcowe kontrole przeglądarkowe i protokołu;
- `stage5b-historical-path-error.png`: prywatny screenshot odtworzonego komunikatu;
- `stage5b-final.json`: końcowa kontrola niezmienionego wdrożenia.

Wynikiem końcowego sterownika bezpieczeństwa jest `PASS_WITH_FINDING`, nie pełny
PASS bezpieczeństwa. Wstępny przebieg sterownika zatrzymał się na ukrytym
tekście rozwijanego raportu jakości; poprawiono prywatny kolektor i sprawdzono
eksport jakości. Wstępny zwykły GET nie był poprawnym testem Upgrade WS, a POST
nie był metodą uploadu; wnioski protokołu oparto wyłącznie na końcowych
handshake'ach i PUT. Nie zmieniano kodu aplikacji z powodu tych prób.

Nie publikujemy rzeczywistego hostname, adresów hosta, nazw kont, URI bazy,
konfiguracji prywatnej ani treści źródeł. Konkretny hostname operator odczyta
z prywatnego dowodu runtime. Zewnętrzny HTTPS/WSS pozostaje nieprzetestowany,
ponieważ publikacja jest wyłączona.

## 2. PostgreSQL i sieć

Wykorzystano wcześniejsze prywatne plany i dowody:
`postgresql-localhost-plan-20261220.md`, `postgresql-localhost-change-20261220.json`,
`postgresql-localhost-connectivity-20261220.json` oraz audyty
`funnel-final/host-readiness.json` i `funnel-final/firewall-review.json`.
Historyczny wildcard został już ograniczony w zatwierdzonej operacji
20 grudnia; nie jest aktualnym stanem.

| Kontrola | Rzeczywisty wynik |
| --- | --- |
| `listen_addresses`, port | `localhost`, `5432`; `pending_restart=false`; listenery tylko `127.0.0.1` i `::1` |
| Aktywny `pg_hba.conf` | Plik wskazany przez działający serwer; 6 reguł: 2 local i 4 host loopback, SCRAM-SHA-256; bez błędów konfiguracji |
| Konfiguracja SQL | Brak błędów `pg_file_settings`; migracje 001–009 obecne; `ssl=off` — nie dowodzi szyfrowania transportu PostgreSQL |
| Docker → PostgreSQL | Bieżący checker łączy się; rola aplikacji RO, bez uprawnień administracyjnych, zapisu tabel, CREATE i funkcji SECURITY DEFINER objętych kontrolą |
| Aplikacja / dawna brama | App wyłącznie `127.0.0.1:8501`; brak listenera 8080 i aktywnego Caddy |
| Windows Firewall | Domain/Private/Public włączone, domyślnie inbound Block / outbound Allow |
| Reguły szczegółowe | 65 powiązanych kandydatów ActiveStore: 64 Allow, 1 Block, wszystkie ze statusem `CategoryDisabled`; samo wyliczenie nie dowodzi efektywnego dopuszczenia ani blokady ruchu z innego urządzenia |
| Portproxy | Brak wpisów w odczycie `netsh interface portproxy show all` |
| WinNAT | Odczyt `Get-NetNatStaticMapping` niedostępny (`CimException`); nie uznano tego za dowód braku mapowań |
| Próby na własne adresy inne niż loopback | 0 udanych połączeń z 12: 4 adresy × 5432/8501/8080; to próby z tego samego hosta |
| Tailscale | Running/Online, brak tras Serve/Funnel; nie wykonano próby z drugiego urządzenia tailnet |

**Nie ma obecnie podstaw do nowej zmiany `listen_addresses` ani restartu PostgreSQL.**
Ustawienie RO w połączeniu audytowym nie jest dowodem globalnego trybu RO
serwera; osobno zweryfikowano uprawnienia rzeczywistej roli aplikacji.

Przed publikacją operator powinien z innego własnego urządzenia LAN oraz tailnet
sprawdzić odmowę połączeń do 5432, 8501 i 8080, a w routerze brak przekierowań,
DMZ i niezamierzonych mapowań UPnP/NAT-PMP/PCP. Nie wprowadzano zmian routera
ani zapory. Funnel nie wymaga otwierania tych portów routera.

Gdyby przyszła kontrola wykazała ponownie wildcard: wstrzymać publikację,
zachować kopię aktywnego pliku i ACL, przedstawić operatorowi zmianę wyłącznie
`listen_addresses` na `localhost` oraz okno restartu PostgreSQL. Dopiero po
odrębnej zgodzie wykonać zmianę i sprawdzić SQL, listenery, Docker i RO.
Rollback: odtworzyć dokładną kopię sprzed tej operacji i ponownie uruchomić
PostgreSQL w zatwierdzonym oknie; Funnel musi pozostać wyłączony. Przywrócenie
szerokiego nasłuchu nie daje GO publicznego. Historycznej kopii sprzed
ograniczenia nie należy automatycznie przywracać do aktualnej konfiguracji.

## 3. Dane dostępne anonimowo i prawa do udostępniania

Brak logowania oznacza, że każdy odbiorca opublikowanego adresu otrzyma funkcje
demo dostępne obecnie lokalnie. Pochodzenie z witryny producenta lub możliwość
pobrania pliku nie są w tym audycie uznawane za zgodę na redystrybucję.

Dokładna inwentaryzacja metadanych bazy:

| Zasób | Liczba | Znaczenie i granica interpretacji |
| --- | ---: | --- |
| `photometries` | 1 491 513 | Rekordy fotometrii |
| `photometry_files` | 1 551 720 | Rekordy plików; nie są dowodem dostępności wszystkich oryginalnych bajtów |
| `file_aliases` | 1 560 177 | Aliasy/nazwy, potencjalnie powtarzające się |
| `import_batches` | 27 654 | Pochodzenie importów, bez rejestru zgód |
| `zip_product_bundles` | 1 372 918 | Powiązane pakiety produktów |
| `zip_bundle_assets` | 4 291 205 | IES 1 372 918; JPG 1 372 918; JSON 1 372 918; LDT 172 451 |

To pełne liczniki tabel, nie estymaty `pg_stat_user_tables` i nie skan zawartości
wszystkich archiwów. Sprawdzono tylko klucze 3 sidecarów JSON oraz próbę
pochodzenia 25 grup importów. W tych próbach nie znaleziono informacji
licencyjnej. Schemat nie ma dedykowanych pól praw/licencji/NDA. Nie dowodzi to,
że takie dokumenty nie istnieją poza aplikacją. Operator w trakcie audytu
potwierdził: „pliki są pobrane na licencji, która na to pozwala”. Jest to
deklaracja operatora o zgodzie, nie brak zgody. Poproszono o nazwę/link lub
ścieżkę dokumentu i zakres obejmujący oryginały, metadane oraz grafiki;
ich niezależna weryfikacja pozostaje otwarta.

| Powierzchnia anonimowego dostępu | Co może otrzymać odbiorca | Status praw |
| --- | --- | --- |
| Katalog i metadane | Producenci, produkty, nazwy plików, parametry i rekordy katalogowe | Niepotwierdzone dla podłączonego zbioru |
| Oryginały IES/LDT | Pobranie oryginalnego źródła, gdy magazyn ma odpowiedni plik | Niepotwierdzone; poprawny hash nie potwierdza licencji |
| Powiązane produkty | Grafiki JPG, informacje JSON i metadane prezentowane przez podgląd | Niepotwierdzone także dla obrazów, marek i opisów |
| Ranking i wizualizacje | Wybrane rekordy, metryki, rozsyły oraz eksporty CSV i wykresów | Wynik pochodny nie usuwa automatycznie ograniczeń danych źródłowych |
| ML i 8 reprezentantów | Etykiety, score, PCA, dane prezentowanych rzeczywistych reprezentantów | Wymaga sprawdzenia pochodzenia i prawa do publicznej prezentacji reprezentantów |
| Upload użytkownika | Pliki i wyniki w jego sesji, bez operatorskiego zapisu do katalogu | Użytkownik nadal musi mieć prawo do użycia; brak gwarancji poufności publicznego URL pobrania |
| Surowe oceny ekspertów | Katalog badania istnieje w szerokim mouncie benchmarku | Dokumentacja `DEFENSE_DEMO.md` wyłącza indywidualne oceny z publikacji; nie wykazano dostępu przez UI/URL |

Klasyfikacja źródeł:

- **Publiczne źródło:** opis pochodzenia/importu może wskazywać materiały
  producentów, ale nie identyfikuje zakresu zgody na publiczne udostępnianie.
- **Licencjonowane:** operator potwierdza licencję dopuszczającą publikację.
  Nie dostarczono jeszcze dokumentu ani szczegółowego zakresu zbioru/zasobów
  pozwalającego zweryfikować to potwierdzenie. Nie oznacza to braku licencji.
- **NDA / inne ograniczenia:** nie ma zweryfikowanego rejestru pozwalającego
  wykluczyć ich obecność w podłączonych danych. Nie deklarujemy zbioru wolnego od NDA.
- **Niepotwierdzone:** cały podłączony korpus producentów i jego powiązane
  zasoby do czasu udokumentowania praw. Dane syntetyczne projektu użyte w
  testach nie legalizują publikacji korpusu producentów.

Minimalne działanie teraz: pozostawić Funnel wyłączony. Operator powinien
przygotować rejestr: źródło, właściciel praw, dokument zgody/licencji, dozwolone
pola i pliki, ograniczenia redystrybucji oraz status NDA. Jeżeli nie da się
zatwierdzić całego korpusu, zaplanować osobny profil wyłącznie zatwierdzonego
zbioru publicznego, obejmujący katalog, oryginały, obrazy, reprezentantów i
eksporty. Samo ukrycie przycisku pobierania nie rozwiązuje problemu. Nie
zmieniano obecnych danych ani indeksów. Dodatkowo proponuje się ograniczyć
mount benchmarku do niezbędnych artefaktów, bez surowych ocen eksperckich;
ich obecność w filesystemie nie jest równoznaczna z wykazanym wyciekiem HTTP.

## 4. Aplikacja bez logowania

### Potwierdzone ograniczenia

- Demo aktywne; UI zapisu/importu operatorskiego niewidoczne. Rola SQL i mounty RO.
- Limit 5 uploadowanych plików, 5 000 000 bajtów na plik i 25 000 000 łącznie;
  zapisane porównania ograniczone do 20. Kontrolowane próby 6 plików oraz
  jednego pliku 5 000 001 bajtów zostały odrzucone.
- IES/LDT są danymi wejściowymi, nie kodem. Obsługa IES Type C / `TILT=NONE`;
  odrzucono zewnętrzny TILT bez odczytu wskazanego pliku. Parser IES ogranicza
  rozmiary siatki (maksymalnie 200 000 próbek); walidacja sprawdza m.in.
  skończoność, nieujemność i osie kątowe. Nie wykonano pełnego fuzzingu parserów.
- Magazyn źródeł waliduje identyfikatory SHA-256, rozmiar i hash oraz odrzuca
  niebezpieczne ścieżki/symlinki. Podgląd obrazu ma walidację formatu i limit
  16 mln pikseli; miniatura maksymalnie 1200 px. Import ZIP nie jest udostępniony w demo.
- Modele są zaufanymi artefaktami serwera; upload nie jest ścieżką ładowania
  joblib/pickle. Mechanizmy manifestów, hashy, typów i wymiarów pozostają bez zmian.
- Kontener: 8 CPU, 12 GiB RAM, 256 PID, root filesystem i trwałe mounty RO,
  `cap_drop=ALL`, `no-new-privileges`. Te limity ograniczają kontener, nie
  gwarantują sprawiedliwego podziału zasobów między anonimowych odbiorców.

### Streamlit, protokół i ujawnianie informacji

Odczytano opcje z konfiguracji obrazu wraz z rzeczywistymi flagami PID 1:
`enableCORS=true`, `enableXsrfProtection=true`, static serving wyłączone,
telemetria wyłączona, agent API wyłączone. Wewnątrz kontenera serwer ma
`0.0.0.0:8501`; publikacja hosta pozostaje wyłącznie loopback.

Poprawne handshake WS: obcy Origin → **403**, lokalny Origin → **101**.
Host i Origin odpowiadające planowanemu hostname HTTPS → **101** w symulacji
bezpośrednio na backendzie. To nie jest zewnętrzny test TLS/WSS. PUT uploadu
bez XSRF → **403**. Nie wyłączano CORS ani XSRF i nie ma takiej propozycji.

Próby dostępu do plików konfiguracji, secretu bazy i katalogu badania nie
zwróciły ich treści: odpowiedzi były fallbackiem SPA lub odmową/brakiem zasobu.
HTTP 200 strony SPA nie został uznany za wyciek pliku. Nie zaobserwowano hasła
ani URI bazy w tych odpowiedziach; to ograniczona kontrola, nie dowód braku
wszystkich możliwych ujawnień.

**Rzeczywiste ustalenie przed publikacją:** `client.showErrorDetails='full'`.
Dodatkowo jawne uruchomienie niedostępnego historycznego PCA pokazało użytkownikowi
względną ścieżkę brakującego artefaktu. Zrzut i tekst są prywatne. Nie wykazano
w tym komunikacie hasła, URI ani prywatnej absolutnej ścieżki Windows.
Minimalny plan do osobnego zatwierdzenia: ograniczyć szczegóły błędów klienta
oraz zastąpić bezpośrednio interpolowany wyjątek w
`app.py::_render_ml_tab` / archiwum PCA bezpiecznym komunikatem; zachować
szczegóły w prywatnym logu. Sama opcja Streamlit nie usuwa tekstu jawnego
`st.warning`. Nie wykonano tych zmian w 5B. Znaczenie opcji opisuje
[dokumentacja Streamlit](https://docs.streamlit.io/develop/api-reference/configuration/config.toml).

### Sesje, koszt wyszukiwania i URL eksportów

Katalogowe kosztowne wyszukiwanie chroni nieblokujący `BoundedSemaphore(1)`
na proces: równoległa próba otrzymuje stan zajętości. To nie limit liczby
użytkowników ani częstotliwości żądań. Brakuje globalnego limitu zwykłych
sesji przeglądarkowych i limitów per odbiorca. ML, lokalne porównania i
podglądy nie są objęte tym samym semaforem. Ograniczone cache na sesję oraz
TTL odłączonej sesji 120 s nie są globalnym limitem sesji. `agentMaxSessions=100`
dotyczy wyłączonego agent API, nie przeglądarek.

Framework ma `maxUploadSize=5 MiB`, a aplikacja stosuje ostrzejszy limit
5 000 000 bajtów; `maxMessageSize=200 MiB` nie oznacza dopuszczenia tak dużego
pliku przez aplikację. Pozostaje jednak ryzyko presji na RAM/CPU przy wielu
sesjach i powtarzanych jawnych wyszukiwaniach. Odbiór 2/5 sesji z 5A nie jest
publicznym SLA ani testem odporności DoS.

Eksporty i media nie mają kontroli tożsamości: poprawny URL wygenerowanego
zasobu nie powinien być traktowany jako poufny ani jako uwierzytelnienie.
Oddzielenie stanu sesji nie jest ACL pobrania. Po publikacji należy zakładać
możliwość kopiowania danych i linków. Nie sprawdzano masowego zgadywania URL.

Operator musi zaakceptować ograniczoną dostępność anonimowej usługi albo
zatwierdzić oddzielny plan ograniczenia częstotliwości/admisji. Nie dodawano
zależności, bramy ani nowej architektury w tym etapie.

## 5. Gotowość hosta

| Element | Stan odczytany | Wymaganie operatora |
| --- | --- | --- |
| Docker Desktop | Działa; ustawienie `AutoStart=false`, jednocześnie wpis HKCU Run istnieje | Potwierdzić w UI i włączyć start po logowaniu; rozstrzygnąć rozbieżność, odebrać faktyczny start po uzgodnionym restarcie |
| PostgreSQL | Running, Automatic | Zachować; po restarcie potwierdzić localhost i Docker RO |
| Tailscale | Usługa Running, Automatic; klient online | Potwierdzić Windows Run Unattended; odczyt prefs nie dał rozstrzygającego dowodu tego trybu |
| Kontener app | `unless-stopped`, healthy, 0 restartów | Polityka działa dopiero po uruchomieniu silnika Docker; nie uruchomi kontenera celowo zatrzymanego |
| Zasilanie | AC: sleep 0, hibernate 0; DC: sleep 900 s, hibernate 2700 s; brak baterii w odczycie | Zachować brak uśpienia/hibernacji przy zasilaniu sieciowym; sprawdzić scenariusz przerw zasilania i dostępność operatora |
| Wolne miejsce | C ok. 336 GiB, E ok. 342 GiB w chwili odczytu | Monitorować miejsce, szczególnie Docker/logi; to snapshot, nie rezerwacja |
| Dyski i mounty | C: NVMe; E: USB; aktualnie online/healthy i mounty dostępne | E musi pozostać podłączony, dostępny pod tą samą literą i udostępniony Dockerowi po ponownym uruchomieniu |
| Restart / wylogowanie | Nie wykonywano | Uzgodnić okno, sprawdzić kolejność PG → Docker/mounty → app healthy → Tailscale; na tym etapie bez aktywacji Funnel |

Docker opisuje tę opcję jako start **po zalogowaniu**, co nie jest gwarancją
uruchomienia przed logowaniem użytkownika
([Docker Desktop settings](https://docs.docker.com/desktop/settings-and-maintenance/settings/)).
Na Windows ciągłość Tailscale po wylogowaniu wymaga potwierdzenia trybu
[Run Unattended](https://tailscale.com/docs/how-to/run-unattended?tab=tailscale+ui).
Nie zmieniano ustawień zasilania, autostartu, uprawnień ani polityki wykonania PowerShell.

## 6. Funnel — plan bez aktywacji i późniejszy odbiór

Tailscale `1.106.6`, backend Running, urządzenie online, MagicDNS aktywne.
Rzeczywisty hostname `*.ts.net` potwierdzono jako zgodny z `CertDomains`;
obecne capability HTTPS i Funnel, port 443 dozwolony. Dokładna nazwa jest
w prywatnym `stage5b-runtime.json`. Serve ma `{}`, Funnel `No serve config`.
Nie wydawano certyfikatu przez aktywację i nie potwierdzono zewnętrznego TLS.

Przegląd `deploy/start_funnel.py` i rzeczywiste wywołanie domyślnego `plan()`:
`PASS`, `authentication=none`, target `http://127.0.0.1:8501`, `activated=false`.
Skrypt odrzuca istniejące trasy. Nie sprawdza praw do danych ani wszystkich
kryteriów tego raportu, dlatego jego PASS nie znosi NO-GO.

Poniższa procedura uruchomienia jest przygotowana **wyłącznie na później,
po usunięciu blokad i odrębnej zgodzie operatora**. Nie wykonano `--activate`.
Komendy należy wykonywać w katalogu repozytorium:

```powershell
# Kontrola i plan, bez publikacji:
.venv\Scripts\python.exe scripts/check_funnel_security.py
.venv\Scripts\python.exe deploy/start_funnel.py
tailscale serve status --json
tailscale funnel status

# Dopiero po osobnej zgodzie; teraz NIE wykonywać:
.venv\Scripts\python.exe deploy/start_funnel.py --activate

# Zatrzymanie przyszłej publikacji na 443:
tailscale funnel --https=443 off
tailscale serve status --json
tailscale funnel status
```

Nie używać ogólnego resetu do usuwania cudzych tras. Jeżeli stan tras przestanie
być pusty, zatrzymać procedurę i ustalić ich właściciela. Funnel udostępnia
usługę wszystkim w Internecie, nie tylko tailnet; HTTPS nie zastępuje kontroli
uprawnień do danych ([Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel)).

Zewnętrzny odbiór po przyszłej zgodzie:

1. Z innej sieci, np. własnego LTE, otworzyć potwierdzony hostname HTTPS.
   Sprawdzić poprawny zaufany certyfikat i nazwę, odpowiedź aplikacji bez
   logowania; nie omijać błędów TLS opcją `-k`.
2. W nowym kontekście przeglądarki sprawdzić rzeczywiste
   `wss://<potwierdzony-hostname>/_stcore/stream`: handshake 101 i wymianę ramek,
   nawigację oraz brak reconnect-loop, błędów JS/backendu i delta path.
3. Na zatwierdzonych danych sprawdzić niewielki upload IES/LDT, ML,
   lokalne porównanie i pobranie CSV/wykresu. W dwóch niezależnych kontekstach
   potwierdzić izolację stanu; linków pobrania nie traktować jako prywatnych.
4. Sprawdzić CPU/RAM, logi i RO, następnie odcięcie publikacji poleceniem
   `off` i niedostępność zewnętrzną. Awaria odbioru oznacza wyłączenie Funnel,
   nie wyłączenie CORS/XSRF ani otwieranie portów hosta.

## 7. Testy i końcowa tabela decyzji

Testy zakresu: **54 passed** (`test_demo_limits`, `test_demo_mode`,
`test_parsers`, `test_artifacts`, `test_funnel_deployment`). Pełny pytest:
**568 passed, 8 skipped w 29,76 s**. Nie wykonywano agresywnego
obciążenia ani treningu. Celowe odmowy 403 są oczekiwanym wynikiem testu,
nie awarią backendu. Końcowy sterownik: 0 błędów konsoli i 0 `pageerror`.

Końcowy odczyt wdrożenia: identyczne ID kontenera, ID obrazu, czas uruchomienia
i mounty jak na początku 5B; app healthy, restart count 0, OOM false. Checker
ponownie PASS, loopback/demo/RO/limity zachowane, Caddy nieobecny, Funnel wyłączony.
Nie pozostawiono tymczasowej usługi ani środowiska; konteksty przeglądarki
zamknięto, prywatne dowody zachowano.

| Kryterium | Rzeczywisty wynik | Status | Działanie przed publikacją |
| --- | --- | --- | --- |
| PostgreSQL tylko loopback / HBA | localhost, 127.0.0.1 i ::1, SCRAM loopback, brak pending restart | PASS | Zachować; żadnego nowego restartu PG teraz |
| Docker → DB i RO | Checker PASS, rzeczywista rola bez zapisu/CREATE/admin | PASS | Zachować demo i RO |
| Host port app / brak Caddy | Wyłącznie 127.0.0.1:8501, brak 8080 | PASS | Nie otwierać portu na interfejsy publiczne |
| Zapora, portproxy, zewnętrzna ekspozycja | Profile aktywne, brak portproxy, własne próby odmówione; WinNAT i odbiór z innego urządzenia nierozstrzygnięte | Wymaga decyzji operatora | Odbiór LAN/tailnet i routera; wyjaśnić ewentualne mapowania |
| Prawa do katalogu i zasobów | Operator potwierdza zezwalającą licencję; dokument i zakres licencji/NDA jeszcze niezweryfikowane | Wymaga decyzji operatora | Dostarczyć podstawę i zakres potwierdzenia; ograniczony profil tylko jeśli zgoda nie obejmuje całości |
| Dane eksperckie w mountach | Katalog istnieje, brak wykazanego dostępu UI/HTTP | Wymaga decyzji operatora | Zatwierdzić minimalizację mountu bez ocen indywidualnych |
| Demo, parsery, upload | Limity i odrzucenia działają; import/zapis operatorski niewidoczny | PASS | Zachować |
| CORS / XSRF / statyczne pliki | CORS/XSRF true, obcy WS i PUT bez XSRF 403, static serving off | PASS | Zachować; powtórzyć zewnętrzny HTTPS/WSS po zgodzie |
| Szczegóły błędów | showErrorDetails full; odtworzona ścieżka artefaktu w warning | FAIL | Osobno zatwierdzić ograniczenie błędów klienta i sanitację jawnego komunikatu |
| Sekrety w próbach HTTP | Nie zwrócono badanych plików/URI | PASS | Wynik ograniczony do badanych ścieżek, utrzymać prywatne logi |
| Limity kontenera | 8 CPU / 12 GiB / 256 PID, RO i ograniczone capabilities | PASS | Zachować |
| Anonimowe sesje i koszt operacji | Semafor katalogu 1/proces; brak globalnej kwoty sesji / per odbiorca | Wymaga decyzji operatora | Zaakceptować ryzyko lub zatwierdzić osobny plan ograniczeń |
| Autostart i praca bez użytkownika | PG/Tailscale Automatic; Docker AutoStart false mimo Run entry; unattended niepotwierdzone | Wymaga decyzji operatora | Potwierdzić ustawienia i wykonać uzgodniony odbiór po restarcie/wylogowaniu |
| Zasilanie, dyski, miejsce | AC bez sleep/hibernate, C/E mają miejsce, E na USB | Wymaga decyzji operatora | Potwierdzić trwałą dostępność E i mountów po restarcie |
| Hostname i możliwość Funnel | CertDomains zgodne, capability HTTPS/Funnel, port 443 | PASS | Nie jest dowodem zewnętrznego HTTPS; nie aktywować przy NO-GO |
| Brak aktywnej publikacji | Puste trasy, domyślny plan activated=false | PASS | Pozostawić wyłączony |
| Zewnętrzne HTTPS/WSS | Celowo niewykonane | Wymaga decyzji operatora | Osobna zgoda po zamknięciu blokad i ograniczony odbiór opisany wyżej |

Nie ma zgody na publiczne udostępnienie wynikającej z samego odbioru technicznego.
Kolejny krok należy do operatora: dokumenty praw do danych oraz decyzje dotyczące
opisanych minimalnych zabezpieczeń i gotowości hosta. Ten etap nie uruchamia 5C.

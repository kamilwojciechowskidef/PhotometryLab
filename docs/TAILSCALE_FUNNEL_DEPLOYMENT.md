# Bezpłatne udostępnienie: Tailscale Funnel + Caddy

## Rozwiązanie i status

Przeglądarka promotora → `https://photometrylab.<tailnet>.ts.net` → Funnel na Windows → `127.0.0.1:8080` → Caddy Basic Auth → Streamlit. Promotor potrzebuje tylko przeglądarki i swojego loginu/hasła; nie instaluje Tailscale i nie musi należeć do tailnetu. Caddy jest istniejącym serwerem/proxy z wbudowanym `basic_auth`, nie autorskim systemem logowania. Każda osoba ma osobne, losowe hasło. Podstawowe ograniczenia: brak MFA, trudne „wylogowanie” z cache Basic Auth przeglądarki i brak natychmiastowego odcięcia już otwartego WebSocket bez restartu bramy. Dla tej małej, zaufanej grupy jest to rekomendowany prosty wariant; jeśli wymagane jest uczelniane SSO/MFA, potrzebny jest osobno skonfigurowany standardowy dostawca OIDC i reverse proxy uwierzytelniające.

Tailscale jest już zainstalowany i połączony; Funnel pozostaje nieaktywny. Lokalna brama korzysta z dwóch końcowych kont, a raport bezpieczeństwa ma PASS i `test_only=false`. Hasła są w prywatnym archiwum DPAPI. **Dla tego hosta nie generuj ponownie kont według poniższej procedury nowego środowiska** — aktualne wyniki, blokery i instrukcja aktywacji są w [końcowym przygotowaniu](FUNNEL_FINAL_PREPARATION.md). Dotychczasowy profil Cloudflare `tunnel` i [instrukcja Access](CLOUDFLARE_DEPLOYMENT.md) pozostają opcjonalną alternatywą.

## Koszt i aktualne ograniczenia

Sprawdzono oficjalne informacje 19.12.2026: Funnel jest w beta i dostępny we wszystkich planach. Personal kosztuje 0 USD i obejmuje do 6 użytkowników tailnetu; odwiedzający publiczny Funnel nie staje się przez to członkiem tailnetu. Właściciel musi potwierdzić kwalifikację swojego użycia do planu Personal i nie włączać płatnego planu/trialu. Caddy nie wymaga płatnej usługi ani domeny. Komputer i łącze pozostają lokalne — brak gwarancji dostępności hosta lub SLA.

Funnel wymaga klienta co najmniej 1.38.3, MagicDNS, włączonych certyfikatów HTTPS i uprawnienia `funnel` w polityce tailnetu. Dopuszczone są porty publiczne 443, 8443, 10000, wyłącznie TLS, z nazwą w domenie tailnetu `ts.net`. Obowiązują niekonfigurowalne ograniczenia pasma; nie deklarujemy liczbowego limitu transferu, którego dokumentacja nie gwarantuje. Nie jest to usługa do dużych transferów katalogu. Zobacz [Funnel](https://tailscale.com/docs/features/tailscale-funnel) i [aktualny plan Personal](https://tailscale.com/pricing).

Stały adres wynika z nazwy DNS maszyny i tailnetu; zachowaj tę samą rejestrację węzła i nazwę. Nie jest to zarezerwowana na zawsze domena niezależna od konta. Nazwa maszyny/tailnetu trafia do publicznego rejestru Certificate Transparency — wybierz neutralną nazwę, bez danych osobowych. Certyfikat i publiczne HTTPS obsługuje Funnel; lokalne HTTP jest ograniczone do loopback/sieci Docker. [HTTPS Tailscale](https://tailscale.com/docs/how-to/set-up-https-certificates).

## Ochrona wszystkich zasobów

`deploy/Caddyfile.funnel` stosuje `basic_auth` przed jedynym `reverse_proxy`, bez wyjątków ścieżek. Chronione są HTML, pliki statyczne, health, media, upload, download i handshake WebSocket. Hasła są przechowywane jako hashe bcrypt wygenerowane poleceniem Caddy; plaintext nie trafia do konfiguracji/Git. `Authorization` jest usuwany przed Streamlit, a sfałszowane nagłówki tożsamości Tailscale nie uwierzytelniają użytkownika. Dokumentacja mechanizmów: [basic_auth](https://caddyserver.com/docs/caddyfile/directives/basic_auth), [hash-password](https://caddyserver.com/docs/command-line), [reverse proxy i WebSocket](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Funnel sam nie uwierzytelnia odwiedzających. Polityka tailnetu określa, kto może włączyć publikację, a nie kto z Internetu może otworzyć aplikację. Tę drugą kontrolę wykonuje Caddy. Nie uruchamiaj równolegle profilu Cloudflare bez jego odrębnego odbioru.

Brama działa jako UID 10001, read-only, bez capabilities i panelu admin Caddy, z rotacją logów oraz limitami 2 CPU / 256 MiB. Obraz Caddy 2.11.9 jest przypięty digestem. Healthcheck sprawdza poprawność konfiguracji, a nie dostępność Streamlit — oddzielnie sprawdzaj health aplikacji i test HTTP po zalogowaniu. Nie dodano publicznego endpointu omijającego logowanie. Limity uploadu i jednego wyszukiwania naraz z trybu demo pozostają aktywne. Haszowanie haseł też zużywa zasoby, więc limit CPU bramy ogranicza koszt; nie gwarantuje odporności na DoS.

Hasło Basic Auth jest wysyłane przy żądaniach i może pozostać w pamięci przeglądarki. Używaj wyłącznie publicznego HTTPS; test HTTP jest dopuszczony tylko lokalnie na `127.0.0.1`. Przekazuj indywidualne, długie losowe hasła bezpiecznym kanałem, nie w URL. Po usunięciu konta/rotacji hasła odtwórz bramę, aby załadować plik i zamknąć stare WebSocket. Same zmiany pliku nie wystarczą. Sesje aplikacji pozostają w pamięci osobnych połączeń; restart aplikacji je usuwa. Nie wystawiaj bezpośrednio portu 8501 przez Funnel ani alternatywną trasę Serve.

## Czynności użytkownika przed publikacją

1. Potwierdź prawo do udostępnienia promotorowi fotometrii, metadanych JSON, grafik i źródeł do pobrania. Ustal faktyczne konta operatora i promotora oraz sposób przekazania haseł. Istniejące konta testowe nie spełniają tego kroku.
2. Na hoście zainstaluj oficjalny Tailscale dla Windows, zaloguj się do swojego konta Personal. W panelu wybierz neutralną nazwę urządzenia i zachowaj wynik `tailscale status --json` → `Self.DNSName`. Włącz MagicDNS i HTTPS, zaakceptuj publikację nazwy w CT. Ogranicz uprawnienie Funnel do potrzebnego operatora/węzła; nie włączaj go zbiorczo dla niepotrzebnych urządzeń. Pilnuj ważności logowania/klucza węzła. Nie uruchamiaj jeszcze `tailscale funnel`.
3. Sprawdź `tailscale serve status --json` oraz `tailscale funnel status`: host nie może mieć innych tras na publikowanym porcie. Funnel i Serve współdzielą konfigurację; włączenie publicznego portu może ujawnić wcześniej prywatne trasy. Nie wykonuj zbiorczego resetu cudzej konfiguracji. Dedykowany węzeł/nazwa dla aplikacji upraszcza kontrolę.
4. Wygeneruj końcowe hasła, np. menedżerem haseł. Dla każdego loginu wykonaj interaktywne `docker run --rm -it --network none caddy:2-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 caddy hash-password`. Hasło wpisz do promptu; nie używaj `--plaintext` w historii poleceń. Do prywatnego `deploy/private/funnel_users` wpisz linie `login hash_bcrypt`, jedną na osobę. Ogranicz ACL prywatnych plików do właściciela i Docker Desktop; nie publikuj ani plaintext, ani hashy haseł w Git.
5. Ustaw w prywatnym `.env.docker` `FUNNEL_USERS_SECRET` na bezwzględną ścieżkę końcowego pliku. Zmienna środowiskowa PowerShell o tej samej nazwie ma pierwszeństwo — usuń testowe nadpisanie przed odbiorem. PostgreSQL, modele, indeksy i magazyn zachowują poprzednie mounty/read-only. Uruchom tylko lokalną bramę:

```powershell
$env:PATH = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:PATH"
docker compose --env-file .env.docker -f compose.yaml -f compose.funnel.yaml --profile funnel-auth config --quiet
docker compose --env-file .env.docker -f compose.yaml -f compose.funnel.yaml --profile funnel-auth up -d --force-recreate --wait auth-gateway
```

6. Wykonaj odbiór końcowych kont przez lokalny proxy. Skrypt testowy potrzebuje prywatnego JSON w formacie `[{"username":"...","password":"..."},{"username":"...","password":"..."}]`; nie przekazuj haseł w parametrach CLI. Ustaw ACL także tego pliku. `--real-accounts` jest świadomym potwierdzeniem operatora, że testuje końcowe konta. Raport z kont testowych ma `test_only=true` i jest odrzucany przez skrypt publikacji:

```powershell
.venv\Scripts\python.exe scripts/check_funnel_security.py --credentials deploy/private/funnel-real-credentials.json --users deploy/private/funnel_users --real-accounts --output deploy/private/funnel-security-report.json
```

Plik plaintext z hasłami służy wyłącznie lokalnemu testowi; po odbiorze operator powinien przenieść poświadczenia do menedżera haseł i usunąć własny plik testowy. Zachowaj plik hashy i raport. Nie używaj tych haseł w innych usługach. Test działa tylko na loopback i nie aktywuje Funnel.

7. Potwierdź ekspozycję hosta: wcześniejsza kontrola wykazała PostgreSQL na `0.0.0.0:5432` i `[::]:5432`, a odczyt reguł zapory wymagał uprawnień administratora. Administrator musi potwierdzić skuteczną blokadę 5432, 8501 i 8080 z Internetu, brak przekierowań routera/UPnP, także dla IPv6. Nie zmieniano bazy ani zapory. Tylko Funnel ma prowadzić do bramy. Brak takiej kontroli jest blokerem publikacji.
8. Po pozytywnym odbiorze utwórz prywatny `deploy/private/funnel-approval.json` z polami `hostname` (dokładne `Self.DNSName`, bez końcowej kropki), `securityAccepted`, `dataRightsConfirmed`, `databaseExposureChecked`, `publishApproved` ustawionymi świadomie na `true`. To zgoda operatora, nie kryptograficzny dowód audytu. Bez niej skrypt nie uruchomi usługi publicznej.

## Aktywacja — dopiero po osobnej zgodzie

```powershell
# W terminalu administratora Windows, dopiero po powyższym odbiorze:
.\deploy\start_funnel.ps1
```

Skrypt sprawdza zgodę, PASS raportu dla rzeczywistych kont, aktualne hashe konfiguracji i pliku użytkowników również wewnątrz działającej bramy, hostname węzła, brak innych tras Serve/Funnel i anonimową odmowę bramy. Następnie publikuje **wyłącznie** `http://127.0.0.1:8080` na HTTPS 443. Nie publikuje Streamlit, PostgreSQL ani katalogu plików. Jest to operacyjna blokada przypadkowego startu; administrator hosta nadal może ją ominąć ręcznym CLI i odpowiada za konfigurację.

`--bg` zapisuje konfigurację w Tailscale i wymaga działającej usługi Tailscale, Docker Desktop, PostgreSQL, hosta i Internetu. Zweryfikuj autostart usług i brak uśpienia hosta. Docker ma obecnie `AutoStart=false` — start po logowaniu Windows wymaga ustawienia przez operatora. Profil Compose nie blokuje restartu już utworzonej bramy. Przy zmianie nazwy węzła/tailnetu konieczny jest ponowny odbiór adresu. [Polecenie Funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel).

Wyłączenie tylko tej publikacji: `tailscale funnel --https=443 off`, następnie `tailscale funnel status`. W sytuacji pilnej zatrzymaj także `docker stop photometrylab-auth-gateway-1`; restart bramy/aplikacji zamknie istniejące WSS. Nie kasuj innych tras zbiorczym resetem. Po odebraniu dostępu do plików pobranych wcześniej nie da się ich zdalnie odzyskać.

## Testy i ograniczenia odbioru

Lokalny raport `deploy/private/funnel-security-report.json`: PASS na dwóch końcowych kontach (`test_only=false`); wcześniej sprawdzono również konta testowe. Anonimowe `/`, health, statyczne pliki, media, upload/download i ścieżka z `..` zwracają 401. Nieprawidłowe hasło, sfałszowany nagłówek tożsamości, anonimowy POST i dwa nieautoryzowane handshake WebSocket są odrzucane. Dwa autoryzowane konteksty Edge odbierają dane WebSocket, wykonują upload i eksport; realny URL wygenerowanego eksportu odmawia anonimowego pobrania. Eksporty nie zawierają plików drugiej sesji. Konfiguracja Caddy jest poprawna, brama i aplikacja mają healthcheck healthy. Nie testowano jeszcze publicznego HTTPS ani zewnętrznego WSS.

Pełna regresja repozytorium: **440 passed, 8 skipped**. Skrypt publikacji przeszedł kontrolę składni PowerShell. Kontrola bezpieczeństwa używa wyłącznie loopback i nie jest benchmarkiem. Nie zmieniano bazy, modeli, metod badawczych ani artefaktów; nie wykonywano backupów.

Po zgodzie i aktywacji wykonaj z LTE/innej sieci, na dokładnym adresie `ts.net`: anonimowe i błędne logowanie muszą dać 401 dla strony, zasobów, uploadu, downloadu oraz WSS; poprawne konto ma otworzyć aplikację z prawidłowym certyfikatem i działającym `wss://.../_stcore/stream`. Powtórz dwa konta i izolację eksportów. Zmień hasło/usuń konto, odtwórz bramę, potwierdź zerwanie istniejącego WSS i odmowę ponownego logowania. Po restarcie usług sprawdź, że adres nadal prowadzi wyłącznie do uwierzytelniającego proxy. Każde obejście auth oznacza NO-GO i wyłączenie Funnel. Caddy Basic Auth nie ma ekranu SSO/OTP — browser prompt jest oczekiwanym interfejsem logowania.

**Obecnie: końcowy lokalny odbiór bramy — PASS, publiczny start — wstrzymany.** Tailscale i konta są gotowe. Pozostają potwierdzenie praw do danych/ekspozycji bazy, zgoda publikacyjna oraz decyzje dotyczące autostartu i uśpienia. Konfiguracja Cloudflare pozostaje nieaktywna.

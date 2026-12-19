# Udostępnienie promotorowi: named Tunnel i Access

## Stan i warunki uruchomienia

Tunel pozostaje wyłączony. Brakuje docelowej domeny, jawnej listy adresów e-mail, potwierdzenia praw do udostępniania danych oraz zatwierdzonej konfiguracji Access i zgody na start. Ten dokument nie potwierdza konfiguracji konta Cloudflare. Nie ma połączenia administracyjnego z kontem użytkownika.

Model publikacji: przeglądarka → HTTPS/Access → szyfrowany Tunnel → `cloudflared` → `http://app:8501` w sieci Compose. PostgreSQL pozostaje na Windows, bez usługi/portu w Compose i bez trasy tunelu. Aplikacja publikuje port tylko na `127.0.0.1`. Modele, scoring, indeksy i magazyn są read-only; sekrety w ignorowanym `deploy/private`. Używana jest istniejąca rola `photolab_demo` tylko do odczytu. Nie konfiguruj przekierowań portów routera ani publicznego portu 5432.

**Bloker potwierdzenia ekspozycji bazy:** host nasłuchuje na `0.0.0.0:5432` i `[::]:5432`. Wszystkie profile Windows Firewall są włączone, ale odczyt filtrów portów wymagał niedostępnych uprawnień administratora. Nie potwierdzono efektywnego blokowania 5432 z Internetu; nie zmieniano PostgreSQL, zapory ani routera. Administrator musi sprawdzić reguły Allow dla portu i `postgres.exe`, profile Public/Private, zakresy adresów oraz NAT/UPnP/router i IPv6. Potrzebny jest test TCP 5432 i 8501 z zewnętrznej sieci do własnego publicznego IPv4/IPv6 originu, a nie do adresu edge Cloudflare. Oczekiwany brak połączenia. Zachowaj istniejący dostęp Docker→PostgreSQL wyłącznie w potrzebnym zakresie; nie dodawaj szerokiej reguły Any. Bez tej kontroli publikacja ma status NO-GO.

Obraz `cloudflare/cloudflared:2026.12.0` pobrano i przypięto digestem `sha256:cfe98613e211b393c5dd7dfd7adc4d302a16d87d7601b5f193edf343cc1e0254`. Wersja i polecenie readiness sprawdzone w kontenerach `--network none`; nie uruchamiały połączenia tunelu. UID obrazu: 65532. Profilem Compose jest `tunnel`; zwykły start `app` go nie aktywuje. Metryki nasłuchują tylko na loopback kontenera, bez publikowania portu. Logi obu usług mają rotację 3×10 MB.

## Czynności użytkownika w panelu Cloudflare — w tej kolejności

1. **Dane i domena.** Potwierdź prawo do przekazania promotorowi fotometrii, metadanych JSON, grafik oraz oryginalnych plików pobieranych z aplikacji, z uwzględnieniem przetwarzania ruchu przez Cloudflare. HTTPS jest terminowane przez Cloudflare; dane nie pozostają wyłącznie na lokalnym komputerze. Ustal pełny hostname, np. `photolab.example.org`, na aktywnej domenie w swoim koncie oraz dokładne adresy operatora i promotora. Nie publikuj prawdziwych adresów w repozytorium.
2. **Metoda logowania.** W Zero Trust skonfiguruj One-time PIN lub istniejący IdP. OTP potwierdza kontrolę nad skrzynką; nie jest listą uprawnionych osób.
3. **Access przed trasą.** Zero Trust → Access controls → Applications → Add application → Self-hosted. Dodaj dokładny hostname i zabezpiecz **cały host**, bez ograniczania do jednej ścieżki. Ustaw sesję np. 1 godzinę. Polityka **Allow**, reguła **Include → Emails**, wyłącznie dokładne uzgodnione adresy. Brak dopasowania oznacza odmowę. Nie dodawaj Everyone, domeny e-mail, Bypass ani Include → Login Methods → One-time PIN. Nie dodawaj zbiorczego Block Everyone przed Allow. Zapisz aplikację i zanotuj jej AUD oraz nazwę zespołu (slug, bez `.cloudflareaccess.com`).
4. **Named Tunnel bez uruchamiania konektora.** Networking → Tunnels → Create tunnel → Cloudflared, nazwa np. `photometrylab-supervisor`, tunel zarządzany zdalnie. Skopiuj sam token do prywatnego pliku; nie wykonuj proponowanego przez panel polecenia `docker run`, nie wklejaj tokenu do historii terminala, Git ani rozmowy. Preferuj pole Tunnel token na stronie tunelu; zachowaj token w menedżerze sekretów. Każdy posiadacz tokenu może uruchomić konektor tego tunelu.
5. **Trasa i walidacja Access.** Dodaj Published application route dla dokładnie tego samego hosta. Service: **HTTP**, URL `app:8501`. W Additional application settings włącz **Protect with Access**, wpisz nazwę zespołu i AUD tej aplikacji. Zapisana zdalna konfiguracja musi zawierać `originRequest.access.required=true`, właściwe `teamName` i listę `audTag`. Sprawdź również brak alternatywnej, mniej chronionej trasy do tej aplikacji. Nie dodawaj PostgreSQL, SSH, prywatnych podsieci ani trasy wildcard. Jeśli panel tworzy rekord DNS, sprawdź jego zgodność z UUID tego tunelu i brak starego publicznego A/AAAA do lokalnego hosta.
6. **HTTPS i WebSocket.** W strefie sprawdź aktywny certyfikat Universal SSL dla hosta. Wymuś HTTPS dla tego hosta przez regułę przekierowania HTTP→HTTPS (z zachowaniem ścieżki i query), bez zmiany reguł innych aplikacji. Network → WebSockets: enabled. Przeglądarka ma korzystać z `https://...` i `wss://.../_stcore/stream`. HTTP między dwoma kontenerami jest lokalnym odcinkiem; nie ustawiaj `noTLSVerify` ani nie wyłączaj CORS/XSRF w Streamlit. Ustaw Cache Rule → Bypass cache dla całego hosta; nie stosuj Cache Everything dla wyników lub źródeł.
7. **Kontrola przed startem.** Potwierdź zapis polityk, hosta, AUD, Protect with Access, certyfikatu, adresów e-mail i uprawnienia do danych. Zapisz bez sekretów lokalny protokół w `deploy/private`. Udziel osobnej zgody na uruchomienie. Do tego czasu konektor pozostaje offline, a testy zewnętrzne są oczekujące.

Powyższe ścieżki panelu mogą zależeć od wersji interfejsu. Wiążące są zapisane pola aplikacji, polityki i trasy. Dla tunelu zarządzanego zdalnie lokalny plik ingress YAML nie zastępuje konfiguracji panelu.

## Czynności lokalne użytkownika

W `.env.docker` wskaż `TUNNEL_TOKEN_SECRET` jako bezwzględną ścieżkę do prywatnego pliku z samym tokenem (jedna linia). Ogranicz ACL do właściciela i mechanizmu udostępniania Docker Desktop. Token jest montowany jako secret read-only; brak tokenu ma blokować utworzenie usługi. Jeśli token wycieknie, obróć go w panelu i wymień prywatny plik. Nie uruchamiaj `docker compose config` bez `--quiet` w publicznym logu.

PowerShell — dodaj niestandardową instalację Docker do PATH bieżącego procesu:

```powershell
$env:PATH = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:PATH"
docker compose --env-file .env.docker config --quiet
docker compose --env-file .env.docker up -d --wait app
```

**Wyłącznie po wykonaniu wszystkich warunków i zgodzie użytkownika:**

```powershell
docker compose --env-file .env.docker --profile tunnel up -d --wait --wait-timeout 120 cloudflared
docker compose --env-file .env.docker --profile tunnel ps
```

Sprawdź `healthy` obu usług i Healthy konektora w panelu. `/ready` potwierdza połączenie konektora, a nie poprawność polityki Access. Nie publikuj endpointu metryk ani tokenu w logach. Aby natychmiast wyłączyć zewnętrzny dostęp, wykonaj `docker compose --env-file .env.docker --profile tunnel stop cloudflared`; ręcznie zatrzymany kontener z `unless-stopped` pozostanie zatrzymany po restarcie silnika.

## Limity i przeciążenie

- Transport Streamlit: 5 MiB na plik; parser i tryb demo akceptują maksymalnie **5 000 000 bajtów**. Demo dopuszcza **5 plików / 25 000 000 bajtów** w analizowanym zestawie. Nadmiar jest odrzucany z komunikatem przed parsowaniem; transport może już buforować przesłane pliki. To nie jest pełna ochrona warstwy HTTP przed zalewem żądań.
- Jedno wyszukiwanie katalogowe LSH/Fourier naraz w procesie aplikacji; następne dostaje komunikat „zajęte”, bez nieograniczonej kolejki. Blokada jest zwalniana również po wyjątku. Nie jest to limit per e-mail ani ochrona dla wielu replik. Nie skaluj usługi bez osobnej oceny.
- Nadal obowiązują 8 CPU, 12 GiB RAM, 256 PID, tmpfs 512 MB i dwa wątki OMP/OPENBLAS. Kontrolki importu/zapisu są wyłączone. Brak zmian algorytmów i wyników rankingu. ML i renderowanie wykresów nie mają globalnej kolejki; uprawniony użytkownik może nadal zużyć zasoby przez wiele sesji. Z tego powodu lista e-mail musi być mała i zaufana. W razie przeciążenia operator zatrzymuje tunel, pozostawiając aplikację lokalnie.
- Rola demo ma istniejący `statement_timeout=120s` i `lock_timeout=5s`. Nie zmieniano bazy. Limit SQL nie przerywa automatycznie obliczeń NumPy ani całej sesji WebSocket. `connectTimeout` cloudflared dotyczy zestawienia połączenia z aplikacją, nie czasu rankingu. Nie zwiększaj timeoutów ani nie wyłączaj zabezpieczeń w odpowiedzi na błąd bez diagnozy.
- Dokumentacja Cloudflare podaje dla proxy HTTP Read Timeout 125 s i Write Timeout 30 s; przy tunelu obowiązuje również krótszy właściwy timeout odcinka cloudflared→origin. Po przejściu na WebSocket obowiązuje osobna semantyka połączenia/bezczynności. Aktualne ustawienia i plan strefy trzeba potwierdzić w panelu; nie oznacza to 125-sekundowego limitu całego zadania NumPy.
- Access chroni również upload, eksport, obrazy, endpoint health i handshake WebSocket. Reguła WAF/rate limit może ograniczać nowe połączenia i uploady, ale nie liczy wyszukiwań przesyłanych wewnątrz już otwartego WebSocket. Nie opisuj WAF jako zamiennika blokady wyszukiwania. Dobór reguł i ich dostępność wymagają sprawdzenia planu konta.
- WSS może zostać zerwany przez sieć, aktualizację Cloudflare lub restart originu. Użytkownik może potrzebować ponownego logowania oraz ponownego uploadu. Wygaśnięcie/revocation Access nie gwarantuje natychmiastowego zamknięcia już otwartego WSS; po odebraniu dostępu w sytuacji pilnej zatrzymaj tunel i zrestartuj aplikację, aby zamknąć sesje w pamięci. Nie obiecuj trwałości niezapisanych uploadów po restarcie.

## Wyniki kontroli lokalnych

Pełna regresja: **440 passed, 8 skipped**. Test współbieżności potwierdził odrzucenie drugiej sesji wyszukiwania i zwolnienie blokady po wyjątku. W rzeczywistej przeglądarce Edge błędny IES został odrzucony bez wyjątku aplikacji, plik 5 000 001 B otrzymał komunikat limitu, a sześć plików — odmowę przekroczenia liczby uploadów.

Zakończenie procesu aplikacji spowodowało automatyczny restart (`RestartCount=1`) i powrót healthchecku `healthy`. Następnie rzeczywiście zrestartowano Docker Desktop: aplikacja wróciła automatycznie do `healthy`. Cloudflared nie został utworzony ani połączony; jego restart i healthcheck po połączeniu pozostają do sprawdzenia po zatwierdzonym starcie. Obecne ustawienie Docker Desktop `AutoStart=false` oznacza, że sam start Windows/logowanie nie gwarantuje uruchomienia Dockera: użytkownik musi włączyć Start Docker Desktop when you sign in albo uruchamiać go ręcznie. Testowano restart Desktop, nie restart Windows. Komputer musi pozostać włączony, bez uśpienia, z działającym PostgreSQL i Internetem.

Wyniki są lokalnie w ignorowanym `deploy/private/cloudflare-local-checks.json`. Nie zmieniano bazy, modeli, indeksów ani metod badawczych. Nie wykonywano benchmarków.

## Testy z zewnętrznej sieci — oczekujące

Testuj przez LTE/hotspot lub inną sieć, z oddzielnymi profilami przeglądarki. Lokalny test `localhost` nie zastępuje kontroli Access. Nie zapisuj cookies, OTP, JWT ani tokenów w Git i screenshotach.

| Przypadek | Oczekiwany wynik i dowód |
|---|---|
| Anonimowy/incognito | Ekran Access lub odmowa przed UI. Bez odpowiedzi aplikacji na `/`, `/_stcore/health`, upload i eksport. Handshake WSS nie może otworzyć sesji. Zapisz kody odpowiedzi i hostname. |
| Nieautoryzowany e-mail | Poprawne logowanie/OTP nadal nie daje aplikacji. Brak prywatnych treści i pobrań; decyzja deny w Access logs. |
| Autoryzowany e-mail | HTTPS z poprawnym certyfikatem, wynik Allow w Access logs, działający WSS (101), upload prawidłowych IES/LDT, wykresy, katalog, ML i eksport. Sprawdź błędny plik i limit 5 000 000 B. |
| Dwie osoby/sesje | Różne uploady i wybory nie pojawiają się w drugiej sesji; eksport zawiera tylko własny zestaw. Wspólne modele nie przechowują uploadów. |
| Odebranie uprawnienia | Usuń adres, unieważnij sesję Access; nowa sesja ma odmowę. Osobno sprawdź istniejący WSS i zastosuj powyższą procedurę pilnego odcięcia. |
| Restart | Przy zatwierdzonym tunelu przerwij proces cloudflared, sprawdź auto-restart i `/ready`, następnie restart Docker Desktop. Obie wcześniej uruchomione usługi wracają, ochrona Access pozostaje aktywna. Profile Compose nie zapobiegają restartowi już utworzonego kontenera. |

Każdy dostęp bez prawidłowej autoryzacji lub brak izolacji oznacza **NO-GO**: zatrzymaj cloudflared, popraw politykę i powtórz testy. Do odbioru zapisz: datę, host, kategorie użytkowników (bez sekretów), Allow/Deny, status WSS, wyniki uploadów/eksportów i restartów. Te testy nie były wykonane podczas przygotowania, bo tunel nie jest zatwierdzony ani uruchomiony.

## Źródła konfiguracji

[Self-hosted Access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/), [polityki i typowe błędy](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/), [walidacja Access na originie](https://developers.cloudflare.com/tunnel/reference/origin-parameters/), [token-file i parametry](https://developers.cloudflare.com/tunnel/reference/run-parameters/), [WebSocket](https://developers.cloudflare.com/network/websockets/), [limity połączeń](https://developers.cloudflare.com/fundamentals/reference/connection-limits/).

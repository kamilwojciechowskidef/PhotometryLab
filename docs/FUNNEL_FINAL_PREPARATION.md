# Końcowe przygotowanie Funnel — bez publikacji

## Wyniki kontroli

- Tailscale 1.106.6: połączony; hostname i adresy zgodne z przekazanymi danymi. MagicDNS, domena certyfikatu HTTPS, capabilities `https` i `funnel` potwierdzone. Dopuszczone porty Funnel: 443/8443/10000. `serve status --json` zwraca `{}`, `funnel status` — `No serve config`. Publicznego HTTPS nie testowano, ponieważ publikacja pozostaje wyłączona.
- Przygotowano dwa końcowe konta Caddy z odrębnymi losowymi hasłami. Plik bcrypt: `deploy/private/funnel-final/users.bcrypt`. Archiwum poświadczeń: `deploy/private/funnel-final/accounts.clixml`, zaszyfrowane Windows DPAPI dla bieżącego użytkownika/komputera. Katalog ma ACL właściciela. Potwierdzono poprawne odszyfrowanie; własny tymczasowy JSON z jawnymi hasłami usunięto. Nie podawano haseł w argumentach procesu, logach ani repozytorium.
- `.env.docker` wskazuje końcowy plik bcrypt. Brama została odtworzona z tym plikiem; Caddy i aplikacja mają `healthy`. Zasoby, baza i artefakty pozostają bez zmian.
- Oba loginy otwierają to samo demo tylko do odczytu. Nazwa konta operatora nie nadaje dodatkowych uprawnień PostgreSQL ani możliwości importu/administracji w aplikacji.
- Istniejący `check_funnel_security.py --real-accounts`: **PASS**, `test_only=false`. Osiem anonimowych ścieżek, błędne hasło, sfałszowana tożsamość, anonimowy POST i nieautoryzowany handshake WebSocket są odrzucane. Poprawne konta odbierają dane WebSocket, wykonują upload i eksport; anonimowy dostęp do rzeczywistego URL eksportu jest odrzucany. Dwa konta mają odseparowane dane sesji.
- Raport odbioru: `deploy/private/funnel-security-report.json`; szczegóły hosta/zapory: `deploy/private/funnel-final/host-readiness.json` i `firewall-review.json`. Są ignorowane przez Git. Hasła i hashe bcrypt nie znajdują się w niniejszym raporcie.
- Nie utworzono rzeczywistego `funnel-approval.json`. Przygotowany prywatny `funnel-approval.template.json` zawiera właściwy hostname i **wszystkie cztery potwierdzenia `false`**. Nie przyjęto praw do danych ani zgody publikacyjnej za użytkownika.

## Zapora i ekspozycja

| Port | Nasłuch Windows | Co potwierdzono |
|---|---|---|
| 5432 | wyłącznie `127.0.0.1` i `::1` | Po zatwierdzonej zmianie 20.12.2026 PostgreSQL nasłuchuje tylko na loopback; Docker zachowuje dostęp. |
| 8501 | wyłącznie `127.0.0.1` | Surowa aplikacja nie jest publikowana na LAN/tailnet przez ten listener. |
| 8080 | wyłącznie `127.0.0.1` | Lokalny proxy wymaga logowania; tylko ten adres może być celem Funnel. |

Administracyjny raport z 20.12.2026 obejmuje 180 włączonych reguł przychodzących i 66 potencjalnie pasujących reguł TCP/Any: 65 Allow i jeden Block. Wszystkie 66 ma `Inactive/CategoryDisabled`; nie potwierdza to egzekwowania ich akcji. Profile są włączone z domyślnym BlockInbound. Dwa wyjątki Tailscale-In obejmują dowolny port na adresach tailnetu; zakres 8080–8082 należy do Spotify. Reguła Block dotyczy konta sandbox, nie całej usługi PostgreSQL. Reguły programu/usługi i niepełne dane filtrów pakietów nie dowodzą globalnego dopuszczenia PostgreSQL. Zapory nie zmieniano.

Portproxy w raporcie nie ma wpisów. Odczyt WinNAT zakończony `Invalid class` nie pozwala potwierdzić braku mapowań. Użytkownik potwierdził CGNAT, wyłączone DMZ/przekierowania routera ARRIS TG6441B i brak globalnego IPv6. UPnP i poziomy zapory routera pozostają niezweryfikowane. CGNAT nie zastępuje ochrony LAN/tailnetu. Zamknięto również niezależną deweloperską instancję Python użytkownika.

### Zatwierdzona zmiana PostgreSQL — 20.12.2026

- Przed: `listen_addresses='*'`, nasłuch `0.0.0.0:5432` i `[::]:5432`. Brak innych klientów, przygotowanych transakcji i wykrytych importerów; oba kontenery healthy.
- Zachowano oryginał `C:\Program Files\PostgreSQL\19\data\postgresql.conf.before-localhost-20261220-111629878`. SHA-256: `2d9d77edee5e1225c948f911c717095a484df4a9cae5dedf03262d49e59f7049`. Kopia ma ograniczone ACL katalogu danych; nie wykonano kopii danych bazy.
- Zmieniono wyłącznie wartość `listen_addresses` na `localhost`, co potwierdzono porównaniem wszystkich bajtów. Nowy SHA-256 konfiguracji: `17456ea5ef92f90a9a846de7eb7b2ff994d0021d88eb33338c2a0c4aea387135`. Zachowano ACL oryginalnego pliku; HBA, role, schemat i dane pozostają bez zmian.
- Zatrzymano i uruchomiono ponownie tylko wcześniej działające app/auth-gateway. PostgreSQL zrestartowany 20.12.2026 o 11:16:31 CET; nasłuch dokładnie `127.0.0.1` i `::1`, `pending_restart=false`, brak błędów w `pg_file_settings`.
- Pierwsza próba została zatrzymana przez zbyt restrykcyjny warunek `pg_file_settings.applied=true` przed restartem. Wykonano automatyczne przywrócenie oryginalnych bajtów i działania usługi/kontenerów. Dla zmiany parametru startowego `applied=false` z `setting could not be applied` przed restartem jest oczekiwane; po korekcie kontroli druga próba przeszła. Zachowano oba raporty i obie kopie konfiguracji.
- Docker → `host.docker.internal:5432` → PostgreSQL nadal używa loopback po obu stronach, baza `photolab_sql_restore`, rola `photolab_demo`. `default_transaction_read_only` i `transaction_read_only` są `on`; brak uprawnień DML/TRUNCATE/TRIGGER oraz kolumnowych INSERT/UPDATE do relacji `photolab`, brak CREATE schematu/bazy i flag administracyjnych. Istniejące uprawnienie TEMP pozostaje dostępne; nie oznacza ono prawa zapisu do trwałych tabel. Nie zmieniano grantów.
- Próby TCP do adresów LAN/Tailscale IPv4/IPv6 z hosta oraz IPv4/IPv6 z kontenera nie zestawiły połączenia. Na hoście sprawdzono również adresy link-local. Nie jest to test z niezależnego urządzenia LAN/tailnetu.
- Odbiór lokalny: oba kontenery healthy, HTTP/WebSocket dla końcowych kont PASS, anonimowe ścieżki i błędne logowanie odrzucone, dwie sesje odizolowane. W rzeczywistej przeglądarce potwierdzono upload IES/LDT, ranking/eksport, 16 wykresów, predykcje zapisanych modeli, LSH, Fourier, katalog oraz podgląd JSON i grafiki. Pierwszy zbiorczy smoke test przekroczył 180 s oczekiwania na Fourier; przyczyny timeoutu nie ustalano eksperymentami wydajnościowymi. Końcowa osobna kontrola Fourier/katalogu przeszła. Nie stwierdzono regresji wymagającej ponownego rollbacku. Testy trybu demo i jego limitów: 6 passed. Nie wykonywano pełnej regresji ani benchmarków w ramach tej zmiany konfiguracji.
- Raporty odbioru: `deploy/private/funnel-security-after-localhost-20261220.json` (PASS), `docker-smoke-after-localhost-20261220.json` (częściowy zapis pierwszej próby) i `localhost-followup-smoke-20261220.json` (PASS). Odbiór sieciowy z innych urządzeń pozostaje PENDING; nie deklaruje się pełnego PASS ekspozycji.
- Raporty lokalne, ignorowane przez Git: `deploy/private/postgresql-localhost-change-20261220.json`, wariant `-attempt1.json`, `postgresql-localhost-connectivity-20261220.json` oraz uzupełniony `postgresql-localhost-plan-20261220.md`.

Rollback przy regresji: zatrzymać app/auth-gateway, przywrócić wskazaną kopię konfiguracji do `postgresql.conf`, zrestartować usługę `postgresql-x64-19`, uruchomić wcześniej działające kontenery i powtórzyć testy połączenia, healthcheck oraz uwierzytelniania. Wymaga administratora Windows. Przywraca to również szeroki nasłuch `*`; Funnel pozostawić wyłączony. Nie przywracać całego katalogu danych ani nie dodawać wyjątków zapory.

### Czynności administratora i operatora sieci — przed zaznaczeniem `databaseExposureChecked`

1. Analizę istniejącego administracyjnego raportu wykonano powyżej; nie trzeba powtarzać pełnego audytu. Odbiór z niezależnych urządzeń pozostaje do wykonania: z LAN użyj adresu Wi-Fi hosta, a z uprawnionego urządzenia tailnetu — adresów Tailscale hosta. Dla każdego z portów 5432, 8501 i 8080 wynik ma być False:

```powershell
# Uruchomić na INNYM urządzeniu LAN; podać aktualny adres hosta:
5432,8501,8080 | ForEach-Object {
    Test-NetConnection -ComputerName '<adres-LAN-hosta>' -Port $_ -InformationLevel Quiet
}
# Powtórzyć z urządzenia tailnetu dla adresów IPv4 i IPv6 hosta.
```

2. W panelu routera sprawdź pozostałe niewiadome: UPnP wraz z listą mapowań, NAT-PMP/PCP, jeśli obsługiwane, poziom zapory i administrację od WAN. Potrzebne są uprawnienia operatora routera. Nie otwieraj portów dla Funnel.
3. Przy CGNAT współdzielony publiczny IPv4 operatora nie identyfikuje tego hosta: negatywny test LTE nie potwierdza jego zapory. Bez własnego przypisanego publicznego IPv4 test originu WAN jest niemiarodajny; przy braku globalnego IPv6 test IPv6 nie dotyczy. Nie skanuj cudzych adresów. Ponów kontrolę po zmianie adresacji. Po zatwierdzonym starcie Funnel wykonaj z LTE testy HTTPS/WSS domeny ts.net, które oceniają bramę, nie ekspozycję portów originu.
4. Jeśli audyt wykaże nadmierne wyjątki, zaproponuj konkretne zawężenie, uzyskaj zgodę i dopiero wtedy edytuj reguły. Zachowaj niezbędny dostęp Docker→PostgreSQL. Nie dodawaj szerokiego Allow Any i nie wyłączaj zapory. Zmiany zapory/portproxy wymagają administratora; zmiany routera — jego operatora. Nie są autoryzowane przez samą tę instrukcję.

## Autostart i uśpienie — wymagane decyzje użytkownika

- Tailscale i `postgresql-x64-19`: Running, start Auto. Tailscale zgłasza `WantRunning=true`, `LoggedOut=false`. Trwałości po wylogowaniu Windows nie przetestowano; sprawdź w aplikacji Tailscale opcję Run unattended, jeżeli host ma działać bez sesji operatora. Nie zmieniano jej.
- Docker Desktop: `AutoStart=false`, ale istnieje wpis Run w Windows. Rzeczywisty autostart po logowaniu pozostaje niepotwierdzony. Włącz świadomie opcję Start Docker Desktop when you sign in, zweryfikuj stan wpisu w Autostarcie Windows i sprawdź po następnym logowaniu. Start Desktop po zalogowaniu nie oznacza dostępności kontenerów przed zalogowaniem użytkownika.
- Plan zasilania: Zrównoważony. Uśpienie po **900 s** na zasilaniu sieciowym i baterii; hibernacja AC wyłączona, DC po **2700 s**. Przed demonstracją ustaw odpowiednią politykę pracy bez uśpienia, co najmniej dla zasilania sieciowego. To decyzja użytkownika; ustawień nie zmieniano.
- Rzeczywiste restarty Docker Desktop i procesu aplikacji sprawdzono w poprzednim etapie. Nie przeprowadzano teraz restartu Windows/wylogowania, bo przerwałby bieżącą pracę.

## Dostęp do haseł lokalnie

Archiwum DPAPI można odszyfrować tylko w odpowiednim profilu Windows na tym komputerze. Poświadczenia należy przekazać promotorowi bezpiecznym kanałem, najlepiej przez menedżer haseł, osobno od linku. Nie kopiuj archiwum jako rzekomo przenośnego pliku z hasłami.

Jeżeli właściciel potrzebuje jednorazowego odczytu, poniższy kod pokazuje dane tylko w lokalnych oknach Windows, nie wypisuje ich do terminala. Uruchamiaj go wyłącznie na prywatnym pulpicie bez nagrywania/udostępniania ekranu. Nie uruchamiano go podczas przygotowania:

```powershell
Add-Type -AssemblyName System.Windows.Forms
$credentials = Import-Clixml -LiteralPath 'deploy/private/funnel-final/accounts.clixml'
foreach ($credential in $credentials) {
    [System.Windows.Forms.MessageBox]::Show(
        $credential.GetNetworkCredential().Password, $credential.UserName
    ) | Out-Null
}
Remove-Variable credentials,credential
```

Do ponownego odbioru można odtworzyć krótkotrwały JSON dla checkera w katalogu z ACL właściciela, odszyfrowując archiwum w pamięci, i usunąć własny plik po teście. Stały plaintext nie jest potrzebny bramie ani skryptowi aktywacji.

## Końcowa aktywacja — wyłącznie przez użytkownika po odbiorze

1. Potwierdź powyższą ekspozycję sieciową, prawa do udostępnienia danych i gotowość kont; przekaż hasło bezpiecznym kanałem. Uwzględnij blokery dostępności hosta opisane wyżej.
2. Dopiero po tych decyzjach skopiuj prywatny `funnel-approval.template.json` do `funnel-approval.json` i samodzielnie zaznacz właściwe potwierdzenia. `publishApproved=true` wymaga osobnej świadomej zgody. Nie kopiuj flag mechanicznie; obecny szablon niczego nie zatwierdza.
3. W PowerShell administratora, z katalogu repozytorium, użyj istniejącego skryptu:

```powershell
.\deploy\start_funnel.ps1
```

Skrypt sprawdzi raport końcowych kont, hashe konfiguracji i sekretu również w działającej bramie, właściwy hostname oraz brak tras Serve/Funnel. Publikuje wyłącznie lokalny proxy 8080 na HTTPS 443. Nie uruchamiaj osobnego `tailscale funnel 8501` ani `5432` i nie uruchamiaj równolegle Cloudflare. Jeśli wcześniej dodano inną trasę Serve, skrypt powinien odmówić; nie resetuj cudzych tras automatycznie.

Po zatwierdzonym starcie wykonaj opisane w [instrukcji Funnel](TAILSCALE_FUNNEL_DEPLOYMENT.md) testy HTTPS/WSS z zewnętrznej sieci dla braku hasła, błędnego i poprawnego konta oraz odcięcia dostępu po rotacji. Przed uruchomieniem nie można potwierdzić publicznego certyfikatu ani rzeczywistej osiągalności serwisu przez Internet. Oczekiwany adres wynika z `Self.DNSName` w prywatnym szablonie; nie wymaga zakupu domeny.

**Wynik: końcowe konta i lokalny odbiór bramy — PASS. Publiczny start — wstrzymany.** Pozostają potwierdzenie ekspozycji bazy/routera, prawa do danych, zgoda publikacyjna oraz decyzje dotyczące autostartu i uśpienia.

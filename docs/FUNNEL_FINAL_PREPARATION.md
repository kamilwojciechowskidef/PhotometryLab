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
| 5432 | `0.0.0.0` i `::` | PostgreSQL przyjmuje nasłuch na wszystkich interfejsach; nie dowodzi to osiągalności z Internetu. |
| 8501 | wyłącznie `127.0.0.1` | Surowa aplikacja nie jest publikowana na LAN/tailnet przez ten listener. |
| 8080 | wyłącznie `127.0.0.1` | Lokalny proxy wymaga logowania; tylko ten adres może być celem Funnel. |

Wszystkie profile Windows Firewall są włączone. Alternatywny odczyt `netsh advfirewall show allprofiles` potwierdził domyślne `BlockInbound,AllowOutbound`. `Get-NetFirewallPortFilter` nadal zwraca brak uprawnień. `netsh` pozwolił częściowo przejrzeć istniejące reguły: `Tailscale-In` dopuszcza ruch do lokalnych adresów tailnetu na profilach Domain/Private, a znaleziony zakres 8080–8082 jest przypisany innemu programowi, nie Caddy. Reguły aplikacji/pakietów i szerokie wyjątki Any wymagają pełnej oceny — filtrowane dopasowanie nie jest dowodem otwartego portu PostgreSQL.

Nie znaleziono preferowanych globalnych adresów IPv4/IPv6 na interfejsach hosta. To nie jest kontrola publicznego adresu routera, NAT, UPnP ani test z zewnętrznej sieci. Żadnej reguły zapory, routera ani konfiguracji bazy nie zmieniono.

### Czynności administratora i operatora sieci — przed zaznaczeniem `databaseExposureChecked`

1. Uruchom PowerShell jako administrator. Sprawdź efektywne reguły ActiveStore dla 5432, 8501 i 8080, zakresów portów oraz Any; uwzględnij filtry programu (`postgres.exe`, backend Docker), pakietu, usługi, profilu i zdalnych adresów. Włączona zapora i domyślne BlockInbound nie znoszą wyjątków Allow.

```powershell
Get-NetFirewallProfile -PolicyStore ActiveStore
$rules = Get-NetFirewallRule -PolicyStore ActiveStore -Enabled True -Direction Inbound
$rules | Get-NetFirewallPortFilter
$rules | Get-NetFirewallApplicationFilter
$rules | Get-NetFirewallAddressFilter
```

2. Sprawdź także ewentualne przekierowania Windows: `netsh interface portproxy show all`. W panelu routera potwierdź brak WAN→host dla tych portów, DMZ/exposed host oraz mapowań UPnP/NAT-PMP; sprawdź reguły przychodzące IPv6. Potrzebne są uprawnienia do routera; agent nie ma dostępu do jego konfiguracji.
3. Z LTE/innej sieci sprawdź TCP 5432, 8501 i 8080 do **własnego publicznego IPv4 routera** oraz ewentualnego globalnego IPv6 hosta. Nie używaj adresu `100.x` ani domeny Funnel jako zamiennika adresu originu. Oczekiwany brak połączenia. Jeśli host nie ma globalnego IPv6, odnotuj to i ponów kontrolę po zmianie adresacji. Nie wykonano takiego testu z tego hosta.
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

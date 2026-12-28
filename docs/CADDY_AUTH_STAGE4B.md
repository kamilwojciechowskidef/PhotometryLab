# Etap 4B — diagnostyka logowania Caddy

28 grudnia 2026. Baseline **1fdd793**, gałąź `perf/final-optimization`.
**Odbiór automatyczny PASS. Ręczne logowanie operatora oczekuje na potwierdzenie;
4B pozostaje otwarty do czasu tego potwierdzenia.**

Testowano wyłącznie istniejącą bramę `http://127.0.0.1:8080` i działającą
aplikację. Nie wdrażano aktualnego obrazu na 8501. Nie zmieniano kont, haseł,
zabezpieczeń, UI, bazy, modeli, indeksów ani konfiguracji usług.

## Stan i zgodność konfiguracji

- App i Caddy **healthy** przed i po odbiorze. Te same identyfikatory kontenerów
  i czasy uruchomienia: bez restartów i przeładowania konfiguracji.
- Caddy słucha wyłącznie na hostowym `127.0.0.1:8080`. Jego root filesystem
  oraz montowania konfiguracji i sekretu są RO; interfejs admin jest wyłączony.
- Efektywny plik Caddy zgodny ze śledzonym `deploy/Caddyfile.funnel`.
  Kolejność handlerów: nagłówki → `authentication` → `reverse_proxy`.
  Basic Auth obejmuje całą trasę, bez wyjątków dla health, statycznych zasobów,
  uploadu, downloadu i WebSocket. Nagłówki autoryzacji/tożsamości są usuwane
  przed przekazaniem żądania aplikacji.
- Zamontowany `/run/secrets/funnel_users` jest zgodny z istniejącym plikiem
  `deploy/private/funnel-final/users.bcrypt`. Dwa poprawne rekordy bcrypt,
  dwa różne konta; zgodność porównywano w pamięci, bez wyświetlania hashy.
- Istniejące `accounts.clixml` odczytano przez DPAPI w sesji właściciela.
  Konta z archiwum odpowiadają kontom zamontowanego pliku. Oba zestawy
  poświadczeń uzyskały dostęp przez aktywną bramę, co potwierdza zgodność
  z rzeczywiście używanymi danymi uwierzytelniającymi.

## Sposób bezpiecznego odbioru

Wykorzystano istniejący `scripts/check_funnel_security.py`, bez zmiany jego
kodu, oraz prywatny sterownik uzupełniający Playwright / Edge 159.0.4402.78.
Poświadczenia DPAPI przekazano wyłącznie przez anonimowy stdin pipe do procesu
testowego. Nie tworzono plaintext JSON, nie podawano sekretów w argumentach
procesów, nie zapisywano nagłówków Authorization ani pełnych trace/HAR.
Nowe raporty zawierają tylko wyniki logiczne i liczniki; bez loginów, haseł
i hashy kont. Dotychczasowy raport dopuszczenia Funnel pozostawiono bez zmian.

Polityka PowerShell zablokowała pomocniczy plik `.ps1`. Odbiór wykonano
interaktywnymi poleceniami PowerShell; nie zmieniano ExecutionPolicy,
uprawnień systemowych ani mechanizmu DPAPI. W razie braku dostępu do DPAPI
polecenia trzeba uruchomić na tym komputerze w natywnej sesji właściciela;
nie przenosić archiwum i nie resetować kont w celu obejścia tej sytuacji.

## Wyniki automatyczne

| Kontrola istniejącej bramy | Wynik |
|---|---|
| Administrator i promotor, osobne świeże konteksty | oba działają |
| HTTP do aplikacji i autoryzowany health | 200 dla obu kont |
| Autoryzowany WebSocket | ramki aplikacji w obu sesjach |
| Upload IES / LDT | odpowiedzi 2xx, pliki widoczne w swoich sesjach |
| ML | predykcje, tabela, wykresy i reprezentanci dostępni |
| Eksport jakości i ML | pobieranie przez bramę działa dla obu kont |
| Dwie równocześnie aktywne sesje | ponownie sprawdzone, brak przenikania plików i wyników |
| Rzeczywisty URL eksportu bez uwierzytelnienia | 401 |
| Anonimowe HTML, health, static, media, upload i download | 401 |
| Anonimowy upload POST | 401 |
| Błędne hasło każdego z kont | 401 |
| Anonimowy i błędnie uwierzytelniony handshake WebSocket | 401 |
| Sfałszowane nagłówki Tailscale, X-Forwarded-User, X-Remote-User | 401 |
| Malformed Basic / Proxy-Authorization, warianty ścieżek i query | 401 |
| Logi app/Caddy w oknie testów | 0 tracebacków i wpisów poziomu ERROR |

Testy dotyczyły uwierzytelniania i działania funkcji istniejącego obrazu.
Jego `app.py` różni się od baseline 1fdd793. **Nie jest to końcowy odbiór
aktualnego kodu aplikacji ani potwierdzenie wdrożenia zmian 3A–4A na 8501.**
Lokalny port aplikacji 8501 pozostaje dotychczasowym portem operatorskim,
poza trasą bramy 8080; oba porty są przypięte do loopback. Nie oceniano
publicznego dostępu — Funnel pozostaje wyłączony.

## Zapamiętane dane Basic Auth i przyczyna historycznego problemu

W tym samym kontekście nowa karta nadal uzyskiwała dostęp do bramy.
Nowy kontekst bez poświadczeń otrzymywał wyzwanie Basic Auth i 401.
Nowy kontekst z błędnymi poświadczeniami otrzymywał 401; nowy kontekst
z poprawnymi poświadczeniami ponownie uzyskiwał dostęp.

To potwierdza konieczność rozdzielenia kontekstów przy testowaniu obu kont.
Nie odtworzono jednak historycznej awarii operatora przy poprawnych danych
w świeżych kontekstach. **Nie ustalono jej rzeczywistej przyczyny.**
Nie przypisujemy jej cache, literówce ani plikowi bcrypt bez dowodu z ręcznego
testu. Nie było podstaw do resetowania haseł lub zmiany konfiguracji bramy.

## Krótka instrukcja dla operatora

1. Zamknij wszystkie okna InPrivate. Otwórz nowe i wpisz dokładnie
   **http://127.0.0.1:8080** — nie port 8501 i nie adres Funnel.
2. W oknie Basic Auth podaj dokładny login i hasło istniejącego konta
   administratora. To okno przeglądarki, nie formularz w aplikacji.
3. Potwierdź wyświetlenie aplikacji; wgraj mały IES/LDT, sprawdź wynik
   i pobierz eksport. Po skończeniu zamknij wszystkie okna InPrivate.
4. Powtórz w nowym oknie dla promotora. Nowa karta w tym samym oknie
   nie wystarcza do niezależnego testu drugiego konta.
5. Zgłoś tylko wynik obu prób i ewentualny kod/objaw. Nie przesyłaj haseł,
   loginów, okna uwierzytelniania ani prywatnych konfiguracji.

Jeżeli potrzebujesz odczytać istniejące poświadczenia DPAPI, w natywnym
PowerShell właściciela na prywatnym pulpicie, z katalogu repozytorium,
wykonaj poniższy blok.
Pokazuje dane wyłącznie w lokalnych oknach Windows, nie wypisuje ich do
terminala. Nie uruchamiaj podczas nagrywania/udostępniania ekranu.
Nie kopiuj całej treści okna dialogowego jako hasła.

```powershell
Add-Type -AssemblyName System.Windows.Forms
$accounts = @(Import-Clixml -LiteralPath 'deploy/private/funnel-final/accounts.clixml')
foreach ($account in $accounts) {
    [void][System.Windows.Forms.MessageBox]::Show(
        $account.GetNetworkCredential().Password, $account.UserName)
}
Remove-Variable accounts,account
```

Ten blok nie zmienia polityki PowerShell, kont ani haseł. Nie wymaga
uruchomienia pliku `.ps1` ani zapisu odszyfrowanych danych do pliku.

## Ręczny odbiór i status końcowy

**Oczekuje na operatora.** Wysłano prośbę o potwierdzenie ręcznego logowania
obu kont w świeżych oknach InPrivate. Wynik automatyczny nie zastępuje tego
kryterium. Do uzyskania odpowiedzi nie deklarujemy pełnego PASS ani zamknięcia 4B.

Dowody prywatne w ignorowanym `deploy/private`: `stage4b-inspect.json`,
`stage4b-security.json`, `stage4b-extended.json`, `stage4b-final.json`, dwa
screenshoty aplikacji po uwierzytelnieniu. Raporty nie zawierają sekretów kont.
Wszystkie konteksty testowe zamknięto. Nie tworzono nowych usług, nie było
restartów i zmian pliku bcrypt. App/Caddy healthy, Funnel wyłączony
(`No serve config`). Bez merge do `main`; etapu 5 nie rozpoczęto.

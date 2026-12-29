# Etap 4B — wdrożenie bez uwierzytelniania użytkowników

29 grudnia 2026. Baseline **95a3d79**, gałąź `perf/final-optimization`.
**PASS lokalny dla nowej decyzji projektowej. Funnel wyłączony.**
Diagnostykę Basic Auth zakończono bez naprawiania logowania. Nowa decyzja
anuluje poprzedni wymóg ręcznego odbioru kont; nie deklarujemy jego wykonania.

## Wykonane zmiany

1. Zatrzymano i usunięto wyłącznie `photometrylab-auth-gateway-1`.
   Port 8080 jest wolny. Usunięto aktywne `compose.funnel.yaml` i
   `deploy/Caddyfile.funnel`, aby przyszły start nie odtwarzał bramy.
2. Przed usunięciem utworzono prywatną, zweryfikowaną bajtowo kopię poprzednich
   plików w `deploy/private/funnel-final/no-auth-archive-20261229`:
   Compose, Caddyfile, skrypt startu, stary checker, `.env.docker`, ustawienia
   zgody/odbioru oraz istniejący bcrypt i zaszyfrowane DPAPI. ACL archiwum
   nie ma szerokich wpisów Allow. Nie odszyfrowywano i nie resetowano kont.
3. Z prywatnego `.env.docker` usunięto tylko nieużywaną zmienną
   `FUNNEL_USERS_SECRET`. Wszystkie pozostałe bajty konfiguracji zachowano.
   Historyczne pliki kont pozostały prywatne i nie są montowane do aplikacji.
4. `deploy/start_funnel.py` przygotowuje plan bezpośrednio do
   **http://127.0.0.1:8501**. Domyślne wykonanie tylko waliduje i wyświetla
   plan; wymaga jawnego `--activate`, aby w przyszłości opublikować usługę.
   Istniejących tras Serve/Funnel nie nadpisuje i nie wykonuje resetu.
   `deploy/start_funnel.ps1` jest cienkim wrapperem tej samej logiki.
5. `scripts/check_funnel_security.py` sprawdza teraz wdrożenie bez kont:
   binding, demo, limity, RO i dostęp anonimowy. Opcjonalny smoke sprawdza
   funkcje w dwóch niezależnych kontekstach. Usunięto wymaganie poświadczeń,
   bcrypt, DPAPI, raportu logowania i starej zgody powiązanej z kontami.
6. Zaktualizowano README, roadmapę i bieżące instrukcje wdrożenia. Raporty
   historyczne, w tym `CADDY_AUTH_STAGE4B.md` i `FUNNEL_FINAL_PREPARATION.md`,
   pozostają niezmienione; ich procedury Basic Auth nie są już obowiązujące.

Docelowa architektura:

```text
Internet → HTTPS Tailscale Funnel → 127.0.0.1:8501 → istniejąca aplikacja demo
```

Nie ma Caddy ani uwierzytelniania odwiedzających. Konto Tailscale operatora
hosta nadal służy zarządzaniu węzłem, nie logowaniu do PhotometryLab.
[Funnel udostępnia lokalną usługę w Internecie](https://tailscale.com/docs/features/tailscale-funnel).

## Co zachowano

**Nie wdrożono nowego obrazu i nie restartowano aplikacji.** Potwierdzono ten
sam identyfikator kontenera, identyfikator obrazu i czas uruchomienia aplikacji
przed i po zmianie. Stan końcowy: **healthy**.

- Binding hosta dokładnie `127.0.0.1:8501`, bez `0.0.0.0`, IPv6 wildcard
  i portu LAN; brak dodatkowych publikowanych portów aplikacji.
- `PHOTOLAB_DEMO_MODE=1`, rola PostgreSQL bez uprawnień zapisu, CREATE,
  superuser i nieaudytowanych SECURITY DEFINER; transakcja kontrolna RO.
- Te same montowania RO i rootfs RO; ten sam sekret bazy. Nie zmieniano
  PostgreSQL, zapory ani uprawnień systemowych.
- Identyczne limity **8 CPU / 12 GiB / 256 PID**, `cap_drop: ALL`,
  `no-new-privileges` i istniejące ograniczenia demo.
- Bez zmian `app.py`, UI, modeli, metod, indeksów i artefaktów. Bazowy
  `compose.yaml`, Dockerfile i entrypoint aplikacji pozostają bez zmian.
- Izolacja sesji działa również przy braku kont. To odrębna właściwość
  Streamlit, nie zastępcze uwierzytelnianie użytkowników.

Nieaktywny, historyczny profil Cloudflare w bazowym Compose nie został
uruchomiony ani przebudowany. Nie jest częścią nowego planu Funnel.

## Lokalny odbiór bez logowania

Uruchomiono istniejącą aplikację przez port 8501 bez `http_credentials`,
Authorization, cookies logowania i DPAPI. Playwright / Edge, dwa niezależne
konteksty: 2 pliki IES/LDT w pierwszym i 1 IES w drugim.

| Kontrola | Wynik |
|---|---|
| Strona i `/_stcore/health` bez logowania | HTTP 200, bez wyzwania Basic Auth |
| WebSocket | 857 / 431 odebranych ramek aplikacji |
| Upload IES i LDT | analiza i raport jakości dostępne |
| ML | predykcje, wykresy i rzeczywiści reprezentanci dostępni |
| Ranking lokalny | 2 oprawy, poprawny eksport wyniku |
| Wyszukiwanie katalogowe | jawne kliknięcie, wynik i eksport dostępne |
| Eksport jakości i ML | dostępny w obu sesjach |
| Bezpośredni URL eksportu bez uwierzytelnienia | HTTP 200, zgodne bajty |
| Ponowna kontrola obu sesji po aktywacji wyników | własne pliki i niezmienione CSV, brak przenikania |
| Błędy JS i backendu w zaliczonym przebiegu | 0 |

Test dotyczy istniejącego obrazu na 8501, który jest starszy niż aktualny kod
gałęzi. **Nie jest to wdrożenie ani końcowy odbiór UI z baseline 95a3d79.**
Nie powtarzano benchmarku katalogowego ani regresji naukowej. Nie uruchamiano
treningu modeli, migracji lub zapisu do bazy.

## Plan Funnel i testy skryptów

Sprawdzono rzeczywiste wykonanie domyślnego planu:

```powershell
.\.venv\Scripts\python.exe deploy/start_funnel.py
```

Wynik: `authentication: none`, `target: http://127.0.0.1:8501`,
**`activated: false`**. Skrypt nie tworzył tras i nie potrzebował kont,
bcrypt, DPAPI ani historycznych plików zgody. Składnia wrappera PowerShell
jest poprawna; nie zmieniano ExecutionPolicy. Python działa bez wykonywania
pliku `.ps1`.

Docelowe polecenie przyszłej publikacji to
`tailscale funnel --bg --https=443 http://127.0.0.1:8501`.
Nie zostało wykonane. Skrypt uruchomi je dopiero z jawnym `--activate`.
Zweryfikowano składnię z lokalną pomocą CLI i
[dokumentacją Funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel).

- Testy zakresu `tests/test_funnel_deployment.py`: **23 passed**.
  Kontrola domyślnej ścieżki bez publikacji, aktywacja wyłącznie na atrapach,
  odmowa nadpisania istniejących tras, złego celu i osłabionych ograniczeń.
- Pełny pytest: **568 passed, 8 skipped**, 82,18 s. Pominięto testy jednorazowej
  bazy wymagające `PHOTOLAB_TEST_DATABASE_URL`; nie wykonywano DDL na bazie RO.
- Jedna powtórka zakresu w innej sesji uprawnień zgłosiła ostrzeżenie zapisu
  cache pytest; wszystkie 23 testy przeszły. Nie zmieniano ACL cache.
- `docker compose --env-file .env.docker config --quiet`: PASS, bez build/up.

## Ryzyka publicznego dostępu bez uwierzytelniania

Po przyszłym włączeniu każdy internauta będzie mógł korzystać z funkcji
aplikacji, także ML i wyszukiwania. Brak kont oznacza:

- **Brak poufności i indywidualnego odwołania dostępu.** Dostępne metadane,
  katalog, grafiki, oryginały i eksporty mogą być pobierane i kopiowane.
  Wymagają odpowiednich praw do publicznego udostępnienia. Wyłączenie tunelu
  nie odzyska pobranych wcześniej danych.
- **Brak tożsamości i ról.** Nie można wiarygodnie przypisać operacji osobie
  ani zablokować pojedynczego konta. Link do strony nie jest sekretem dostępu.
- **Izolacja sesji nie jest ACL.** Test potwierdza rozdzielenie wyników,
  ale znany, ważny URL eksportu można otworzyć anonimowo.
- **Ryzyko przeciążenia i nadużyć uploadu.** Limity kontenera oraz demo
  nie gwarantują odporności na wiele anonimowych sesji, kosztowne zapytania,
  wyczerpanie pamięci/pasma ani błędy parserów.
- **RO chroni zapis, nie odczyt.** Rola i mounty RO nie zastępują kontroli
  dostępu i nie rozwiązują podatności aplikacji ani ekspozycji innych usług hosta.
- **Zmiana warstwy HTTP.** Nie ma już polityki nagłówków dodawanej przez Caddy.
  Nie dodawano zamiennika w UI/backendzie. Publiczne HTTPS/WSS i zachowanie
  nagłówków wymagają oddzielnego odbioru po ewentualnej aktywacji Funnel.

Nie deklarujemy bezpieczeństwa publicznego wdrożenia na podstawie lokalnego
smoke. HTTPS szyfruje transport; nie uwierzytelnia odwiedzających aplikację.

## Stan końcowy i dowody

**Funnel: `No serve config`; Serve bez tras.** Caddy usunięty, port 8080
zwolniony. Aplikacja healthy, bez restartu i zmiany obrazu. Wszystkie konteksty
testowe zamknięte. Publicznego dostępu i zewnętrznego WSS nie testowano,
ponieważ publikacji nie uruchamiano.

Prywatne dowody: `deploy/private/stage4b-noauth-before.json`,
`stage4b-noauth-local.json`, `stage4b-noauth-final.json` i manifest archiwum
poprzedniej konfiguracji. Hasła, hashe bcrypt, DPAPI i prywatne konfiguracje
nie trafiły do terminala, raportu ani Git. Bieżąca instrukcja:
[Tailscale Funnel bez uwierzytelniania](TAILSCALE_FUNNEL_DEPLOYMENT.md).

Bez merge do `main`; etapu 5 nie rozpoczęto.

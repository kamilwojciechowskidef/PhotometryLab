# Tailscale Funnel — bez uwierzytelniania użytkowników

Decyzja projektowa z 29 grudnia 2026 zastępuje wariant Caddy Basic Auth.
Docelowa trasa:

```text
Internet → HTTPS Tailscale Funnel → http://127.0.0.1:8501 → aplikacja demo
```

Nie ma kont użytkowników aplikacji, bcrypt, DPAPI, bramy Caddy ani formularza
logowania. Tailscale może wymagać zalogowania operatora hosta do zarządzania
węzłem; nie jest to uwierzytelnianie osób odwiedzających aplikację.
Funnel udostępnia usługę w Internecie, a nie tylko wewnątrz tailnetu.
[Dokumentacja Funnel](https://tailscale.com/docs/features/tailscale-funnel).

**Funnel pozostaje wyłączony.** Aktualny obraz na 8501:
`photometrylab:stage5b2-37361de`, z minimalizacją mountów i szczegółów błędów.
Odbiór techniczny i pozostałe działania operatora:
[raport 5B.2](PUBLIC_READINESS_STAGE5B2.md). Potwierdzenie operatora o licencji
obejmuje cały udostępniany katalog; nie stanowi niezależnej weryfikacji dokumentu.
Publiczna aktywacja nadal wymaga osobnej decyzji; techniczny PASS planu jej nie zastępuje.

## Lokalna aplikacja i walidacja

Używany jest dotychczasowy kontener `photometrylab-app-1` z `compose.yaml`.
Port hosta ma pozostać dokładnie `127.0.0.1:8501:8501`; nie zmieniać na
`0.0.0.0`, adres LAN ani dowolny port publiczny. Pozostają tryb demo,
rola PostgreSQL RO, montowania RO, rootfs RO, limity 8 CPU / 12 GiB / 256 PID
oraz ograniczenia uploadów i wyszukiwania. Nie uruchamiać importera.

Aktualna polityka app to `always` (5B.4). Ręczne zatrzymanie kontenera jest
czasowe względem restartu silnika; trwałe wyłączenie serwisowe wymaga spójnego
`restart: 'no'` w Compose i kontenerze. [Procedura i rollback](HOST_AUTOSTART_RECOVERY.md).
Wyłączenie Funnel nie zatrzymuje lokalnej aplikacji. Nie aktywowano publikacji.

Domyślna walidacja nie uruchamia tunelu ani nie zmienia usług:

```powershell
.\.venv\Scripts\python.exe deploy/start_funnel.py
```

Sprawdza lokalną aplikację bez loginu, binding, stan kontenera, demo, limity,
RO plików i roli bazy oraz brak istniejących tras Serve/Funnel. Odrzuca
konfigurację z działającym lub pozostawionym kontenerem Caddy.
Na Windows dostępny jest także wrapper `deploy/start_funnel.ps1` bez flagi
`-Activate`; gdy polityka PowerShell blokuje `.ps1`, użyj powyższego Pythona
bez zmiany tej polityki.

Opcjonalny pełniejszy odbiór lokalny, bez włączania Funnel:

```powershell
.\.venv\Scripts\python.exe scripts/check_funnel_security.py `
  --smoke --catalogue-search --output deploy/private/no-auth-local-report.json
```

Nazwa checkera została zachowana, lecz jego aktualny kontrakt nie przyjmuje
poświadczeń. Testuje dwie anonimowe sesje, upload IES/LDT, ML, ranking lokalny,
jedno jawne wyszukiwanie katalogowe oraz eksporty i izolację sesji.
Domyślna walidacja planu nie uruchamia tego kosztowniejszego smoke.
Zależności pozostają dotychczasowe: `.venv`, Docker, Tailscale i dla smoke
Playwright z istniejącą przeglądarką Edge.

## Przyszłe włączenie — nie wykonano w 4B

Po odrębnej decyzji o publikacji, sprawdzeniu praw do danych oraz ekspozycji
hosta można jawnie uruchomić:

```powershell
.\.venv\Scripts\python.exe deploy/start_funnel.py --activate
```

Docelowe polecenie skryptu to `tailscale funnel --bg --https=443 http://127.0.0.1:8501`.
Nie ma już zależności od `funnel-approval.json`, raportu logowania ani sekretów
kont. Skrypt nie nadpisuje istniejących tras Serve/Funnel i nie wykonuje
zbiorczego resetu. Węzeł Tailscale musi mieć odpowiednie uprawnienie Funnel,
MagicDNS i HTTPS. CLI i wymagania: [Funnel command](https://tailscale.com/docs/reference/tailscale-cli/funnel).

Nie wskazuj portu 8080, katalogu dysku, PostgreSQL ani innej usługi.
Zatrzymanie wyłącznie tej przyszłej publikacji:

```powershell
tailscale funnel --https=443 off
tailscale funnel status
```

Po przyszłym włączeniu trzeba oddzielnie odebrać publiczne HTTPS/WSS,
uploady, ranking i eksporty z zewnętrznej sieci. Lokalny smoke nie dowodzi
działania publicznego tunelu. Nie uruchamiać równolegle historycznego profilu
Cloudflare/Access; nie jest częścią obecnej architektury.

## Konsekwencje braku uwierzytelniania

- Każdy internauta będzie mógł używać dostępnych funkcji i pobierać katalog,
  metadane oraz źródła udostępniane przez aplikację. Poufność URL nie stanowi
  kontroli dostępu. Sprawdź prawa do publicznego udostępnienia danych.
- Nie można odebrać dostępu konkretnej osobie, rozróżnić jej roli ani
  wiarygodnie przypisać jej operacji. Wyłączenie publikacji działa globalnie.
- Izolacja `session_state` oddziela bieżące wyniki; nie tworzy ACL dla plików.
  Znany URL wygenerowanego eksportu jest dostępny bez logowania.
- RO ogranicza zapis do bazy i magazynu, ale nie chroni przed odczytem,
  kopiowaniem danych, skanowaniem aplikacji ani wykorzystaniem błędów parserów.
- Anonimowe uploady, ML i wyszukiwania mogą zużywać CPU, RAM i pasmo.
  Istniejące limity zmniejszają koszt, nie gwarantują odporności na DoS.
- Funnel zapewnia publiczne HTTPS; nie zastępuje identyfikacji użytkownika.
  Usunięto również pośrednią politykę nagłówków Caddy. Nie dodawano jej
  zamiennika w aplikacji ani nie deklarujemy identycznych zabezpieczeń HTTP.
- Dostępność zależy od hosta Windows, Docker, PostgreSQL, Internetu i stanu
  Tailscale; uśpienie lub zatrzymanie hosta przerywa demonstrację. Ochrony
  niezależnie wystawionych portów hosta nie zapewnia sam tunel aplikacji.

## Historia

[Raport przygotowania Basic Auth](FUNNEL_FINAL_PREPARATION.md) i
[diagnostyka Caddy](CADDY_AUTH_STAGE4B.md) pozostają niezmienioną historią,
nie aktualną instrukcją wdrożenia. Ich wymóg ręcznego logowania anulowano
nową decyzją. Poprzedni Compose, Caddyfile, skrypty i prywatne ustawienia
zachowano w prywatnym archiwum wskazanym w raporcie 4B oraz w historii Git.

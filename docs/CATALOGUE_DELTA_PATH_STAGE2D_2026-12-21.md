# Streamlit delta path — diagnostyka 2D, 21.12.2026

Kontynuacja po zgodzie: [izolowany etap 2E](CATALOGUE_DELTA_PATH_STAGE2E_2026-12-21.md)
zakończył się PASS obserwowanej stabilności (54 interakcje), bez reprodukcji
i bez zmian aplikacji. Testowy indeks, instancję i granty wycofano.

**Błąd nieodtworzony bez 009. Przyczyna niepotwierdzona; kod aplikacji bez
zmian.** Obowiązuje warunek użytkownika: „Jeżeli nie uda się odtworzyć błędu
bez 009, nie wprowadzaj spekulacyjnych zmian. Przygotuj plan izolowanego
odtworzenia z indeksem”. Odbiór UI pozostaje NO-GO; nie wykonano ponownego DDL.

## Środowisko i rzeczywiste próby

Punkt odniesienia `5109640`, gałąź `perf/final-optimization`. Aktualny Docker,
Streamlit 1.68.0, Edge/Playwright, port 8501. Read-only preflight potwierdził
`photolab_sql_restore`, `photolab_demo`, `transaction_read_only=on`, brak
indeksu i znacznika 009. Nie działał importer. Nie zmieniano bazy, modeli,
bezpieczeństwa, kontenerów ani bibliotek; Funnel nie był uruchamiany.

Na podstawie `deploy/private/catalogue009_browser_20261221.py` wykonano:

1. Nową sesję, upload dwóch IES/LDT, działający lokalny ranking, aktywację ML
   i pobranie obu eksportów CSV.
2. Otwarcie katalogu; wyszukanie i wybór Gotham, zaznaczenie oprawy;
   wyszukanie i wybór COOPER, zaznaczenie; wyszukanie i wybór XAL;
   następnie wyszukanie TRILUX.
3. Obserwację `pageerror`, zakończeń fragmentów, komunikatów Plotly,
   ścieżek delta i identyfikatorów fragmentów.

Pierwsza próba osiągnęła ten sam komunikat sterownika `No option TRILUX`,
lecz **bez błędu JavaScript i bez pustej strony** (body 13 679 znaków).
Sama porażka selektora klawiaturowego nie odtwarza błędu z etapu 2C.

W drugiej, nowej sesji powtórzono całą sekwencję. Zamiast niepewnego
przechodzenia strzałkami bezpośrednio kliknięto widoczną opcję TRILUX.
Lista zawierała `All manufacturers`, `TRILUX`, `TRILUX GmbH & Co. KG`.
Wybór zakończył się poprawnym fragmentem po 23,601 s: **zero pageerror,
wyjątków backendu i pustych ekranów**, body 13 592 znaki. Wszystkie 11
obserwowanych interakcji katalogowych miało wyłącznie zakończenia fragmentów,
bez pełnego rerunu i bez komunikatów ponownego generowania Plotly.
Zaznaczenia trwały 0,163 i 0,139 s.

To diagnostyka sekwencji awarii, **nie odbiór 50 interakcji**. Nie deklaruje
się zaliczenia zmian stron, dodawania/usuwania, izolacji dwóch sesji ani
ciepłych powrotów producentów w ramach etapu 2D. Nie dodano testu udającego
reprodukcję potwierdzonego wcześniej błędu frontendu.

## Analiza fragmentów i granice wniosków

W `app.py` fragmenty `_render_main_catalogue` i `_render_sidebar_catalogue`
wywołują zagnieżdżony `_render_catalogue_selection`. Rodzic warunkowo
renderuje komunikat limitu 500 producentów, zakresy stron, tabelę,
wybór i szczegóły. `select_page` w `catalogue_controls.py` dodaje kontrolki
zakresu tylko dla odpowiednio dużej liczby stron. Zmienia to pozycję dziecka.

Zapisany przebieg bez 009 pokazał pozycje multiselect:

| Ścieżka delta | ID fragmentu |
|---|---|
| `[0,8,0,3,10,0]` | `9230d615ed916a7c8a863932f32f785c` |
| `[0,8,0,3,9,0]` | `abfd07327f55c71537de55f51d5a6e88` |
| `[0,8,0,3,8,0]` | `9145f79fbf4ea61ea68270c24e785d24` |

Streamlit 1.68.0 wyznacza ID fragmentu także ze ścieżki wywołania;
zapisuje kursory i kontekst kontenerów do późniejszego rerunu. Tutaj ID
zmieniały się wraz z pozycją. **Nie potwierdzono ponownego użycia starej
ścieżki ani nieprawidłowej delty w tych próbach.** Zagnieżdżenie i dynamiczna
struktura są obszarem dalszej diagnostyki, nie dowodem przyczyny.

Klucze wyboru rozdzielają `main`/`sidebar`; klucze paginacji zawierają
producenta, model i zakres. Roboczy wybór pozostaje w stanie sesji, a
fragment zaznaczenia nie wywołuje czytnika katalogu. Zatwierdzenie nowych
opraw celowo uruchamia rerun aplikacji; usuwanie/wyczyszczenie też zmienia
zestaw analizy. Nie stwierdzono tu niezamierzonego pełnego rerunu podczas
zmian producentów i zaznaczania.

W [2C](CATALOGUE_INDEX_009_DEPLOYMENT_2026-12-21.md) wystąpił rzeczywisty
`Bad delta path index 10 (should be between [0, 9])` i pusty body. Dziś
oryginalny selektor również zawiódł, ale interfejs pozostał poprawny.
Nie wolno utożsamiać tych dwóch wyników. Zależność od czasu dostarczania delt,
cache lub szybszego SQL z 009 pozostaje **hipotezą**. Nie ma podstaw do
wybrania konkretnej naprawy architektury na podstawie obecnych prób.

## Konkretny plan izolowanego odtworzenia — wymaga nowej zgody

1. Użyć istniejącej `photolab_restore_check_20261219_008`, której przeznaczenie
   potwierdzono w pilotażu 2B. Bez nowej kopii/restore. Krótko sprawdzić
   migracje 001–008, brak 009, zgodność metadanych pięciu producentów i
   stron z zapisanym pilotażem, wolne miejsce i brak konfliktujących klientów.
2. Sprawdzić istniejące uprawnienia roli demonstracyjnej w tej bazie.
   Jeśli brakuje SELECT, przed uruchomieniem uzgodnić wyłącznie minimalne
   granty testowej bazy. Nie używać roli właściciela/superusera dla aplikacji
   i nie zmieniać uprawnień bazy docelowej.
3. Uruchomić osobną instancję aplikacji z tego samego obrazu, wyłącznie na
   loopback, np. 8502. Prywatny DSN ma wskazywać bazę testową i wymuszać
   read-only. Artefakty/model/magazyn zachować jako istniejące mounty read-only;
   nie przełączać działającego portu 8501 ani publicznej bramy.
4. Oddzielnie zatwierdzić CREATE INDEX CONCURRENTLY z projektu 009 i jego
   rollback **tylko na bazie testowej**, wraz z obsługą znacznika. Zweryfikować
   pełną definicję, dwa klucze, valid/ready/live. Nie instalować 009 na celu.
5. W tej samej konfiguracji obrazu/przeglądarki porównać przebieg bez indeksu
   i z nim. Każdy przebieg zaczynać nowym kontekstem sesji, z tymi samymi
   dwoma plikami, aktywnymi ML/rankingiem i identyczną kolejnością zdarzeń.
   Nie odświeżać strony po błędzie, nie tłumić pageerror i nie dodawać
   opóźnień mających usunąć awarię.
6. Zapisywać dla każdego zdarzenia wysłany rerun/fragment ID, odebrane
   `script_finished`, ścieżki i typy delt oraz stan kontrolek i pageerror.
   Używać rzeczywistych opcji dropdownu i oczekiwania na zakończenie pracy,
   nie samego arbitralnego czasu. Skorelować pierwszą nieprawidłową ścieżkę
   z przebudową konkretnego kontenera.
7. Dopiero po reprodukcji dodać test przeglądarkowy: musi zawieść na starym
   kodzie z tym samym pageerror. Następnie sprawdzić minimalną naprawę
   stabilizującą kontenery lub rozdzielającą fragmenty, zachowując wygląd,
   stan sesji i zerowe odczyty podczas zaznaczania.
8. Odbiór po naprawie: ≥50 kolejnych interakcji jednej sesji z ML/rankingiem,
   wszystkie wymagane operacje i izolacja drugiej sesji; zliczyć SQL/odczyty
   w osobnym przebiegu profilowanym. Czas mierzyć bez profilera. Wymagać
   zerowych pageerror/pustych ekranów, zaznaczeń ≤0,5 s i ciepłych zmian
   producentów ≤2 s. Po próbie usunąć 009 z bazy testowej i sprawdzić rollback.

Żadnego z planowanych zapisów ani nowej instancji nie wykonano w etapie 2D.
Plan pozostawia docelową bazę, modele, metody i konfigurację bezpieczeństwa
bez zmian.

## Dowody i testy

Lokalnie poza Git: `deploy/private/catalogue-delta-before-20261221.json`
i `catalogue-delta-before-direct-20261221.json` zawierają wyniki, delta paths
i błędy; sterowniki `catalogue_delta_before_20261221.py` oraz
`catalogue_delta_before_direct_20261221.py` odtwarzają użyte sekwencje.
Oryginalny raport i błędy 2C zachowano bez zmian.

Pełna regresja wyjściowa: **475 passed, 8 skipped**. Kod i testy nie zmieniły
się; nową regresję frontendu można uznać za wiarygodną dopiero po uzyskaniu
powtarzalnego błędu. Decyzja: **NO-GO naprawy spekulacyjnej; potrzebna zgoda
na opisany eksperyment wyłącznie w istniejącej bazie izolowanej.**

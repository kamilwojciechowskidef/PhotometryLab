# Izolowany eksperyment delta path — etap 2E, 21.12.2026

Kontynuacja: [końcowy etap 2F](CATALOGUE_INDEX_009_FINAL_ACCEPTANCE_2026-12-21.md)
zakończono PASS na 8501; docelowy 009 pozostawiono, optymalizację katalogu zamknięto.

**PASS obserwowanej stabilności. Błędu nie odtworzono, przyczyny nie ustalono
i nie deklaruje się jego naprawienia.** Kod aplikacji i fragmentów pozostał
bez zmian. Po zakończeniu usunięto instancję 8502, cofnięto testowy 009
i tymczasowe granty. Docelowa baza oraz instancja 8501 nie zmieniły się.

## Izolacja i preflight

Punkt odniesienia `7b9b279`, `perf/final-optimization`. Użyto istniejącej
`photolab_restore_check_20261219_008`, PostgreSQL 19.0, tego samego obrazu
Docker co 8501 (ID zaczynające się `4b4122093759`), Streamlit 1.68.0 i Edge
159.0.4402.72. Nie tworzono kopii/restore i nie zmieniano wersji bibliotek.

Potwierdzono migracje 001–008, brak 009, konfliktów i importerów, dostępne
miejsce. Liczności pięciu producentów były zgodne z pilotażem; jednym SELECT
porównano 250 pełnych wierszy pierwszych stron ze zapisanym wynikiem pilotażu.
Rola `photolab_demo` miała CONNECT, lecz brak USAGE/SELECT w bazie testowej.
Po osobnej zgodzie nadano tymczasowe USAGE schematu i SELECT na 11 istniejących
tabelach, bez CREATE, zapisu, nowych ról i zmian PUBLIC. Na końcu je cofnięto.

Osobny projekt Compose `photolab-stage2e` publikował wyłącznie
`127.0.0.1:8502`; zachował non-root, oryginalny entrypoint z kontrolami
uprawnień, limity 8 CPU/12 GiB, artefakty i magazyn read-only oraz prywatny
sekret. Połączenie wskazywało bazę testową, rolę demo i read-only.
Nie przełączano DSN, kontenera ani bramy instancji 8501.

## Porównanie sekwencji bez indeksu i z 009

W nowych kontekstach przeglądarki odtworzono sekwencję z 2C: upload IES/LDT,
ranking i aktywne ML, eksporty, otwarcie katalogu, Gotham + zaznaczenie,
COOPER + zaznaczenie, XAL, TRILUX. W obu wariantach 11 interakcji katalogowych
przeszło bez pageerror i pustego ekranu. Rejestrowano wysłane reruny,
fragment IDs, odebrane zakończenia, typy/ścieżki delta i błędy frontendu.
Nie przechwytywano błędów w celu kontynuowania testu ani nie odświeżano strony.

Zatwierdzony projekt 009 wykonano przez psql autocommit wyłącznie na bazie
testowej. Proces psql trwał 13,125 s, indeks miał 86 867 968 B (82,844 MiB),
przyrost WAL klastra w oknie wyniósł 78 696 256 B. Sprawdzono pełną definicję,
oba klucze B-tree, valid/ready/live i znacznik 009. Nie wykonywano ANALYZE.

Po braku reprodukcji uruchomiono rozszerzony przebieg z indeksem i nową sesją:

| Pierwszy wybór producenta | Bez 009 [s], n=1 | Z 009 [s], n=1 |
|---|---:|---:|
| Gotham Architectural Lighting | 3,085 | 1,085 |
| COOPER STREETWORKS¹ | 22,146 | 1,145 |
| XAL | 10,647 | 0,563 |
| TRILUX | 40,314 | 0,601 |
| Soraa Inc. | — | 0,878 |

¹ Pełna nazwa jak w 2B/2C. Soraa była dodatkową częścią rozszerzonego przebiegu,
poza bazową sekwencją kończącą się na TRILUX. Czasy dotyczą zatwierdzenia
wyboru w dropdownie, bez cache strony tej sesji; nie oznaczają zimnego cache OS.
Są to pomiary przeglądarki, nie SQL ani AppTest.

## Rozszerzony odbiór — 54 kolejne interakcje jednej sesji

Przez cały przebieg były aktywne ranking i ML. Wykonano: otwarcie katalogu,
21 zmian wyszukiwania producenta, 5 pierwszych i 16 ponownych wyborów,
3 zaznaczenia, 3 zmiany stron, 2 zmiany filtra modelu, dodanie trzech opraw,
zaznaczenie do usunięcia i usunięcie jednej. Łącznie **54** działania głównej
sesji; druga, równolegle otwarta sesja miała własne uploady i pusty zestaw DB.

| Interakcja | n | Mediana [s] | Maksimum [s] |
|---|---:|---:|---:|
| Pierwszy wybór dokładnego producenta | 5 | 0,878 | 1,145 |
| Ponowny wybór dokładnego producenta | 16 | 0,351 | 0,569 |
| Zaznaczenie oprawy katalogu | 3 | 0,145 | 0,146 |
| Wyszukiwanie nazwy producenta | 21 | 0,332 | 0,608 |
| Zmiana strony | 3 | 0,536 | 0,541 |
| Filtr modelu / wyczyszczenie | 2 | 1,620 | 2,899 |
| Dodanie do analizy | 1 | 1,242 | 1,242 |
| Usunięcie z analizy | 1 | 0,721 | 0,721 |

Pomiar: zdarzenie zatwierdzenia → zakończenie odpowiedniego przebiegu
Streamlit, stan idle i dwie klatki renderowania. Wyszukanie nazwy jest osobną
interakcją przed wyborem; tabela podaje czas zatwierdzenia każdej kontrolki
oddzielnie. Nie stosowano cache
gotowych rankingów do przyspieszania operacji katalogu ani opóźnień maskujących
awarię. Profilowanie wykonano osobno.

**Zero pageerror, delta path errors, wyjątków backendu i pustych ekranów.**
Wybór zachował się między producentami, filtrami i stronami 1/2. Po dodaniu
trzech opraw eksporty rankingu i ML obejmowały rozszerzony zestaw; po usunięciu
zestaw miał dwie oprawy. W drugiej sesji brakowało tych zapisanych wyborów,
a eksporty obu sesji nie zawierały nazw uploadów drugiej sesji.
Dokładnie dwa pełne reruny wynikały z dodania/usunięcia zestawu analizy;
pozostałe działania katalogowe wykonały fragmenty bez ponownego Plotly.

Oddzielny, profilowany proces tej samej instancji testowej zliczał wykonania
SQL, odczytów źródeł/fotometrii, predykcji, weryfikacji reprezentantów i Plotly.
**Pięć zaznaczeń multiselect katalogu: każda różnica wszystkich tych liczników
wyniosła zero.** Instrumentacja zachowała oryginalne kontrole entrypointu,
nie zmieniała kodu aplikacji i nie uczestniczyła w pomiarze czasów powyżej.
Zachowano pięć różnic liczników w JSON; surowego pliku tmpfs nie udało się
wyeksportować przez Docker cp przed usunięciem kontenera.

Nieukończone próby sterownika zachowano i wyłączono z powyższych statystyk:
dotyczyły niezgodnych selektorów opcji/tagów oraz przypisania późnego rerunu
po jawnym pobraniu CSV do następnej interakcji. Poprawiono oczekiwanie na
zakończenie żądanego pobrania, bez stałych opóźnień. Te błędy sterownika nie
były reprodukcją delta path ani podstawą do zmiany fragmentów aplikacji.

## Sprzątanie, regresja i wniosek

- Usunięto tylko kontener i sieć projektu testowego; 8502 nie pozostaje aktywny.
- Rollback 009 przez zatwierdzony psql: exit 0, cały proces 0,073 s.
  Przywrócono wcześniejsze indeksy/stany i migracje 001–008; brak INVALID.
- Cofnięto tymczasowe SELECT/USAGE. Efektywne uprawnienia roli w testowym
  schemacie wróciły do stanu sprzed próby; nie zmieniano praw bazy docelowej.
- Docelowe ACL/RLS, indeksy i migracje są zgodne z preflightem;
  009 nie ma ani na celu, ani w bazie testowej. ID, obraz i czas startu 8501
  pozostały identyczne; aplikacja jest healthy.
- Pełna regresja przed/po: **475 passed, 8 skipped**. Użyto prywatnego
  `--basetemp` w workspace, ponieważ pierwszy przebieg miał błędy dostępu
  do domyślnego TEMP. Nie były to błędy asercji aplikacji.

**PASS wyłącznie obserwowanej stabilności w tym eksperymencie.** Przyczyna
awarii 2C nadal niepotwierdzona; nie wprowadzono spekulacyjnej naprawy ani
testu deklarowanego jako reprodukcja tamtej awarii. Filtr modelu pozostał
wolniejszy (2,899 s); nie optymalizowano go. Wynik nie jest wdrożeniem 009
na bazie docelowej ani dowodem, że błąd nigdy nie wystąpi. Nie aktywowano Funnel.

Dowody lokalne: `deploy/private/stage2e-summary-20261221.json` (sumy dowodów
i sprostowanie odziedziczonego opisu liczby kontekstów),
`stage2e-browser-without-index-final.json`, `stage2e-browser-with-index.json`,
`stage2e-browser-with-index-acceptance-50.json`, `stage2e-browser-profile.json`,
`stage2e-index.json`, `stage2e-final-check.json`. Surowych raportów nie zmieniano.
Sterowniki: `stage2e_browser.py`, `stage2e_profile_browser.py`,
`stage2e_profile_bootstrap.py`; wszystkie pozostają w prywatnym katalogu.

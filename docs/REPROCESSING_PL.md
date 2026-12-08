# Kontrolowane ponowne przetwarzanie fotometrii

`python -m photolab.reprocess` ponownie odczytuje oryginały z archiwum SHA-256.
Domyślnie tylko raportuje; `--apply` zapisuje zmiany. Przetwarzane są wyłącznie
rekordy z istniejącą fotometrią, w podanym przedziale ID. Rekordy odrzucone
przy imporcie i brakujące oryginały wymagają osobnego postępowania.

Przed zapisem wykonaj i sprawdź kopię PostgreSQL, archiwum oryginałów i próbek
badawczych. Zatrzymaj importer, indeksowanie i inne procesy zmieniające katalog
na cały czas operacji. Procesy potomne reprocess służą wyłącznie do odczytu
i obliczeń. Nie używaj narzędzia współbieżnie z importem ani indeksowaniem.
Kilka przebiegów reprocess jest dopuszczalnych tylko dla jawnie rozłącznych
przedziałów ID oraz osobnych plików raportów; nie uruchamiaj dwóch przebiegów
o nakładających się zakresach.
Procedura nie zachowuje zamrożonych migawek badawczych w aplikacji: wyniki ocen
oparte na starych danych mogą wymagać odtworzenia z kopii. Przywracanie całej
bazy z kopii wymaga osobnego planu; historia w bazie nie zastępuje backupu.

Gdy oryginały są dostępne w ZIP-ach powiązanych z partiami importu, próbę
bez zapisu i bez rozpakowywania plików na dysk można wykonać poleceniem:

```powershell
.venv\Scripts\python.exe -m photolab.reprocess_zip_trial --zip-root E:\zip --end-id 1000 --limit 1000 --workers 8 --report benchmark/zip-dry.jsonl
```

Narzędzie korzysta z powiązań w `zip_bundle_assets` i opisów partii importu;
sprawdza ścieżkę ZIP, rozmiar i SHA-256 zawartości. Brak powiązania albo
niezgodność oznacza błąd w raporcie. Domyślnie jest to wyłącznie odczyt.
Po wykonaniu kopii, zastosowaniu migracji 007, zatrzymaniu innych procesów
zmieniających katalog i zweryfikowaniu próby można uruchomić ten sam zakres
z `--apply` i nową nazwą raportu. Zapis korzysta z tej samej historii i zasad
wznowienia co `photolab.reprocess`. Wariant ZIP zatwierdza ograniczone partie
rekordów jako całość, a każdy rekord jest zabezpieczony punktem zapisu; awaria
wycofuje niezakończoną partię. Raport jest dopisywany po zatwierdzeniu partii.
Narzędzie
nie odtwarza magazynu oryginałów; oryginalne ZIP-y muszą pozostać dostępne.
Opcja `--reverse` odczytuje ten sam przedział (`--start-after` wyłączne,
`--end-id` włączne) w kolejności malejącej. Aby wznowić taki przebieg po
ostatnim zapisanym ID z raportu, ustaw `--end-id` na to ID minus jeden oraz
zachowaj pierwotne `--start-after`; w przypadku błędów sprawdź i ponów również
odpowiednie zakresy błędnych rekordów. Zapis bazy może wyprzedzić raport po
awarii; powtórzenie zakresu jest bezpieczne dzięki historii wersji.

1. Zapisz wersję kodu i zależności oraz stan katalogu. Zastosuj migrację schematu
   `007_reprocessing_history.sql` standardowym mechanizmem projektu dopiero po
   wykonaniu kopii. Dry-run nie wymaga migracji 007.
2. Wykonaj ograniczoną próbę, np. ID 1–1000 (dostosuj zakres do katalogu):

```powershell
.venv\Scripts\python.exe -m photolab.reprocess --end-id 1000 --limit 1000 --workers 4 --report reprocess-dry-001.jsonl
```

3. Przejrzyj raport JSONL i porównaj `old_to_cd`, `new_to_cd`, statusy oraz
   `photometry_changed`. `error` oznacza brak, uszkodzenie lub odrzucenie źródła;
   taki rekord nie zostanie zmieniony. Kod wyjścia 1 oznacza co najmniej jeden
   problem. Zweryfikuj próbki z niezależnym źródłem fotometrycznym. `to_cd`
   `null` oznacza brak wiarygodnej konwersji bezwzględnej.
4. Po zatwierdzeniu zakresu i wyników próby można uruchomić identyczny zakres
   z `--apply` i nową nazwą raportu:

```powershell
.venv\Scripts\python.exe -m photolab.reprocess --end-id 1000 --limit 1000 --workers 4 --apply --report reprocess-apply-001.jsonl
```

5. Dla każdej kolejnej partii ustaw `--start-after` na ostatni ID z poprzedniej
   partii, `--end-id` na koniec zatwierdzonego zakresu i nową nazwę raportu.
   Przejrzyj wszystkie błędy przed przejściem dalej. Wznawianie od ostatniego ID
   pomija wcześniejsze błędy; po usunięciu przyczyny ponów odpowiedni zakres.
   Wersja przetwarzania w historii zapobiega powtórnemu zapisowi już wykonanych
   rekordów (`already_processed`). `changed_concurrently` oznacza, że rekord
   zmienił się od odczytu i został pominięty. Raport jest tworzony wyłącznie jako
   nowy plik, nigdy nadpisywany. Jego zapis może zostać przerwany po zatwierdzeniu
   transakcji; historia w bazie jest źródłem informacji o dokonanym zapisie.

Każda transakcja blokuje rekord fotometrii i pliku, porównuje stan z wcześniej
odczytanym i archiwizuje dotychczasową fotometrię, jakość, wszystkie wersje cech
oraz błędy generowania w `photolab.reprocessing_history`. Następnie usuwa stare
aktywne cechy i błędy, zapisuje nową fotometrię i jakość oraz, jeżeli możliwe,
nową cechę bieżącej wersji. Awaria cofa transakcję pojedynczego rekordu. Dane
źródłowe, SHA-256, aliasy i historia importu nie są zmieniane. Historia zwiększy
rozmiar bazy; zaplanuj miejsce również na WAL i kopię zapasową. Przywracanie
historycznych rekordów nie jest automatyczne i wymaga osobno sprawdzonej procedury.

Na 20-rdzeniowym procesorze można zwiększać `--workers` do 20. Zacznij od 4,
porównaj czas i obciążenie dysku oraz PostgreSQL, następnie sprawdź np. 8 lub 12;
większa liczba nie gwarantuje przyspieszenia. Rozmiar partii jest ograniczony
(`--batch-size`, domyślnie 32), a zapis do bazy jest sekwencyjny. Procesy
obliczeniowe ograniczają liczbę wątków BLAS do jednego na proces. Nie wykonano
benchmarku na komputerze użytkownika.

Po zakończeniu porównaj raporty, liczbę źródeł i rekordów oraz spójność jakości,
fotometrii i aktywnego indeksu. Zachowaj raporty wraz z wersją kodu i kopią.
Walidacja syntetyczna i sam udany przebieg nie dowodzą zgodności z rzeczywistymi
plikami producentów ani poprawności wyników wcześniejszych badań.

## Wyniki kontroli lokalnego katalogu — 8 grudnia 2026

Kontrolę wykonano po ponownym przetworzeniu katalogu kodem z gałęzi `Audit`
(`bac7e66`, wersja przetwarzania `reparse-2026-12-audit-v1`). Liczby opisują
stan lokalnej bazy i archiwum w dniu kontroli; nie są wynikiem pomiarów nowej
instalacji ani potwierdzeniem jakości każdego źródła przez producenta.

W przebiegu wyłącznie do odczytu odczytano z powiązanych archiwów ZIP wszystkie
**1 551 720 źródeł** i sprawdzono ich rozmiar i SHA-256 względem bazy. Nie
stwierdzono niezgodności ani błędów dostępu. Sprawdzono jedną odnalezioną kopię
każdego źródła, nie wszystkie kopie w archiwach. Przed przebiegiem nie wykryto
działającego importera ani indeksowania; nie wykonano zamrożonej migawki całej
bazy, dlatego wynik zakłada brak równoczesnych zmian danych w trakcie odczytu.

| Kontrola | Wynik |
|---|---:|
| Zapisane fotometrie ponownie odczytane i zgodne z bazą | 1 491 513 / 1 491 513 |
| Raporty jakości zgodne z ponowną oceną | 1 491 513 / 1 491 513 |
| Wektory cech zgodne po ponownym obliczeniu | 1 486 853 / 1 486 853 |
| Fotometrie, dla których zgodnie z oceną nie utworzono cech | 4 660 |
| Źródła bez zapisanej fotometrii, ponownie odrzucone przez parser | 60 207 / 60 207 |

Porównanie cech obejmowało wartości wektora, skrót, obrót kanoniczny i kody
indeksu; normę sprawdzono z tolerancją numeryczną. Przebiegi zakresów miały
1 255 wspólnie sprawdzonych rekordów, które odjęto przy zliczaniu unikalnych
wyników. Dla źródeł bez fotometrii bieżący parser zachował wcześniejszą
klasyfikację: 59 660 `damaged`, 515 `unsupported` i 32 `incomplete`. Są to
kategorie programu, a nie niezależne potwierdzenie fizycznego uszkodzenia pliku.

Porównanie ze stanem sprzed aktualizacji wykazało zmianę przelicznika `to_cd`
w 20 661 rekordach: w 19 369 zmieniła się wartość liczbowa, a w 1 292
przelicznik stał się niedostępny. Natywne macierze światłości, kąty i symetrie
pozostały bez zmian. Pełny zestaw testów programu przeszedł: **217 testów**.
W dodatkowych testach analitycznych odchylenie całkowanego strumienia wyniosło
około 0,016% dla rozsyłu stałego i 0,063% dla rozsyłu lambertowskiego.

Porównanie z DIALux evo 14.1 objęło trzy zaakceptowane pliki i dotyczyło
wartości dostępnych w interfejsie; dwóch kolejnych plików nie zaimportowano ze
względu na ograniczenia licencji. W jednym przypadku LDT widoczny w DIALux
strumień 5 513 lm zgadzał się z wartością w nagłówku, a numeryczna całka
PhotometryLab wyniosła około 5 509,2 lm. W jednym pliku IES DIALux pokazał
5 136 lm, a kontrolna całka PhotometryLab przy hipotetycznym pominięciu pola
balastu wyniosła około 5 134,4 lm; parser zachował dla niego brak wiarygodnej
konwersji bezwzględnej. Nie uzyskano niezależnej tabeli światłości według kątów
ani dowodu interpretacji balastu dla innych plików i wersji IES.

Wyniki dają mocne podstawy do stwierdzenia, że zapis i przetwarzanie katalogu
są spójne i powtarzalne w sprawdzonym zakresie. Testy nie wykazały w nim
niezgodności, ale ponowny odczyt wykorzystywał ten sam parser i algorytm cech
co przetwarzanie, więc nie dowodzi niezależnie poprawności ich założeń.
Porównanie kilku plików w DIALux nie potwierdza pełnej zgodności wszystkich
wariantów IES/LDT. Nadal potrzebne są niezależne pliki referencyjne i testy
zwłaszcza balastu IES, wielu zestawów lamp oraz orientacji asymetrycznych
rozsyłów. Nie należy przedstawiać tych wyników jako certyfikacji narzędzia.

Szczegółowe raporty, skrypty kontrolne i próbki producentów pozostają lokalnie
w ignorowanym przez Git katalogu `benchmark/`, m.in. `validation-final-20261208.json`,
`validation-combined-20261208.json`, `validation-no-photometry-20261208.json`
i `dialux-validation/results.json`. Nie są częścią repozytorium i nie należy
traktować ich jako dostępnych odbiorcy klona. Dane w bazie i oryginały ZIP nie
były zmieniane podczas kontroli.

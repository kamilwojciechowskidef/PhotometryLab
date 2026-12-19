# Próba odtworzenia PhotometryLab

## Wynik historyczny

Próba z 13 grudnia odtworzyła bazę do odizolowanego środowiska testowego. Kontrole schematu, liczności, statusów jakości, digestu cech i próbki fotometrii zgodziły się ze źródłem. Pełne odtworzenie magazynu oryginalnych bajtów i read-only smoke test zostały wcześniej zakończone powodzeniem. Szczegóły lokalne pozostają w prywatnym manifeście.

Oryginalne archiwa ZIP pozostały nietknięte. Nie trenowano modeli ani nie uruchamiano ponownego importu.

## Aktualizacja: 19 grudnia 2026

Nowa logiczna kopia PostgreSQL i jej odtworzenie do osobnego środowiska testowego zakończyły się kodem 0. `pg_restore --list` oraz `pg_restore --exit-on-error` przeszły. Liczności tabel, schemat, statusy jakości i digest cech zgodziły się. Całą tabelę assetów ZIP porównano po wszystkich kolumnach bez różnic. Pełne porównanie wiersz po wierszu pozostałych tabel przerwano zgodnie z poleceniem i nie jest ono deklarowane jako zakończone. Szczegóły operacyjne kopii znajdują się wyłącznie w prywatnym manifeście poza repozytorium.

Wcześniejsza różnica 300 assetów względem kopii z 13 grudnia wynikała z dwóch późniejszych, poprawnych ponownych importów z 18 grudnia; niczego nie usuwano ani automatycznie nie naprawiano. Skonfigurowany magazyn źródeł nie został uznany za pełny. Wcześniejszej pełnej, pozytywnej walidacji magazynu nie powtarzano.

Na nowym środowisku testowym przeprowadzono read-only preflight i próbę migracji 008. Migracja zakończyła się, `mismatches = 0`, a listy producentów i filtry były identyczne przed i po. Docelowej bazy nie zmieniono. Szczegóły profilu wydajności i planu dalszych prac: [raport etapu końcowego](FINAL_OPTIMIZATION_PROFILE_2026-12-19.md).

## Ograniczenia i decyzja

Odtworzenie bazy i odczyt danych zostały zweryfikowane; dodatkowe porównanie wszystkich kolumn pozostałych tabel nie zostało zakończone. Migracja 008 została zastosowana wyłącznie na odizolowanym środowisku testowym. Wdrożenie na bazie docelowej wymaga osobnej zgody.

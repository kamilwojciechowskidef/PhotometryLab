# Próba odtworzenia PhotometryLab

## Wyniki

Logiczna kopia PostgreSQL została poprawnie odtworzona do odizolowanej bazy
testowej z `pg_restore --exit-on-error`. Kontrole schematu, liczności głównych
tabel, statusów jakości, digestu cech i deterministycznej próbki fotometrii
zgodziły się ze źródłem. Read-only smoke test katalogu aplikacji przeszedł.
Nie uruchamiano migracji 008.

Lokalną kolekcję oryginalnych ZIP-ów sprawdzono bez rozpakowywania ich na dysk
i bez ponownego importu. Hash każdego pliku fotometrycznego w bazie ma
odpowiadającą zawartość w czytelnych archiwach źródłowych. Szczegółowy
inwentarz, ścieżki, sumy kontrolne i wyniki plikowe pozostają w prywatnym,
lokalnym manifeście zabezpieczenia danych.

Zamrożone manifesty modeli i ich binaria, wyjścia scoringu z checkpointem oraz
wszystkie fragmenty indeksu Fourier zostały sprawdzone sumami SHA-256. Zgodne
są również katalog SQLite, metadane eksportu i model PCA wyszukiwania.

## Ograniczenia odtwarzania

Archiwa ZIP są źródłami skompresowanymi; nie są rozpakowanym magazynem
content-addressed wskazywanym przez rekordy aplikacji. Magazyn ten nie jest
obecnie dostępny. Przed uruchomieniem odtworzonej aplikacji trzeba go odtworzyć
z archiwów i zweryfikować każdy zapisany hash. Samo pokrycie hashy fotometrii
nie potwierdza odtworzenia wszystkich plików towarzyszących ZIP. Wyniki
szczegółowych kontroli archiwów pozostają w prywatnym raporcie lokalnym.

Backup PostgreSQL i próba odtworzenia przeszły kontrole opisane w lokalnym
raporcie. Nie powtarzano eksportu ani odtworzenia.

## Decyzja

**NO-GO do pełnego odbioru odtwarzalności aplikacji**, dopóki magazyn
content-addressed nie zostanie odtworzony i zweryfikowany. Kopia PostgreSQL,
pokrycie hashy źródeł fotometrycznych i zamrożone artefakty ML przeszły
opisane kontrole.

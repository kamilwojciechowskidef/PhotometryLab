# Próba odtworzenia PhotometryLab

## Wynik

Logiczna kopia PostgreSQL została wcześniej odtworzona do odizolowanej bazy
testowej z `pg_restore --exit-on-error`. Kontrole schematu, liczności głównych
tabel, statusów jakości, digestu cech i deterministycznej próbki fotometrii
zgodziły się ze źródłem. Końcowa próba magazynu plików zakończyła się powodzeniem.

Oryginalne archiwa ZIP pozostały nietknięte. Z checkpointów odtworzono wszystkie
unikalne zasoby wymagane przez rekordy fotometrii i zasoby towarzyszące. Każdy
zapis był weryfikowany przez `save_source`/`read_source`; wszystkie cztery
procesy wznowienia zakończyły się bez błędów. Końcowa inwentaryzacja potwierdziła
zgodną liczbę plików, sumę rozmiarów i kanoniczny układ ścieżek SHA-256. Dwa
osierocone pliki tymczasowe miały zweryfikowane kopie kanoniczne i zostały
usunięte; ponowna inwentaryzacja nie wykazała dodatkowych ani wadliwych wpisów.

Read-only smoke test na bazie odtworzeniowej przeszedł: załadowano zapisaną
fotometrię i potwierdzono hash oryginalnych bajtów, odczytano i sparsowano
sidecar JSON oraz utworzono podgląd JPG. Test nie zapisywał do PostgreSQL.

Szczegółowe liczności, lokalizacje i raporty pozostają w prywatnym manifeście
lokalnym; nie są publikowane w repozytorium. Zamrożone manifesty oraz artefakty
ML zostały zweryfikowane w uprzedniej kontroli. Nie trenowano modeli ani nie
uruchamiano ponownego importu.

## Zakres i ograniczenia

ZIP-y są skompresowanymi źródłami, a nie magazynem content-addressed. Odtworzenie
magazynu jest oddzielne od kopii PostgreSQL. Odtwarzanie korzystało z
odizolowanej bazy tylko do odczytu; nie zmieniono istniejącej bazy ani nie
uruchomiono migracji 008. Nie zmieniano archiwów, modeli, indeksów badawczych
ani wyników pracy magisterskiej.

## Decyzja

**GO dla odtwarzalności magazynu źródeł i read-only smoke testu.** Migracja 008
pozostaje niewdrożona i wymaga oddzielnej zgody przed uruchomieniem na bazie
docelowej.

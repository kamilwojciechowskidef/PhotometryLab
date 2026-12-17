# Magazyn plików źródłowych

Przycisk zapisu w aplikacji archiwizuje oryginalne bajty (także plików odrzuconych),
a następnie zapisuje transakcję PostgreSQL. Domyślna lokalizacja to
`data/private/sources`, ignorowana przez Git. Opcjonalne ustawienie w `.env`:

```dotenv
PHOTOLAB_ARTIFACT_DIR=D:/PhotometryLab-private/sources
```

Zmienna środowiskowa ma pierwszeństwo. Ścieżki względne odnoszą się do katalogu
projektu. Katalog nie jest szyfrowany: ogranicz dostęp uprawnieniami systemu.
Zmiana lokalizacji wymaga przeniesienia całej zawartości magazynu.

Plik trafia pod `<pierwsze 2 znaki SHA-256>/<SHA-256>`. Nazwa użytkownika nie
wpływa na ścieżkę. Zapis publikuje gotowy plik przez dowiązanie twarde; system
plików musi je obsługiwać (np. lokalny NTFS). Duplikaty używają jednej kopii.
Uszkodzona kopia jest zgłaszana i nie jest nadpisywana. Limit wynosi 5 MiB.

W zakładce katalogu zaznacz `Browse source archive`. Wybierz plik, pobierz
oryginał albo wykonaj `Reparse source and preview quality`. Przed udostępnieniem
zawsze sprawdzane są SHA-256 i rozmiar. Ponowne parsowanie jest podglądem;
nie nadpisuje zapisanej fotometrii ani historycznego raportu.
Stare rekordy uzupełnia się przez ponowny import oryginalnego pliku.

## Awarie i kopie zapasowe

Baza i system plików nie mają wspólnej transakcji. Zapis pliku poprzedza zapis
bazy. Błąd bazy może pozostawić poprawny, niepowiązany artefakt: zachowujemy go,
a ponowienie importu wykorzysta tę samą kopię. Nie ma automatycznego czyszczenia.
Przerwanie procesu może pozostawić plik tymczasowy; nie jest on rekordem katalogu.

Przed kopią zapasową wstrzymaj importy. Wykonaj kopię PostgreSQL (np. pg_dump)
oraz całego katalogu źródeł. Odtwarzaj obie części, ustaw lokalizację magazynu
i sprawdź pobieranie kilku plików. Sama kopia bazy nie zawiera oryginałów.
Brakujący lub uszkodzony plik przywróć z zaufanej kopii; aplikacja zweryfikuje hash.
Nie zapisuj źródeł producentów w publicznym repozytorium.

## Odtwarzanie istniejącego magazynu

Odtwarzanie wykonuje się z oryginalnych archiwów do nowego, prywatnego katalogu;
nie jest to ponowny import i nie wymaga zapisu do PostgreSQL. Najpierw połącz
się z odtworzoną lub zatwierdzoną bazą w trybie read-only i pobierz oczekiwane
`sha256`, rozmiary oraz ścieżki z `photometry_files` i `zip_bundle_assets`.
Ścieżka każdego rekordu musi być równa `<pierwsze 2 znaki SHA-256>/<SHA-256>`.
Sprawdź konflikty rozmiarów dla tego samego hashu, deduplikuj po SHA-256
i oszacuj sumę rozmiarów unikalnych treści. Do oszacowania dodaj alokację
systemu plików, MFT, katalogów oraz zapas wolnego miejsca.

Ustal plik członkowski archiwum z proweniencji partii i `original_filename`.
Jeśli opis źródła nie wskazuje bezpośrednio archiwum, wyszukaj oczekiwany hash
wśród kandydatów i zaakceptuj go dopiero po zgodności hashu i rozmiaru. Nie
rozpakowuj ścieżek ZIP bezpośrednio na dysk; odczytuj pojedynczy wpis i
przekazuj jego oryginalne bajty do `save_source`. Funkcja zapisuje atomowo,
nie nadpisuje istniejącego obiektu i weryfikuje zapis przez `read_source`.

Zapisuj prywatny checkpoint po całej partii archiwum, dopiero gdy wszystkie
oczekiwane wpisy zostały dopasowane i zweryfikowane. Po wznowieniu zaufaj
ukończonej partii dopiero po sprawdzeniu jej hashy w magazynie; nieukończoną
partię odczytaj ponownie. Dla duplikatu SHA-256 przechowuj jeden plik, ale
sprawdź każde powiązanie w bazie względem jego rozmiaru i ścieżki.

Przed użyciem ustaw `PHOTOLAB_ARTIFACT_DIR` na nowy katalog tylko dla bieżącego
procesu aplikacji. Końcowa kontrola musi potwierdzić brak brakujących hashy,
rozmiarów i ścieżek dla obu tabel. Wykonaj read-only smoke test: pobierz
zapisany rekord fotometrii i jego oryginalne bajty, odczytaj metadane sidecara
JSON oraz utwórz bezpieczny podgląd JPEG/PNG przez `preview_image`. Nie
uruchamiaj migracji ani importera w ramach odtwarzania.

### Kontrola końcowa

Przed odbiorem porównaj unią hashy z checkpointów liczbę i sumę rozmiarów
kanonicznych plików. Sprawdź każdy rekord `photometry_files` i
`zip_bundle_assets` względem hashu, rozmiaru oraz ścieżki `<hash[:2]>/<hash>`.
Weryfikuj, że magazyn nie zawiera dodatkowych plików tymczasowych. Odtwarzanie
powinno raportować osobno liczbę rekordów źródłowych i liczbę unikalnych blobów;
te wartości różnią się przez deduplikację.

Smoke test wykonuj z `PHOTOLAB_ARTIFACT_DIR` wskazującym odtworzony katalog i
`DATABASE_URL` wskazującym odtworzoną bazę z wymuszonym trybem read-only.
Załaduj fotometrię przez `load_stored_photometry`, jej oryginał przez
`read_source`, sidecar przez `load_bundle`/`read_source` i obraz przez
`preview_image`. Nie uruchamiaj testu przeciw bazie produkcyjnej ani
demonstracyjnej.


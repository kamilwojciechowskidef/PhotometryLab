# Demonstracja PhotometryLab podczas obrony

## Przygotowanie środowiska

1. Użyj zatwierdzonego commita z gałęzi integracyjnej, Pythona 3.10+ i
   przygotowanego środowiska `.venv`. Przed obroną uruchom pełny test:
   `..\PhotometryLab\.venv\Scripts\python.exe -m pytest -q`.
2. Sprawdź manifest lokalnego bundle modeli i manifest indeksu Fourier-PCA-32
   poleceniami opisanymi w [ML_DEPLOYMENT.md](ML_DEPLOYMENT.md). Wskaż
   `PHOTOLAB_ML_MODEL_DIR`, `PHOTOLAB_ML_RESULTS_DIR`, katalog indeksu oraz
   katalog modelu Fourier na kopii roboczej. Lokalny plik `.env` musi zawierać
   `DATABASE_URL` do demonstracyjnej bazy; nie pokazuj go na ekranie i nie dodawaj
   do Git. Nie przenoś artefaktów do repozytorium.
3. Przetestuj połączenie z lokalnym PostgreSQL i odczyt wymaganych rekordów
   reprezentantów w trybie read-only. Nie uruchamiaj migracji ani importów na
   czas demonstracji. Bez bazy działają analiza wgranych plików, diagnostyka,
   porównanie lokalnych plików i zapisane modele; wyszukiwanie katalogowe i
   odczyt reprezentantów wymagają bazy. Fourier-PCA wymaga ponadto indeksu i
   zgodnego modelu. Pierwsze zapytania pełnego katalogu (producentów i
   liczebności) mogą potrwać kilkanaście sekund; otwórz aplikację przed obroną,
   sprawdź potrzebne sekcje i zostaw ją uruchomioną.
4. Uruchom aplikację z katalogu projektu:

   ```powershell
   $env:PHOTOLAB_ML_MODEL_DIR = 'benchmark/ml-model-bundle-final-20261212'
   $env:PHOTOLAB_ML_RESULTS_DIR = 'benchmark/ml-scoring-final2-20261212'
   ..\PhotometryLab\.venv\Scripts\python.exe -m streamlit run app.py
   ```

   Ustaw ścieżki do katalogu i modelu Fourier w sekcji rankingu, jeżeli
   demonstrujesz wyszukiwanie w zamrożonym indeksie. Używaj zweryfikowanych
   przykładów IES/LDT bez danych nieprzeznaczonych do prezentacji.

## Zalecana ścieżka prezentacji

1. Wgraj po jednym obsługiwanym pliku IES i LDT. Pokaż raport jakości oraz
   ograniczenia parsera widoczne dla konkretnego pliku.
2. Otwórz diagnostykę pojedynczej oprawy, następnie porównaj dwa rozsyły,
   wykresy i eksport rankingu CSV.
3. Uruchom klasyczne wyszukiwanie katalogowe. Następnie wybierz
   `Fourier-PCA-32 (experimental)` i pokaż pulę kandydatów oraz dokładny ranking.
4. Otwórz sekcję ML: klaster ma ID 0–7, a wynik Isolation Forest opisuje
   nietypowość statystyczną. Nie przedstawiaj progu syntetycznego jako wykrycia
   błędu jakości. Pokaż oddzielną kolumnę jakości i eksport CSV.
5. Jeśli model, indeks lub baza są niedostępne, pokaż komunikat diagnostyczny
   i wróć do działającej analizy lokalnych plików. Nie naprawiaj ani nie
   przebudowuj artefaktów podczas obrony.

## Ochrona ocen eksperckich

- Surowe oceny indywidualne i dane par pozostają w lokalnym,
  nieśledzonym katalogu `benchmark/ml_expert_v1/`. Nie dodawaj go do Git,
  manifestów publicznych, slajdów, zrzutów ekranu ani kopii demo.
- Na obronę wykorzystuj wyłącznie zagregowane i zatwierdzone wyniki
  z `docs/ML_FINAL_RESULTS.md` oraz `docs/ml_final_materials/`. Nie otwieraj
  `review_app.py` ani surowych CSV ocen podczas udostępniania ekranu.
- Ogranicz dostęp do lokalnych ocen do upoważnionej osoby. Kopię bezpieczeństwa
  ocen przechowuj osobno na zaszyfrowanym nośniku lub w zatwierdzonym,
  kontrolowanym miejscu; nie dołączaj jej do kopii aplikacji demonstracyjnej.
- Wyłącz powiadomienia i zamknij terminale lub okna pokazujące konfigurację,
  ścieżki prywatne, ciągi połączeń albo dane producentów, których nie chcesz
  ujawniać.

## Zakres i ograniczenia

PhotometryLab jest lokalnym prototypem badawczym. Nie potwierdza równoważności
opraw ani nie zatwierdza zamienników. Brak bazy ogranicza operacje katalogowe,
a brak lub niezgodność zapisanych artefaktów wyłącza odpowiadającą im metodę;
aplikacja nie trenuje modeli podczas uruchomienia. Wyniki badań, populacje i
ograniczenia są opisane w [ML_FINAL_RESULTS.md](ML_FINAL_RESULTS.md).

# Demonstracja PhotometryLab podczas obrony

## Przygotowanie środowiska

1. Użyj zatwierdzonego commita z gałęzi integracyjnej. **Demonstracja z
   zapisanymi modelami wymaga Pythona 3.12.x** (modele trenowano na 3.12.16;
   loader dopuszcza tę samą wersję major.minor), NumPy **2.5.5** i
   scikit-learn **1.9.1**. Pozostałe wersje zgodne ze sprawdzonym środowiskiem
   to Streamlit 1.68.0, pandas 2.3.3, Plotly 6.9.0, psycopg 3.3.9 i Pillow
   12.3.0. Sam interfejs bez bundle ML ma szersze minimum Python 3.10, ale
   nie jest ono wystarczające dla zatwierdzonych modeli.
2. Z katalogu głównego repozytorium utwórz i przygotuj środowisko:

   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt `
     numpy==2.5.5 scikit-learn==1.9.1 streamlit==1.68.0 `
     pandas==2.3.3 plotly==6.9.0 "psycopg[binary]==3.3.9" Pillow==12.3.0
   .venv\Scripts\python.exe -m pytest -q
   ```

   Wersje modeli pochodzą z `photolab/model_manifests/clustering.json` i
   `anomaly.json`; pozostałe przypięte wersje odpowiadają środowisku odbioru.
   Przed obroną uruchom pełny test.
3. Sprawdź manifest lokalnego bundle modeli i manifest indeksu Fourier-PCA-32
   poleceniami opisanymi w [ML_DEPLOYMENT.md](ML_DEPLOYMENT.md). Wskaż
   `PHOTOLAB_ML_MODEL_DIR`, `PHOTOLAB_ML_RESULTS_DIR`, katalog indeksu oraz
   katalog modelu Fourier na kopii roboczej. Lokalny plik `.env` musi zawierać
   `DATABASE_URL` do demonstracyjnej bazy; nie pokazuj go na ekranie i nie dodawaj
   do Git. Nie przenoś artefaktów do repozytorium.
4. Katalog producentow na bazie bez tabeli `manufacturer_search_values` wykonuje kosztowny pelny skan; zmierzony odczyt trwal okolo 17 s. Otworz te sekcje wczesniej, jesli jest potrzebna. Tabela przyspieszajaca zostala zmierzona na izolowanej bazie, ale nie jest wdrozona na bazie demonstracyjnej. Nie uruchamiaj migracji podczas przygotowania ani obrony; wymaga osobnej zgody i okna serwisowego.
5. Przetestuj połączenie z lokalnym PostgreSQL i odczyt wymaganych rekordów
   reprezentantów w trybie read-only. Nie uruchamiaj migracji ani importów na
   czas demonstracji. Bez bazy działają analiza wgranych plików, diagnostyka,
   porównanie lokalnych plików i zapisane modele; wyszukiwanie katalogowe i
   odczyt reprezentantów wymagają bazy. Fourier-PCA wymaga ponadto indeksu i
   zgodnego modelu. Pierwsze zapytania pełnego katalogu (producentów i
   liczebności) mogą potrwać kilkanaście sekund; otwórz aplikację przed obroną,
   sprawdź potrzebne sekcje i zostaw ją uruchomioną.
6. Uruchom aplikację z katalogu projektu:

   ```powershell
   $env:PHOTOLAB_ML_MODEL_DIR = 'benchmark/ml-model-bundle-final-20261212'
   $env:PHOTOLAB_ML_RESULTS_DIR = 'benchmark/ml-scoring-final2-20261212'
   .venv\Scripts\python.exe -m streamlit run app.py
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

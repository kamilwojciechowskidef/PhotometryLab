# Prezentacja wyników ML — etap 3C.1

28 grudnia 2026. Zintegrowano adapter `photolab/ml_presentation.py`
z `app.py::_render_ml_tab`. Tabela ekranowa rozdziela Cluster ID, Anomaly score,
Model threshold, Threshold interpretation i Data quality status. Dodatkowy
wykres słupkowy porównuje wynik z progiem odczytanym z zapisanego manifestu
Isolation Forest (`configuration.selected_tune_threshold`). Krótkie angielskie
podpisy wyjaśniają znaczenie etykiet, wyników i niezależnej kontroli jakości.

`score_status()` jawnie obsługuje brak, NaN, dodatnią i ujemną nieskończoność.
Nieprawidłowy wynik daje `Score unavailable`, nieprawidłowy próg przy poprawnym
wyniku daje `Model threshold unavailable`. Dokładna równość daje
`At model threshold`, bez tolerancji zmieniającej interpretację sąsiednich
wartości zmiennoprzecinkowych. Wykres pomija nieporównywalne wyniki i nie
rysuje brakującego lub nieskończonego progu. Brak progu nie zastępuje go zerem.

Tabela prezentacyjna jest kopią dotychczasowych danych. CSV zachowuje nazwy,
kolejność kolumn, wartości, separator i kodowanie. Kod inferencji, modele,
algorytmy, PCA i reprezentanci pozostają bez zmian. Nie wykonywano zmian bazy
ani zabezpieczeń; nie aktywowano Funnel. Etap 3C.2 nierozpoczęty.

## Weryfikacja

- Wyjściowe testy ML UI i AppTest: **6 passed**.
- Testy zakresu po zmianach: **44 passed** (adapter, UI, AppTest i smoke aplikacji).
- Pełne `.venv\Scripts\python.exe -m pytest -q`: **513 passed, 8 skipped**, 17,81 s.
- `docker build -t photometrylab:stage3c1 .`: PASS.
- `scripts/smoke_ml_presentation.py` w obrazie Docker: PASS. Rzeczywisty bundle
  z lokalizacji wskazanej w konfiguracji Docker, syntetyczny plik IES,
  AppTest panelu ML, zgodność tablic predykcji, CSV bajt po bajcie i jeden
  przebieg inferencji mimo ponownego renderowania. Kontener bez sieci;
  odczyty katalogu zastąpiono fixture, bez połączenia z bazą. Ścieżka braku
  reprezentantów nie blokowała wyników. Nie jest to odbiór przeglądarkowy
  ani test produkcyjnego entrypointu, galerii czy publicznego dostępu.

Bind mounty Windows zawieszały uruchomienie kontenera przed startem testu;
przerwano te próby. Udany test użył kopii skryptu i modeli (`docker cp`)
w osobnym tymczasowym kontenerze, bez modyfikacji plików źródłowych.
Kontener testowy usunięto; konfiguracja działających usług bez zmian.

# Spójność wizualna — ukierunkowany audyt 3E.1

28 grudnia 2026. Baseline **2653732**, gałąź `perf/final-optimization`.
**Audyt zakończony: 8/8 konfiguracji, 9 ustaleń — 0 P1, 6 P2, 3 P3.**
To lista propozycji do oceny przed 3E.2, nie wykonana implementacja.

## Zakres i dowody

Izolowany Docker na `127.0.0.1:8502`, normalny
`ENTRYPOINT [python, deploy/entrypoint.py]`, istniejące modele/artefakty
zamontowane RO i potwierdzona transakcja bazy RO. Bajty `app.py` zgodne
z bieżącym kodem. Prywatny bootstrap przygotował wyłącznie zwykły zestaw
wybranych rekordów, przez istniejące `add_to_comparison`; nie podmieniał
wyników, cache ani algorytmów.

Playwright / Edge **159.0.4402.78**, istniejący sterownik sesji z 3A–3D:
1 i 4 rzeczywiste oprawy × 1280 i 1920 px × jasny i ciemny motyw,
viewport wysokości 1000 px. Obejrzano sekcje 1–5, lokalne szczegóły/wykresy,
tabele, ML, reprezentantów oraz górne i dolne kontrolki sidebaru.
Wyszukiwanie katalogowe pozostawiono w `Not searched`; nie wykonywano
nowych wyszukiwań indeksowych, historycznego PCA ani benchmarków.
Nie powtarzano regresji naukowej ani pełnego pytest.

Zapisano **309 prywatnych screenshotów** oraz geometrię, nagłówki i style
wykresów. Wszystkie linki poniżej wskazują pliki lokalne w ignorowanym
`deploy/private`; obrazy i dane producentów nie trafiają do Git.
Nie było pageerror, błędów konsoli ani wyjątków Streamlit w macierzy.

Priorytety: **P1** — blokada użycia; **P2** — istotna czytelność lub
jednoznaczność informacji; **P3** — porządek wizualny/terminologiczny.

## 1. P2 — legenda score nakłada się na długie etykiety

- **Lokalizacja i screenshot:** sekcja 5, cztery oprawy, 1280 px, oba motywy:
  [ciemny](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-dark-chart15.png),
  [jasny](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-light-chart15.png).
- **Problem:** obrócone nazwy plików przechodzą przez legendę; legenda zasłania
  fragmenty etykiet. W figurze wysokości 300 px obszar danych ma tylko 64 px
  wysokości. Przy 1920 px problem nie występuje w tej próbce.
- **Minimalna propozycja:** krótkie, jednoznaczne etykiety osi, pełna nazwa
  w hover; osobne miejsce na legendę nad obszarem danych lub odpowiedni margines.
- **Pliki/funkcje:** `photolab/ml_presentation.py::score_figure`;
  ewentualnie wyłącznie przygotowanie etykiet widoku w `app.py::_render_ml_tab`.
- **Ryzyko:** niskie dla obliczeń, średnie dla identyfikacji przy skracaniu nazw.
  Zachować unikalność opraw, wartości, kolejność i CSV; sprawdzić oba motywy.

## 2. P2 — nazwy wypychają metryki lokalnego rankingu poza widok tabeli

- **Lokalizacja i screenshot:** 4.1, cztery oprawy, 1280 px:
  [widok wąski](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-dark-comparison.png),
  [kontrola przy 1920 px](../deploy/private/stage3e1-stage3e1-audit-n4-w1920-light-comparison.png).
- **Problem:** długie nazwy plików i producentów zajmują niemal całą szerokość;
  cosine, RMSE i rotacja wymagają przewijania poziomego. Dane są dostępne,
  ale porównanie kilku kandydatów nie jest wygodne bez dodatkowego ruchu.
- **Minimalna propozycja:** ograniczyć szerokości kolumn tekstowych przez
  `column_config`, zostawiając miejsce na trzy metryki i dostęp do pełnych nazw.
- **Pliki/funkcje:** `app.py::_render_ranking_tab`, lokalne `st.dataframe`.
- **Ryzyko:** niskie przy konfiguracji samego widoku. Nie zmieniać danych,
  precyzji, kolejności rankingu ani układu eksportu CSV.

## 3. P2 — etykieta selektora nie ujawnia roli referencji w sekcji 4

- **Lokalizacja i screenshot:** sekcja 2, selektor
  `Selected luminaire for sections 2 and 3`:
  [selektor](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-dark-quality.png),
  [referencja w porównaniu](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-dark-comparison.png).
- **Problem:** ta sama wybrana oprawa steruje referencją porównania i wyszukiwania,
  lecz etykieta wymienia wyłącznie sekcje 2 i 3. Może to sugerować niezależny
  wybór referencji w 4.1/4.2.
- **Minimalna propozycja:** etykieta w rodzaju `Selected luminaire / comparison reference`
  i krótka informacja o użyciu w sekcjach 2–4.
- **Pliki/funkcje:** `app.py`, blok `tquality` tworzący selektor `ref_file`;
  spójność podpisu w `_render_ranking_tab`.
- **Ryzyko:** niskie; zachować klucz `ref_file`, wartości opcji i bieżący wybór.
  Dostosować jedynie testy wyszukujące kontrolkę po etykiecie.

## 4. P2 — długa strona nie ma skrótów do głównych sekcji

- **Lokalizacja i screenshot:** instrukcja na początku strony i sekcje 3–5:
  [instrukcja](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-light-top.png),
  [sekcja ML](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-light-ml.png).
- **Problem:** lista pięciu kroków nie zawiera linków. Przy otwartym katalogu
  i ML strona ma około 11,7–13,3 tys. px wysokości. W wariancie 4/1280 nagłówki
  3, 4 i 5 są odpowiednio przy około 3609, 8047 i 9266 px w zapisanym widoku;
  przechodzenie między nimi wymaga długiego przewijania.
- **Minimalna propozycja:** zamienić istniejące pięć pozycji instrukcji na
  odnośniki do kotwic aktualnych nagłówków, bez dodawania routingu lub stanu.
- **Pliki/funkcje:** `app.py`, początkowy blok `How to use this page` i kotwice
  nagłówków 1–5.
- **Ryzyko:** niskie; sprawdzić przewijanie, fokus i trwałość kotwic po rerunach.
  Nie usuwać objaśnień fizycznych ani domyślnie dostępnych funkcji.

## 5. P2 — instrukcja zapisu w read-only demo jest myląca

- **Lokalizacja i screenshot:** `Local PostgreSQL catalogue` pomiędzy jakością
  a diagnostyką:
  [blok katalogu](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-light-catalogue-management.png).
- **Problem:** UI informuje `Upload at least one IES or LDT file to save it to the local catalogue`,
  chociaż w demo zapis nie jest oferowany. Techniczny nagłówek o zapisie bazy
  pod raportem jakości dodatkowo miesza zakres z katalogiem w sekcji 1.
- **Minimalna propozycja:** w demo zastąpić instrukcję zapisu jasnym statusem
  read-only i podpisać dostępne operacje archiwum zgodnie z ich zakresem.
- **Pliki/funkcje:** `app.py`, blok `with tquality` od `Local PostgreSQL catalogue`
  i jego komunikaty zależne od `DEMO_MODE`.
- **Ryzyko:** niskie przy zmianie tekstów/warunków prezentacji. Nie udostępniać
  zapisu, nie zmieniać uprawnień, funkcji archiwum ani zachowania importu.

## 6. P2 — punkt i znacznik klastra 7 mają słaby kontrast w ciemnym motywie

- **Lokalizacja i screenshot:** PCA, cztery oprawy, ciemny motyw:
  [1280 px](../deploy/private/stage3e1-stage3e1-audit-n4-w1280-dark-chart14.png).
- **Problem:** `#555555` przy opacity 0,9 słabo odcina się od tła `#171614`.
  Szacunkowy kontrast wypełnienia po złożeniu wynosi około 2,2:1. Mały punkt
  i szary symbol legendy są znacznie mniej wyraźne niż pozostałe klastry.
  To pomiar konkretnego widoku, nie pełny audyt zgodności z normą dostępności.
- **Minimalna propozycja:** jaśniejszy neutralny kolor klastra 7, sprawdzony
  w obu motywach przy tej samej opacity, bez zmiany przypisania kolorów do ID.
- **Pliki/funkcje:** `photolab/ml_presentation.py::CLUSTER_COLORS`, `pca_figure`.
- **Ryzyko:** niskie dla danych; sprawdzić legendę oraz stałe mapowanie 0–7
  przy podzbiorach i zmianie kolejności. Nie zmieniać współrzędnych ani selekcji.

## 7. P3 — niespójny opis brakujących wartości w diagnostyce

- **Lokalizacja i screenshot:** sekcja 3, FWHM i tabela odległości:
  [FWHM](../deploy/private/stage3e1-stage3e1-audit-n4-w1920-light-table2.png),
  [odległości](../deploy/private/stage3e1-stage3e1-audit-n4-w1920-light-table3.png),
  [podpis pod tabelą](../deploy/private/stage3e1-stage3e1-audit-n4-w1920-light-comparison.png).
- **Problem:** komórki pokazują dosłowne `None`, a podpis mówi o pustych
  komórkach jako oznaczeniu niedostępnych danych. Jest to niespójność prezentacji,
  nie wykryty błąd wyznaczania FWHM lub szerokości.
- **Minimalna propozycja:** jeden jawnie opisany znacznik niedostępności
  w tabelach widokowych, np. `—`, lub rzeczywiście puste komórki.
- **Pliki/funkcje:** `photolab/diagnostics_ui.py::_display_table`, `render_diagnostics`.
- **Ryzyko:** niskie wyłącznie w kopii prezentacyjnej. Zachować rzeczywiste
  braki, precyzję i CSV; nigdy nie zastępować ich zerem ani estymacją.

## 8. P3 — polskie archiwum w angielskiej sekcji ML

- **Lokalizacja i screenshot:** koniec sekcji 5:
  [rozwinięte archiwum](../deploy/private/stage3e1-details-archive-expanded.png).
- **Problem:** nagłówek `Archiwum eksperymentalne — historyczne PCA`, opis
  ograniczeń i przycisk wyszukiwania pozostają po polsku, podczas gdy reszta
  widocznej sekcji jest po angielsku.
- **Minimalna propozycja:** angielskie odpowiedniki wszystkich widocznych
  tekstów tego bloku, z zachowaniem informacji o historycznym charakterze artefaktu.
- **Pliki/funkcje:** `app.py::_render_ml_tab`, końcowy expander archiwum PCA.
- **Ryzyko:** niskie; tłumaczyć wyłącznie etykiety, opisy i komunikaty UI,
  bez zmiany artefaktu, warunku uruchamiania lub metody wyszukiwania.

## 9. P3 — zagnieżdżone tytuły lokalnego porównania mają ten sam poziom

- **Lokalizacja i screenshot:** 4.1:
  [nagłówki](../deploy/private/stage3e1-stage3e1-audit-n4-w1920-light-comparison.png).
- **Problem:** `4.1 Local comparison` i podrzędne `Most similar distributions`
  są oba H3, 28 px, weight 600, tak samo jak równorzędne `4.2`. Nie oddaje to
  relacji sekcja–wyniki. Główna numeracja 1–5 jest prawidłowa.
- **Minimalna propozycja:** obniżyć tylko podrzędny tytuł wyników do H4 lub
  etykiety grupy, pozostawiając 4.1/4.2 jako jednakowe nagłówki sekcji.
- **Pliki/funkcje:** `app.py::_render_ranking_tab`, `Most similar distributions`.
- **Ryzyko:** niskie; sprawdzić strukturę DOM i testy wyszukujące nagłówki.
  Nie zmieniać liczby sekcji, tabel ani przebiegu obliczeń.

## Elementy bez zgłoszenia i zakończenie

W badanej próbce nie stwierdzono nachodzenia kontrolek sidebaru lub rozlewania
tekstu poza jego szerokość. Długie nazwy mieszczą się przez zawijanie;
dolne kontrolki są osiągalne przewijaniem. Podstawowe przyciski i ich odstępy
są spójne; eksporty lokalny/katalogowy mają rozróżnialne nazwy. Nie zgłaszam
samej obecności przewijania tabel, zwiniętych szczegółów ani ostrzeżeń fizycznych
jako usterek. Jednostki sprawdzano wizualnie, bez ponownej walidacji obliczeń.

Prywatny indeks: `deploy/private/stage3e1-evidence.json` (309 PNG z SHA-256).
Geometria i style: `stage3a-visual-stage3e1-audit.json`,
`stage3a-visual-stage3e1-sidebar.json`, `stage3e1-details.json`.
Stan środowiska: `stage3e1-inspect.json`, `stage3e1-code-ro-check.json`,
`stage3e1-backend-check.json`, `stage3e1-cleanup.json`.

Kod aplikacji, CSS, modele, metody, indeksy, cache, baza, zabezpieczenia
i zależności pozostają bez zmian. Commit zawiera tylko niniejszy raport.
Kontener i sieć testowe usunięto; 8502 zwolniony. Istniejące app/Caddy są
**healthy**, z niezmienionymi ID i czasami startu podczas sprzątania.
Funnel: **No serve config**. Bez merge do `main`.
**Implementacja 3E.2 nierozpoczęta.**

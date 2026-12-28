# Spójność interfejsu — implementacja i odbiór 3E.2

28 grudnia 2026. Baseline **b0513b4**, gałąź `perf/final-optimization`.
**PASS lokalny: wszystkie 9 zatwierdzonych ustaleń.** Zakres wyłącznie z
[audytu 3E.1](UI_CONSISTENCY_STAGE3E1_2026-12-28.md); bez nowych funkcji,
globalnego CSS, zmian obliczeń, zależności ani konfiguracji działających usług.

## Potwierdzenie dziewięciu poprawek

Linki „przed” i „po” wskazują prywatne screenshoty w ignorowanym
`deploy/private`. Obrazy, eksporty i dane producentów nie trafiają do Git.

1. **Score — PASS.** `photolab/ml_presentation.py::score_figure`:
   oś używa jednoznacznych `L1…Ln`, zgodnych z nową kolumną widokową
   `Luminaire ID` w tabeli ML; hover zawiera pełną nazwę pliku i score.
   Legenda jest nad obszarem danych, poziome etykiety poniżej.
   Zmierzona wysokość obszaru danych **203 px** we wszystkich 10 widokach
   odbioru celowanego, wobec 64 px w problematycznym widoku audytu.
   Geometria potwierdza brak przecięcia etykiet z legendą.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-score.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-score.png) ·
   [hover](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-score-hover.png).

2. **Lokalna tabela rankingu — PASS.** `app.py::_render_ranking_tab`:
   `column_config` ogranicza kolumny tekstowe, a krótsze nagłówki
   `Cosine`, `RMSE` zachowują objaśnienia. Wszystkie trzy metryki, w tym
   rotacja, są widoczne przy 1280 px. Pełne nazwy pozostają w selektorze
   i nowym podpisie wybranego kandydata, a także w niezmienionym CSV.
   Sprawdzono także 1550 px z długimi nazwami producentów, produktów i plików.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-comparison.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-comparison.png) ·
   [1550 px](../deploy/private/stage3e2-stage3e2-current-stress-w1550-light-comparison.png).

3. **Referencja — PASS.** Etykieta `Selected luminaire / comparison reference`
   i pomoc wskazują użycie w sekcjach 2–4. Klucz `ref_file`, opcje i wybór
   pozostały zachowane. AppTest oraz przeglądarka potwierdziły utrzymanie
   wyboru po rerunach i interakcjach katalogowych.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-quality.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-quality.png).

4. **Odnośniki do sekcji — PASS.** Pięć istniejących pozycji instrukcji
   prowadzi do istniejących kotwic nagłówków 1–5. Bez routingu, JavaScript
   i dodatkowego stanu. **15/15 przejść**: przed rerunami, po pełnych rerunach
   oraz po rerunach fragmentów. Nagłówki trafiały do viewportu; żadne przejście
   nie wysłało rerunu i nie zmieniło żadnego licznika operacji backendu.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-top.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-top.png).

5. **Status demo RO — PASS.** W demo blok `Source archive` jawnie mówi,
   że katalog jest read-only i zapis plików jest niedostępny. Zniknęła
   instrukcja sugerująca możliwość zapisu. Wariant operatorski zachowuje
   dotychczasowe instrukcje i warunki przycisku; sprawdzony przez AppTest.
   Nie zmieniano uprawnień, trybu pracy ani funkcji zapisu.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-read-only.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-read-only.png).

6. **Klaster 7 — PASS.** Jedyna zmiana palety: `#555555` → `#888888`.
   Pomiar względem rzeczywistego tła wykresu, po uwzględnieniu opacity **0,9**:
   **3,037:1** na białym tle i **4,369:1** na `rgb(23,22,20)`.
   Wynik taki sam przy 1280 i 1920 px. Pozostałe siedem kolorów bez zmian;
   współrzędne, ID, hover i przypisania klastrów identyczne.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-pca.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-pca.png) ·
   [ciemny](../deploy/private/stage3e2-stage3e2-current-4-w1280-dark-pca.png).

7. **Braki diagnostyczne — PASS.** `diagnostics_ui::_display_table` formatuje
   oddzielną kopię widokową i pokazuje `—`. Podpis wyjaśnia brak danych,
   odróżniając go od zera. Zachowano źródłowe wartości, typy i pełną precyzję
   CSV. Potwierdzono w rzeczywistych tabelach Arrow/DOM i teście niezmienności
   źródła oraz eksportu.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-table2.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-table2.png).

8. **Archiwum PCA — PASS.** `app.py::_render_ml_tab`: angielski nagłówek,
   opis ograniczeń, przycisk, opis RMSE, komunikat braku fotometrii i błędu
   indeksu. Klucz `offline_ml_search` i wykonanie wyszukiwania bez zmian.
   Rozwinięcie archiwum nie uruchamia wyszukiwania; kosztownej akcji nie klikano.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-archive.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-archive.png).

9. **Hierarchia rankingu — PASS.** `Most similar distributions` używa H4
   pod H3 `4.1 Local comparison`, zamiast równorzędnego H3. Potwierdzono
   poziom w DOM i AppTest.
   [Przed](../deploy/private/stage3e2-stage3e2-baseline-4-w1280-light-comparison.png) ·
   [po](../deploy/private/stage3e2-stage3e2-current-4-w1280-light-comparison.png).

## Środowisko i macierz odbioru

Izolowany Docker `photolab-stage3e2`, wyłącznie `127.0.0.1:8502`, normalny
`ENTRYPOINT [python, deploy/entrypoint.py]`, rzeczywiste modele, indeksy,
artefakty i źródła RO. Potwierdzono `transaction_read_only=on`, RO filesystem
i mounty oraz zgodność uruchomionego `app.py` z bieżącym plikiem.
Obraz baseline zweryfikowano hashami znormalizowanych źródeł względem
`b0513b4`; moduły obliczeniowe pozostały identyczne.

Istniejące sterowniki Playwright/Edge **159.0.4402.78** z 3A–3E.1:

| Zestaw | Szerokości | Motywy | Wynik |
|---|---|---|---|
| 1 rzeczywista oprawa | 1280, 1920 px | jasny, ciemny | 4/4 PASS |
| 4 rzeczywiste oprawy | 1280, 1920 px | jasny, ciemny | 4/4 PASS |
| 4 syntetyczne pliki o tej samej długiej nazwie wejściowej | 1550 px | jasny, ciemny | 2/2 PASS |

Powtórka 3E.1 obejmuje wszystkie główne sekcje, tabele, wykresy,
reprezentantów i sidebar: **300 screenshotów**, dodatkowo **8** dolnego
zakresu sidebaru. Oddzielny odbiór celowany zapisuje pary przed/po,
hover, geometrię score i kontrast. Dane syntetyczne służą wyłącznie kontroli
interfejsu; zwykły import rozróżnia kolidujące nazwy. Test jednostkowy
sprawdza też cztery dokładnie identyczne nazwy w adapterze score.

## Niezmienność danych i kosztów

- **17/17 CSV identycznych bajt po bajcie** między baseline i aktualną
  aplikacją: jakość, krzywe diagnostyczne, FWHM, diagnostyka dystansu, ML
  oraz lokalny ranking, zależnie od liczby opraw.
- Porównano tablice danych wszystkich widocznych wykresów: **16 / 24 / 25**
  figur odpowiednio dla 1 / 4 / zestawu długich nazw. Identyczne wartości,
  współrzędne PC1/PC2, liczby punktów, przypisania, score i próg, krzywe,
  mapy różnic i reprezentanci. Dla score porównanie normalizuje wyłącznie
  zamianę etykiety osi z pełnej nazwy na ID; pełna nazwa pozostaje w hover.
  Metryki, rotacje i kolejność lokalnego rankingu oraz CSV bez zmian.
- Prywatna instrumentacja tylko obserwuje istniejące funkcje i odczyty;
  przygotowuje zwykły wybór rekordów, bez podmiany wyników lub cache.
  Nawigacja, kandydat, dystans, przekrój, skala, powiększenie reprezentanta,
  motyw i szerokość: **0 dodatkowych wyszukiwań, rankingów lokalnych,
  inferencji, odczytów fotometrii/źródeł/modeli/indeksów**. Ponowne renderowanie
  korzystało z cache PCA i score. Zmieniono tylko wersje kluczy cache tych
  dwóch figur, aby wcześniejszy widok nie przetrwał aktualizacji prezentacji.
- Katalog przy aktywnych ML i rankingu: producent, strony 2/1 i wybór rekordu
  zachowują fragmenty i wyniki. Zwykłe zapytania SQL obsługujące otwarcie,
  filtrowanie i stronicowanie katalogu nadal występują; nie są ponownym
  rankingiem. Referencja i oba CSV pozostały identyczne.
- Dwie niezależne sesje (4 i 1 oprawa) zachowują osobny wybór, aktywację ML
  i dostępność lokalnego rankingu. Początkowe odczyty i predykcje nowej sesji
  są oczekiwane i osobno zapisane, nie przypisano ich nawigacji.
- Funkcje 3A–3D objęte istniejącymi testami, powtórką wykresów i interakcjami.
  Nowych wyszukiwań indeksowych, historycznego PCA ani benchmarku katalogowego
  nie wykonywano. Nie powtarzano pełnej regresji naukowej 3D.

## Testy i dowody

- Testy zakresu: **81 passed**, 26,95 s — `test_ml_presentation`,
  `test_ml_app_integration`, `test_ranking_ui`, `test_diagnostic_presentation`,
  `test_app_smoke`. AppTest obejmuje 1/2/4 oprawy, stany wyszukiwania,
  zmianę referencji, brak progu/predykcji oraz zachowanie cache i CSV.
- Pełny `.venv/Scripts/python.exe -m pytest -q`: **545 passed, 8 skipped**,
  33,87 s. Pominięto testy jednorazowej bazy PostgreSQL wymagające
  `PHOTOLAB_TEST_DATABASE_URL`; rzeczywistej bazy RO nie używano do DDL.
- Brak błędów JavaScript/konsoli, delta path, wyjątków Streamlit,
  błędów backendu i utraty stanu w zakończonych przebiegach.
- Prywatne pliki wynikowe: `stage3a-visual-stage3e2-{baseline,current,visual,sidebar}.json`,
  `stage3a-visual-stage3e2-states-final.json`, `stage3e2-evidence.json`
  (pary 9 ustaleń, SHA-256 obrazów i CSV), `stage3e2-baseline-code.json`,
  `stage3e2-code-ro-check.json`, `stage3e2-backend-check.json`.

## Zakończenie

Usunięto kontener i sieć `photolab-stage3e2`; potwierdzono brak pozostałości
projektu. Dotychczasowe app/Caddy **healthy**, te same kontenery i czasy
uruchomienia. Funnel wyłączony (`No serve config`). Brak wdrożenia do
działających usług i brak merge do `main`. Etapu 4A nie rozpoczęto.

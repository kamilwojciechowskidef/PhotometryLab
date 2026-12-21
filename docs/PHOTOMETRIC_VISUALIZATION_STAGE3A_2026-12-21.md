# Wizualizacje fotometryczne — etap 3A, 21 grudnia 2026

**PASS** na przebudowanym obrazie Docker, `127.0.0.1:8501`.
Punkt odniesienia: `48e759e237dbf2d5b4300dc3057439f36dc7ca36`.

## Zmiana

`app.py::_render_diagnostics_tab` wywołuje `render_diagnostics` z sesyjnym
cache zależnym od fotometrii. W `photolab/diagnostics_ui.py` wykresy tworzą
`polar_figure`, `distribution_figures`, `measurement_coverage_figure`,
`beam_cone_figure` i `beam_figure`. Mała wysokość ograniczała średnicę koła mimo
rozciągania kontenera. Stałe ciemne kolory utrudniały używanie jasnego motywu;
etykieta promienia kolidowała z 180°.

Dodano adapter prezentacji wyłącznie w diagnostyce pojedynczej oprawy:

- Wyśrodkowany wykres polarny 760 × 650 px; średnica koła **377 → 494 px
  (+31%)**, bez szerokiego pustego tła wewnątrz wykresu.
- Większe czcionki, uporządkowane marginesy, legenda poniżej koła i oznaczenia
  `C0° / C180°`, `C90° / C270°`. Zachowano grupy i dwie pozycje legendy.
- Spójne kolory niebieski/pomarańczowy, przezroczyste tło polarne i motyw
  Streamlit reagujący również na zmianę jasnego/ciemnego motywu w sesji.
- Zachowana powierzchnia kreślenia wykresów kartezjańskich: jej zmiana
  wpływała na niewielkie automatyczne rozszerzenie osi przez Plotly.
- Stylowanie przy budowie buforowanego widoku, z wersją prezentacji w kluczu.
  Bez dodatkowych odczytów i obliczeń fotometrycznych.

Surowe generatory współdzielone z porównaniem pozostają bez zmian. Nie zmieniono
`app.py`, fragmentów katalogu, ML, reprezentantów klastrów, rankingu ani nawigacji.

## Rzeczywisty odbiór

Playwright/Chromium: syntetyczne IES/LDT, **1, 2 i 4 oprawy × szerokości
1280, 1550 i 1920 px × jasny/ciemny motyw**. Po sześć wykresów diagnostycznych
w wariancie. Test prezentacji nie rozszerza deklarowanej obsługi formatów.
ML aktywny; ranking aktywny dla dwóch i czterech opraw (jedna nie tworzy pary).

| Kontrola | Wynik |
|---|---|
| 18 wariantów przed/po, 216 zrzutów pojedynczych wykresów | PASS |
| Próbki śladów, jednostki, kąty, rzeczywiste zakresy osi i skale | Identyczne |
| CSV diagnostyki oraz dostępne CSV ML i rankingu | Identyczne SHA-256 |
| Liczba wykresów, brak obcięcia tytułów/legend i powtórzeń legend | PASS |
| Legenda, zoom/reset kartezjański i polarny, zmiana motywu w sesji | PASS |
| Eksport PNG | PASS, 1520 × 1300 px |
| Błędy przeglądarki / wyjątki Streamlit | 0 / 0 |
| Kontrolki katalogu z aktywnym ML/rankingiem | Tylko fragmenty, 0 komunikatów Plotly |
| AppTest: niezmieniony rerun diagnostyki | 0 ponownych obliczeń i budów wykresów |
| AppTest: zmiana odległości | Tylko tabela odległości i dwa zależne wykresy |
| Pełny pytest przed / po | 475 / 484 zaliczone; po 8 pominiętych |

`tests/test_diagnostic_presentation.py`: trzy skale dla IES/LDT, niezmienność
porównania, zakresy osi i cache. Test prezentacji blokuje SQL i odczyt źródeł.
Polecenie `.venv\Scripts\python.exe -m pytest -q`:
**484 passed, 8 skipped, 15,28 s**.

Prywatne dowody w `deploy/private`, poza Git:
`stage3a-visual-before-complete.json`, `stage3a-visual-after-final.json`,
`stage3a-visual-interactions-accepted.json`, `stage3a-final-verification.json`.
Zrzuty: `stage3a-before-complete-n{1|2|4}-w{1280|1550|1920}-{light|dark}-`
oraz `stage3a-after-final-…`, końcówki `polar.png` i `chart1.png`–`chart5.png`.
Sterowniki: `stage3a_visual.py`, `stage3a_interactions.py`; eksport:
`stage3a-plot-export.png`. Wcześniejsze próby sterownika nie są dowodem odbioru.

Aplikacja i Caddy: healthy. Tymczasowa instancja 8502 usunięta. SHA-256 modułu
w kontenerze odpowiada plikowi lokalnemu. Bez DDL i zmian danych; wdrożenie 009
z etapu 2F pozostaje bez zmian. Funnel: `No serve config`.

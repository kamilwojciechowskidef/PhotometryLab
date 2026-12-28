# Reprezentanci klastrów — etap 3B, 28 grudnia 2026

**PASS**, punkt odniesienia `f3683c2`. Odbiór na przebudowanym Dockerze 8501.

## Zakres

Sekcja `app.py::_render_ml_tab` wcześniej tworzyła osiem pionowych wykresów
wysokości 300 px, z kołem średnicy 120 px. Generator prezentacji przeniesiono
do `photolab/representatives_ui.py`; pobieranie, weryfikacja reprezentantów,
predykcje i pozostałe elementy ML pozostają bez zmian.

- Siatka ośmiu kart: **4 × 2** przy dostępnej szerokości sekcji co najmniej
  1200 px, poniżej **2 × 4**. CSS dostosowuje układ bez rerunu Pythona.
- Wykresy 390 px wysokości; koła **242 px zamiast 120 px**. Spójne kolory,
  style linii, większe czytelne kąty, jasny/ciemny motyw oraz legenda poza kołem.
- Ta sama natywna płaszczyzna wybrana kilka razy nadal ma wszystkie ślady
  numeryczne, ale jedną pozycję legendy i wspólny kolor/styl.
- Stała wysokość nagłówków: ID klastra, producent, model. Długie nazwy mają
  wielokropek i pełną treść w podpowiedzi. Metadane HTML są escapowane.
- Selektor powiększenia: 760 × 650 px, interaktywne legendy, zoom/reset,
  eksport PNG 1520 × 1300 px. Kopia istniejącego wykresu, bez ponownego odczytu.
- Osobny fragment widoku, sesyjny cache LRU do 16 figur, klucz zawiera wersję
  prezentacji, tożsamość modelu i podpis fotometrii. Powiększenie powstaje raz
  dla danego podpisu. Inwalidacja danych w nadrzędnym ML pozostała bez zmian;
  sam widok korzysta z ostatniego zweryfikowanego zestawu.

Podpis wyjaśnia, że są to rzeczywiste zmierzone rozsyły reprezentujące klastry,
a nie centroidy. Zachowano oryginalne cztery najbliższe natywne przekroje,
normalizację wspólnym maksimum, jednostkę `I / shared Imax`, zakresy i orientację
osi. Nie przenoszono orientacji wykresu diagnostycznego 3A na reprezentantów.

## Wyniki odbioru

| Kontrola | Wynik |
|---|---|
| 1280 / 1550 / 1920 px, oba motywy | 2 × 4 / 2 × 4 / 4 × 2 |
| Osiem rzeczywistych reprezentantów, ID 0–7 i ich metadane | Zachowane |
| Wszystkie próbki `r`/`theta`, jednostki, zakresy, kierunek osi przed/po | Identyczne |
| CSV aktywnego rankingu i predykcji ML | Identyczne SHA-256 |
| Powiększanie, legenda, zoom/reset i eksport | PASS |
| Dwie niezależne sesje, katalog we własnych fragmentach | PASS |
| Błędy przeglądarki / wyjątki Streamlit w odbiorze | 0 / 0 |
| 6 zmian widoku w kontenerze z licznikami | 0 SQL, odczytów źródeł/artefaktów i predykcji |
| Ponowny wybór już powiększonego reprezentanta | 0 nowych figur |
| Zmiana szerokości | 0 rerunów i odczytów |
| Pełny pytest przed / po | 484 / 491 zaliczone; po 8 pominiętych |

Liczniki w osobnym Dockerze 8502 instrumentowały rzeczywiste `Cursor.execute`,
ładowanie fotometrii, odczyt źródeł, otwarcia artefaktów i `predict_items`.
Zachowano normalne kontrole entrypointu, rolę read-only i montowania read-only.
Sześć zmian: 0, 7, 3, 0, brak powiększenia, 3; tylko pierwsze trzy budowały
nową powiększoną figurę. Instrumentacja nie weszła do aplikacji ani Git.

Testy `tests/test_representatives_ui.py`: dokładna zgodność z poprzednią formułą
dla IES/LDT, zerowy rozsył, niezmienność małej figury, spójność legend,
brak odczytów/predykcji w AppTest, cache, izolacja sesji i escapowanie metadanych.
`.venv\Scripts\python.exe -m pytest -q`: **491 passed, 8 skipped, 15,50 s**.

Prywatne dowody w `deploy/private`, poza Git:

- `stage3a-visual-stage3b-before-verified.json`: kod wyjściowy `f3683c2` na 8502.
- `stage3a-visual-stage3b-final.json`: końcowe sześć układów na 8501.
- `stage3a-visual-stage3b-interactions-accepted.json`: odbiór interakcji na 8501.
- `stage3a-visual-stage3b-counted-final.json`: liczby wywołań w kontenerze testowym.
- Zrzuty `stage3b-stage3b-before-verified-…-cluster{0..7}.png` oraz
  `stage3b-stage3b-final-…-cluster{0..7}.png`, wymiary/motyw w nazwie;
  końcowe `…-row{0..3}.png` pokazują pełne widoczne wiersze z metadanymi.
- Sterowniki: `stage3b_browser.py`, `stage3b_interactions.py`; wcześniejsze
  próby sterowników i zrzuty całej sekcji poza ekranem nie są dowodem odbioru.

Tymczasową instancję 8502 usunięto. Aplikacja i Caddy healthy. Bez zmian bazy,
modeli, progów, rankingu, metod fotometrycznych i zabezpieczeń. Funnel wyłączony.

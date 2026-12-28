# Comparison and ranking — końcowy odbiór 3D.2

**PASS lokalny**, 28 grudnia 2026. Punkt wyjścia `0db5955`,
baseline `2d027b9`, gałąź `perf/final-optimization`.

## Potwierdzone problemy i minimalne poprawki

1. Pilot przy dwóch oprawach i 1550 px wykazał **4904 px** między nagłówkami
   4.1 i 4.2. Dotychczasowe wykresy i ich szczegółowe kontrolki umieszczono
   w domyślnie zwiniętym `Local comparison plots and details`. Lokalna tabela,
   wybór kandydata, metryki i eksport pozostają widoczne. Obliczenia, klucze
   cache i fragment nie zmieniły się; otwieranie panelu działa po stronie klienta.
2. Po opróżnieniu zestawu i ponownym dodaniu tej samej referencji wracał
   poprzedni eksport katalogowy bez nowego wyszukania. Brak referencji zeruje
   teraz wynik i status katalogu. Ponowne dodanie zaczyna od `Not searched`.
3. Surowy błąd wyszukiwania mógł ujawnić ścieżkę lub dane połączenia w demo.
   Komunikat demo jest teraz ogólny, także w zapisanym stanie wyniku.
   Diagnostyka lokalnego trybu operatorskiego pozostaje bez zmian.

Zmiany aplikacji ograniczono do `_render_ranking_tab`; dodano dwa testy
regresyjne. Nie zmieniano metod, parametrów naukowych, modeli, indeksów,
SQL, bazy, artefaktów, zależności ani mechanizmów uwierzytelniania.

## Środowisko i odbiór wizualny

Izolowany projekt `photolab-stage3d2`, **127.0.0.1:8502**, oryginalny
`ENTRYPOINT [python, deploy/entrypoint.py]`, dotychczasowe kontrole roli demo,
read-only rootfs i montowania RO. Potwierdzono `transaction_read_only = on`.
Rzeczywista baza, LSH, zamrożony indeks Fourier, modele i istniejące artefakty.
Prywatny `sitecustomize` obserwował wywołania i przygotowywał sesyjne zestawy
rzeczywistych rekordów; nie zastępował algorytmów podczas regresji wyszukiwania.

Playwright / Edge **159.0.4402.78**: **18/18 konfiguracji** — 1/2/4 rzeczywiste
oprawy × 1280/1550/1920 px × jasny/ciemny motyw, viewport wysokości 1000 px.
Każdy z trzech kontekstów wykonał LSH i Fourier tylko raz; sześć wariantów
wyglądu korzystało z tych samych wyników. Prywatne screenshoty obejmują 4.1,
4.2, wyniki/eksport katalogowy i rozwinięte wykresy lokalne.

Nagłówki 4.1–4.2 dzieli w końcowej macierzy **253–738 px**. Sprawdzono
dostępność kontrolek, tabel, statusów i odrębnych eksportów oraz zachowanie
szczegółowych wykresów. Przy długich nazwach pozostaje standardowe poziome
przewijanie tabel. Opis LSH wiąże rotację z `Align C rotation`; Fourier
zachowuje stałą pulę 2000 i włączoną rotację również przy odznaczonym ustawieniu
lokalnym. Nie było błędów JavaScript, konsoli, delta path, wyjątków Streamlit
ani utraty stanu w zakończonych próbach.

## Rzeczywista regresja wyszukiwania

Trzy referencje z bazy, reprezentujące różne zmierzone klastry 0, 3 i 7.
Zestawy 2/4 zawierały dodatkowe rzeczywiste oprawy. Jednego oryginału nie było
w archiwum źródeł; korzystano z zapisanej fotometrii bazy, bez odtwarzania plików.
Identyfikatory i nazwy pozostają w prywatnych dowodach.

**6/6 porównań baseline/aktualna: identyczne pełne uporządkowane pule,
surowe cosine/RMSE i rotacje wszystkich kandydatów, pełny posortowany ranking,
50 wyników zwracanych do UI oraz CSV bajt po bajcie.** Obserwowano granice
candidate selection i exact ranking przed ograniczeniem wyników; nie
uruchamiano ponownie algorytmów do zbierania pełnej puli.

| Referencja | Metoda | Kandydaci | Baseline [s] | Aktualna [s] |
|---|---|---:|---:|---:|
| R1 | LSH | 3679 | 2,666 | 1,277 |
| R1 | Fourier-PCA-32 | 2000 | 3,526 | 1,718 |
| R2 | LSH | 6470 | 5,335 | 3,552 |
| R2 | Fourier-PCA-32 | 2000 | 2,675 | 1,603 |
| R3 | LSH | 4523 | 3,369 | 2,492 |
| R3 | Fourier-PCA-32 | 2000 | 2,467 | 1,765 |

Czasy ścienne wywołań wyszukiwania pochodzą z `perf_counter` obserwatora,
obejmującego wybór i dokładne porównanie. Bez czyszczenia cache systemowego;
różnice nie dowodzą przyspieszenia. **To mała próba, nie benchmark p95.**

## Stany, interakcje i regresja

- `Not searched`, `results available`, `outdated`, `no matches` i `unavailable/error`:
  PASS. Zmiany referencji, metody i rotacji nie uruchamiają wyszukiwania;
  nieaktualny wynik i eksport znikają. Jawne ponowienie przywraca wynik.
- Usunięcie wszystkich opraw i ponowne dodanie: PASS; bez przywrócenia starego
  wyniku jako aktualnego. Dodatkowy AppTest obejmuje dokładnie tę samą referencję.
- Awarie i brak wyników wstrzykiwano w pamięci, bez edycji indeksów/artefaktów.
  Dalsze testy stanu odtwarzały już zebrane rzeczywiste wyniki, bez kosztownych
  powtórzeń. Nieudane wyszukiwanie nie blokuje lokalnego porównania. Sztuczna
  prywatna ścieżka i URI z hasłem nie pojawiają się w komunikacie demo.
- Zmiana kandydata, dystansu, przekroju, skali, motywu, szerokości, panelu
  szczegółów i reprezentanta: **0 dodatkowych lokalnych rankingów,
  wyszukiwań katalogowych, inferencji i odczytów fotometrii/modeli**.
  Przy przebiegu fragmentu rankingu pozostaje istniejący SQL odczytu rewizji;
  zapisano go osobno. Czyste zmiany widoku w 18 konfiguracjach: zero pracy backendu.
- Filtry producentów, stronicowanie i zaznaczanie katalogu przy aktywnym ML
  i rankingu: właściwe fragmenty, bez odświeżania niezależnych wykresów i zmian
  eksportów. Dwie sesje: osobne zbiory i stan wyszukania, bez przenikania eksportów.
- Surowe dane wszystkich wykresów lokalnych i 3A–3C, zakresy/orientacja polarów
  oraz CSV lokalny i ML są identyczne z baseline. Sprawdzono także powiększenie
  reprezentanta przy aktywnym rankingu.
- Testy zakresu po poprawkach: **37 passed**.
- Pełny pytest: **540 passed, 8 skipped**, 29,52 s.
- Logi końcowego backendu: zero ERROR/Traceback/delta path.

## Prywatne dowody i zakończenie

W `deploy/private`, poza Git:

- `stage3d2-evidence-summary.json`, `stage3d2-comparison.json` — indeks dowodów
  z SHA-256, porównanie wszystkich pul/metryk/CSV, pomiary czasu i układu.
- `stage3a-visual-stage3d2-{baseline-complete,current-final,states-accepted}.json`
  — zakończone przebiegi; `stage3d2-stage3d2-…-n…` — screenshoty, pobrane CSV,
  pełne surowe rankingi i dane wykresów.
- `stage3d2-observed-searches.json` — wywołania rzeczywiste i kontrolowane;
  `stage3d2-backend.log`, `stage3d2-backend-check.json`, `stage3d2-inspect.json`,
  `stage3d2-readonly.json`, `stage3d2-cleanup.json` — backend, entrypoint, RO i sprzątanie.
- `stage3a-visual-stage3d2-before-verified.json` — pomiar przewijania przed poprawką;
  prywatne sterowniki `stage3d2_*.py` i kontekst obserwatora.

Wczesne próby sterowników wymagały dopasowania do natywnych kontrolek React
Aria. Nie są dowodami PASS; poprawne pierwsze wyszukiwania baseline zachowano
przy dokończeniu próby zamiast uruchamiać je ponownie.

Tymczasowy kontener i sieć usunięto; 8502 zwolniony. Istniejące app/Caddy są
**healthy**, bez restartu lub zmiany konfiguracji przez ten etap. Obrazu nie
wdrażano na 8501. Funnel: **No serve config**. Bez merge do `main`.
**3E nierozpoczęty.**

# Końcowy odbiór Machine Learning — etap 3C.3

**PASS w izolowanym środowisku lokalnym**, 28 grudnia 2026.
Kod: `336c8b9`; baseline przed 3C: `a7c5494`;
gałąź `perf/final-optimization`. Nie wykryto błędu wymagającego poprawki
aplikacji. Commit odbioru zawiera wyłącznie dokumentację.

## Środowisko i zakres

Osobny projekt Docker Compose `photolab-stage3c`, wyłącznie
`127.0.0.1:8502 → 8501`. Aktualna aplikacja i baseline uruchamiane kolejno
z normalnym `deploy/entrypoint.py`, rzeczywistymi modelami i artefaktami,
magazynem źródeł i montowaniami RO. Zachowano kontrole roli demonstracyjnej,
read-only rootfs i ustawienia bezpieczeństwa. Osobno potwierdzono
`transaction_read_only = on` przy regresji rzeczywistych rekordów.

Playwright / Edge **159.0.4402.78**: **18 konfiguracji** dla aktualnego kodu
i tych samych 18 dla baseline: 1/2/4 oprawy × 1280/1550/1920 px × jasny/ciemny
motyw. Wysokość viewportu 1000 px; rzeczywiste wymiary i preferencję motywu
sprawdzano w przeglądarce. Wejścia macierzy to kontrolowane syntetyczne
IES/LDT, a osiem reprezentantów w każdej konfiguracji pochodzi z rzeczywistej
bazy. To odbiór techniczny interfejsu, nie walidacja danych producentów.

## Wyniki

| Kontrola | Dowód / wynik |
|---|---|
| Tabela ML, score, próg, PCA, hover i legendy | 18/18; prywatne screenshoty i próbki Plotly; brak tekstów osi/legend/podpisów ML poza obszarem figury |
| CSV ML i rankingu względem baseline | Bajt po bajcie identyczne we wszystkich konfiguracjach; dla jednej oprawy lokalny ranking zgodnie z kontraktem nie jest dostępny |
| PC1/PC2, liczba punktów, przypisania i score w UI | Identyczne względem baseline, sprawdzone na rzeczywiście wyrenderowanych danych |
| Rzeczywista inferencja | 8 rekordów bazy + 4 wejścia syntetyczne: identyczne pełne embeddingi, etykiety, score i hash CSV |
| Próg z artefaktu | Dokładnie `0.35607520086355404` w obu wersjach; zgodny z linią na wykresie |
| Funkcje i wykresy 3A/3B | Próbki wykresów, jednostki, zakresy i orientacja polarów identyczne w macierzy baseline/aktualna |
| Powtarzające się nazwy | Istniejące rozróżnienie `same.ies` / `same (2).ies`; dwa równe score tej samej kategorii mają geometrycznie rozłączne słupki |
| Interakcje prezentacji | Hover, legenda, zoom/reset PCA, zmiany szerokości/motywu i 6 wyborów reprezentantów: zero dodatkowych SQL, odczytów źródeł/fotometrii/artefaktów, inferencji i budów małych figur/PCA/score |
| Galeria 3B | Powiększenie, legenda, zoom/reset, PNG 1520 × 1300, układ 2 × 4 / 4 × 2, cache i izolacja wyboru: PASS |
| Katalog z aktywnym ML i rankingiem | 14 zdarzeń: filtry producentów, stronicowanie i zaznaczanie; wyłącznie oczekiwane fragmenty, bez odświeżania wykresów, utraty wyborów lub zmian CSV |
| Zaznaczanie w katalogu | Zero dodatkowych SQL, odczytów i inferencji; odczyty przy zmianie producenta/strony pozostają normalną funkcją katalogu |
| Dwie sesje | Oddzielne pliki, eksporty, zaznaczenia katalogu i wybór powiększonego reprezentanta |
| Błędy | 0 pageerror/console error w macierzy; brak wyjątków Streamlit, delta path, pustego UI i utraty stanu; sprawdzone logi backendu bez ERROR/Traceback/delta path |
| Pełny pytest | **526 passed, 8 skipped**, 18,97 s |

Czas od włączenia ML do zakończenia renderowania w macierzy aktualnej:
min. **0,638 s**, mediana **0,772 s**, maks. **1,807 s**. Bez czyszczenia cache
systemowego/modeli; nie są to pomiary zimnego startu ani pełny benchmark.

## Próby niedostępności

Nieobsługiwany IES `TILT=INCLUDE` został odrzucony bez wyjątku backendu
i bez eksportu ML. Pozostałe trzy próby Playwright używały prywatnej
instrumentacji testowej, z zachowaniem normalnych kontroli entrypointu:
niedostępna inferencja, usunięty próg w kopii manifestu w pamięci oraz NaN
zamiast score. Żadnego artefaktu nie edytowano. Odczyt rzeczywistych tabel
Arrow potwierdził `Model threshold unavailable` i `Score unavailable`;
niedostępne predykcje dały komunikat zamiast eksportu. Jakość i ranking
pozostały dostępne, a przy braku progu/score także reprezentanci.

Liczniki rzeczywistych `Cursor.execute`, odczytów fotometrii/źródeł,
otwarć artefaktów, inferencji i budów figur działały tylko w osobnym
obrazie testowym. Nie wprowadzano instrumentacji do aplikacji ani Git.
Wczesne próby sterowników wymagały dopasowania przewijania, nazw pól
protobuf i selektorów; ich przerwane wyniki nie są dowodami PASS.

## Prywatne dowody i stan końcowy

W `deploy/private`, poza Git:

- `stage3c-evidence-summary.json` — indeks końcowych wyników z SHA-256.
- `stage3a-visual-stage3c-{current-final,baseline-final}.json` — macierz,
  dane wykresów, hover, czasy i błędy; `stage3c-stage3c-…-n…-w…-…` —
  screenshoty i rzeczywiste pobrania CSV.
- `stage3c-baseline-comparison.json`, `stage3c-regression-{current,baseline}.json`
  — dokładne porównania UI oraz wyników rzeczywistej inferencji.
- `stage3a-visual-stage3c-interactions-final.json` i
  `stage3a-visual-stage3c-representatives-final.json` — liczniki, fragmenty,
  katalog, PNG i izolacja dwóch sesji.
- `stage3a-visual-stage3c-{prediction-unavailable,missing-threshold-final,missing-score-final,duplicates-only}.json`
  — próby szczególne, wraz ze screenshotami.
- `stage3c-backend-{observed,normal-final,missing-score}.log`,
  `stage3c-inspect-normal-final.json`, `stage3c-cleanup-final.json` — backend,
  normalny entrypoint, montowania RO i końcowy stan usług.
- Sterowniki `stage3c_*.py` i prywatne konfiguracje testowe.

Tymczasowy kontener i sieć usunięte; port 8502 zwolniony. Istniejące
`photometrylab-app-1` i `photometrylab-auth-gateway-1` są **healthy**,
z tymi samymi ID i czasami startu co podczas odbioru. Nie wdrażano nowego
obrazu na 8501, nie zmieniano działających usług, bazy, modeli, metod,
artefaktów ani zależności. Funnel: **No serve config**. Bez merge do `main`.
**3D nierozpoczęty.**

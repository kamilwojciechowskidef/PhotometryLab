# Etap 5A — końcowe wdrożenie lokalne i odbiór

29 grudnia 2026. Baseline **7d06f32**, gałąź `perf/final-optimization`.
**GO dla lokalnego wdrożenia aktualnego obrazu na 127.0.0.1:8501.**
Funnel pozostaje wyłączony. Caddy i uwierzytelnianie użytkowników nie wróciły.
Jawne ograniczenie: filtr modelu ARP100 jest obecnie wolniejszy niż historyczna
pojedyncza próbka; kontrola starego/nowego obrazu nie wykazała dodatkowej
regresji spowodowanej wdrożeniem. Szczegóły poniżej.

## Preflight, obraz i wdrożenie

- Czyste drzewo, HEAD i `origin/perf/final-optimization` zgodne z pełnym
  `7d06f32006dffbfe66819db0711fcd52d6bd8fbc`.
- Potwierdzone znaczniki migracji **001–009**. Bez migracji, DDL, DML i zmian
  PostgreSQL lub zapory. Kontrola roli potwierdziła RO, brak uprawnień
  administracyjnych, zapisu, CREATE i nieaudytowanych SECURITY DEFINER.
- Bundle modeli rzeczywiście załadowany i zweryfikowany przez dotychczasowy
  loader. Dostępne manifesty, wyniki scoringu/reprezentanci oraz indeks Fourier
  i jego projekcja. Odczytano i zweryfikowano integralność próbki źródła;
  nie wykonywano pełnego audytu kompletności archiwum.
- Obraz zbudowano z istniejącego Dockerfile/requirements, bez zmian bibliotek.
  **102 pliki źródłowe obrazu są zgodne z baseline**, po normalizacji CRLF/LF.
  Obejmuje to `app.py`, moduły/manifesty `photolab`, entrypoint i requirements.
  Etykieta OCI wskazuje pełny commit baseline.
- Wykonano zatwierdzone odtworzenie wyłącznie aplikacji przez bazowy Compose,
  z `--no-build --pull never --force-recreate --wait app`, po weryfikacji obrazu.
  Nie uruchomiono Caddy ani żadnej publikacji.

| Stan | Kontener — krótki ID | Obraz — krótki ID |
|---|---|---|
| Przed wdrożeniem | `13ee66fd090c` | `2288f8b04f6f` |
| Po wdrożeniu | `94a2b20d4f26` | `bf26e5f5af38` |

Obraz docelowy: **`photometrylab:stage5a-7d06f32`**, również pod normalnym
tagiem `photometrylab-app`. Pełne identyfikatory zapisano prywatnie.
Stan końcowy: **healthy, restart count 0, OOM killed false**.

Zachowano identyczne bindingi, źródła i tryb mountów oraz ograniczenia kontenera:
**tylko 127.0.0.1:8501**, demo, rootfs RO, wszystkie persistent mounts RO,
8 CPU / 12 GiB / 256 PID, `cap_drop: ALL`, `no-new-privileges`. Zasoby,
sekret bazy i normalny entrypoint pozostały te same. Nie zmieniano kodu aplikacji,
modeli, metod, indeksów, danych ani UI.

## Odbiór rzeczywistej aplikacji

Istniejące sterowniki Playwright/Edge **159.0.4402.78** dostosowano prywatnie
do aktualnych etykiet i zakończeń fragmentów. Nie instrumentowano aplikacji.
Sprawdzono **1/2/4 oprawy × 1280/1550/1920 px × jasny/ciemny = 18 konfiguracji**.
Zapisano jeden viewport screenshot na konfigurację, bez powtarzania audytu
wszystkich screenshotów z 3A–3E.

| Funkcja | Dowód / wynik |
|---|---|
| Dostęp anonimowy, HTTP i WebSocket | działają bez logowania |
| Upload IES/LDT i raport jakości | poprawne liczby wejść, raporty i eksporty |
| Wszystkie diagnostyczne wykresy i tabele | odtworzone oraz porównane dane zaakceptowanej próbki |
| Ranking lokalny | dostępny od 2 opraw, stabilne CSV po interakcjach katalogowych |
| Katalog i producenci | 5 ustalonych producentów, filtry modelu, strony 2/1, zaznaczenia |
| Dodanie/usunięcie oprawy | 3 cykle, po usunięciu przywrócone identyczne CSV wejściowego zestawu |
| LSH i Fourier-PCA-32 | po 3 jawne wyszukiwania na tej samej rzeczywistej referencji co w 3D.2 |
| ML, PCA, score i próg | poprawne dane i identyfikacja punktów/słupków |
| Reprezentanci | 8 wykresów w każdej sprawdzanej sesji |
| Eksport CSV | 17 eksportów dla zestawów 1/2/4; osobno wyniki obu metod katalogowych |
| Eksport wykresów | rzeczywiste pobrania PNG diagnostyki, PCA i score |
| Nawigacja | kotwice 1–5 we wszystkich 18 konfiguracjach, bez rerunów |
| Funkcje operatorskie | import ZIP i zapis do bazy niedostępne w demo |

Właściwe fragmenty obsługiwały interakcje katalogowe bez ponownego Plotly
niezależnych sekcji. Dodanie/usunięcie zestawu celowo uruchamia pełny przebieg.
Próby sterownika oczekujące rerunu po wskazaniu tej samej wartości przerwano
i dostosowano sterownik; nie były błędem aplikacji i nie weszły do czasów.

## Zgodność z zaakceptowanymi wynikami

- Identyczne wejścia długich/powtarzających się nazw z 3E.2:
  **6 CSV identycznych bajt po bajcie i dane 25 figur dokładnie równe**.
  Obejmuje diagnostykę z 3A, reprezentantów 3B, PCA/score/próg 3C,
  lokalne porównania 3D i prezentację 3E.
- Ta sama rzeczywista referencja klastru 0 z 3D.2:
  **LSH i Fourier CSV identyczne bajtowo z zaakceptowanymi plikami**,
  w każdej z trzech prób danej metody. Zachowane wyniki, kolejność i metryki
  eksportowane przez aplikację. Nie powtarzano pełnego badania pul kandydatów.
- Po przeglądaniu katalogu CSV ML/rankingu bez zmian; po dodaniu/usunięciu
  oprawy wyniki wracają do identycznego zestawu. Po interakcjach prezentacyjnych
  i nawigacji nie tracono stanu.

Nie trenowano modeli ani nie powtarzano pełnych badań naukowych.

## Krótki pomiar wydajności

Pomiar: zatwierdzenie kontrolki → właściwy `script_finished`, idle i dwie
klatki renderowania. Dla producentów aktywne ML i lokalny ranking, po trzy
świeże sesje. „Pierwsza strona” oznacza pierwszy wybór danego producenta w
sesji. Nie opróżniano cache OS/PostgreSQL. Serie wydajności, współbieżności
i pytest były rozdzielone. **Nie wyznaczamy p95.**

| Operacja | n | Mediana [s] | Maksimum [s] |
|---|---:|---:|---:|
| Otwarcie nowej sesji | 3 | 0,646 | 1,729 |
| Upload/render 1/2/4 opraw | 3 | 0,557 | 0,911 |
| ML dla 1/2/4 opraw | 3 | 1,543 | 1,662 |
| Pierwsza strona producenta, łącznie | 15 | 0,738 | 1,210 |
| Ponowny wybór producenta | 15 | 0,425 | 0,689 |
| Zaznaczenie rekordu | 2 | 0,152 | 0,157 |
| Stronicowanie | 4 | 0,395 | 0,680 |
| Dodanie oprawy | 3 | 1,316 | 1,650 |
| Usunięcie oprawy | 3 | 0,840 | 1,045 |
| LSH | 3 | 1,682 | 2,858 |
| Fourier-PCA-32 | 3 | 1,931 | 3,862 |

Pierwsze rzeczywiste otwarcie po odtworzeniu kontenera: **1,729 s**;
pozostałe dwa otwarcia były nowymi kontekstami już działającego procesu.
ML dotyczy różnych liczebności: 1,031 / 1,662 / 1,543 s dla 1/2/4 opraw.

| Producent, pierwsza strona | n | Mediana [s] | Maksimum [s] |
|---|---:|---:|---:|
| Gotham Architectural Lighting | 3 | 0,570 | 0,674 |
| COOPER STREETWORKS | 3 | 0,673 | 0,857 |
| XAL | 3 | 0,739 | 0,790 |
| TRILUX | 3 | 0,754 | 0,857 |
| Soraa Inc. | 3 | 0,803 | 1,210 |

COOPER: `COOPER LIGHTING SOLUTIONS - STREETWORKS (FORMERLY EATON)`.
W 2F pierwsze strony miały 0,767 / 1,117 s, n=25; zaznaczenia 0,158 / 0,162 s.
Aktualne próbki nadal spełniają zaakceptowane cele **2 s UI producenta i 0,5 s
zaznaczenia**. Ponowne wybory są o około 0,080 s wolniejsze medianowo niż
historyczne 0,345 s; nie wnioskujemy o p95 ani gwarantowanej różnicy z małej próby.
Referencja 3D.2 miała LSH 2,041 s i Fourier 2,415 s w pojedynczej próbie;
aktualne mediany są niższe, pierwsze maksima obejmują efekt pierwszego wyszukiwania.

### Ograniczenie filtra modelu — kontrola przed decyzją GO

ARP100: początkowe **5,089 i 10,459 s**, wobec historycznej próbki 3,172 s.
Filtr modelu był w zaakceptowanym 2F jawnie poza celem 2 s dla producenta.
Aby nie przypisać różnicy nowemu obrazowi, uruchomiono stary obraz w izolowanym
Dockerze 8502 z normalnym entrypointem i tą samą bazą/mountami RO.
Trzy naprzemienne pary stary/nowy, identyczne wejścia i aktywne ML/ranking:

| Obraz | n | Mediana [s] | Maksimum [s] |
|---|---:|---:|---:|
| Poprzedni | 3 | 5,057 | 5,076 |
| Nowy | 3 | 5,040 | 5,259 |

Nie wykazano dodatkowej istotnej regresji nowego obrazu w tej kontroli.
Historycznej latencji 3,172 s nie odtworzono. Nie ustalono przyczyny ogólnej
różnicy czasu i nie deklarujemy jej naprawienia. Nie zmieniano SQL, indeksów,
planera ani PostgreSQL. To odnotowane ograniczenie lokalnego GO, nie gwarancja
szybkich dowolnych filtrów. Kontener kontrolny i jego sieć zostały usunięte.

## Dwie i pięć równocześnie aktywnych sesji

Istniejący asynchroniczny sterownik Docker smoke: równoczesne uploady IES/LDT,
ML i 8 reprezentantów w każdej sesji, eksporty oraz zmiana referencji w jednej
sesji. Następnie ponownie sprawdzono pozostałe sesje i ich niezmienione CSV.

| Aktywne sesje | Próbki zasobów | CPU mediana / max [%] | RAM mediana / max [MiB] | Scenariusz [s] |
|---:|---:|---:|---:|---:|
| 2 | 3 | 51,80 / 65,36 | 309,4 / 310,5 | 5,51 |
| 5 | 5 | 79,17 / 104,55 | 316,6 / 327,8 | 10,22 |

CPU według Docker stats: 100% odpowiada jednemu CPU, nie całemu limitowi
8 CPU. Są to maksima próbek, nie gwarantowane chwilowe szczyty. **Izolacja PASS**,
brak błędów JS/backendu/delta path, utraty stanu, restartu i OOM; liczniki
cgroup `oom`/`oom_kill` równe 0. To krótki, ograniczony smoke, nie test
długotrwały ani deklaracja pojemności dla nieograniczonej liczby klientów.

## Testy, rollback i stan końcowy

- Pełny pytest: **568 passed, 8 skipped**, 30,68 s. Pominięto testy jednorazowej
  bazy wymagające `PHOTOLAB_TEST_DATABASE_URL`; nie wykonywano DDL na bazie RO.
- Aktualny `scripts/check_funnel_security.py --smoke`: **PASS** na nowym obrazie,
  bez poświadczeń, z kontrolą RO/limitów i dwóch sesji. Wyszukiwania sprawdzono
  osobno; checker nie powtarzał tej serii.
- Końcowe logi od startu nowego kontenera: **0 błędów backendu/delta path**.
  Aplikacja healthy, bez restartu i OOM; Caddy nieobecny.
- **Funnel: `No serve config`.** Nie uruchomiono publikacji ani 5B.

Szybki rollback zachowano pod tagiem **`photometrylab:rollback-stage5a-20261229`**
oraz w prywatnym `deploy/private/stage5a-rollback-compose.json`. Stary obraz
rzeczywiście uruchomiono i sprawdzono w usuniętym już klonie 8502.
W razie krytycznej regresji operator może wykonać z katalogu repozytorium:

```powershell
.\.venv\Scripts\python.exe deploy/private/stage5a_ops.py rollback
```

Odtwarza tylko aplikację na poprzednim obrazie i przywraca normalny tag;
nie przywraca Caddy i nie aktywuje Funnel. Odtworzenie usuwa aktywne sesje
w pamięci. **Rollback na 8501 nie był potrzebny i nie został wykonany.**

Prywatne dowody: `stage5a-before.json`, `stage5a-preflight.json`, `stage5a-image.json`,
`stage5a-deployed.json`, `stage5a-final.json`, `stage5a-evidence-summary.json`,
`stage3a-visual-stage5a-{functions,performance-complete,reference-search,filter-control}.json`,
`stage5a-concurrency.json`, `stage5a-noauth-checker.json`, CSV, PNG i log backendu.
Sekrety bazy, źródła producentów i prywatna konfiguracja nie trafiają do Git.

Bez zmian kodu aplikacji; do commita trafia dokumentacja odbioru.
Bez merge do `main`; etap 5B nierozpoczęty.

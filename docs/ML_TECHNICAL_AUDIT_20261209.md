# Audyt danych i obliczeń fotometrycznych — 9 grudnia 2026

## Zakres i odtwarzalność

Audyt dotyczy lokalnej gałęzi integracyjnej po `77b0655`, eksportu `export-strata-32x500-20261206` i podziału `split-strata-rotation-20261206`. `photolab.ml_export_audit` weryfikuje sumy kontrolne eksportu i podziału, odczytuje PostgreSQL partiami w jednej transakcji `REPEATABLE READ READ ONLY` i niezależnie wyznacza cechę z bieżącej zapisanej fotometrii. Szczegóły per rekord i raport JSON znajdują się w prywatnym katalogu `experiments/runs/export-audit-11211-20261209` oryginalnego checkoutu. Przebieg 11 211 rekordów trwał 43,3 s; pilot 50 rekordów trwał 0,20 s (bez czasu uruchomienia i weryfikacji eksportu). Wyniki nie są benchmarkiem katalogu.

Odtworzenie w checkoutcie z dostępem do prywatnych danych, z nowym katalogiem wyjściowym:

```powershell
$env:OPENBLAS_NUM_THREADS='1'
python -m photolab.ml_export_audit --source <eksport> --split <podzial> --env-file <plik-konfiguracji> --output <nowy-katalog> --batch-size 100
```

Manifest eksportu: SHA-256 `0d54ebefef0d90626d8b53a2614a841d7bcdda4b75ed9962d5b6f392551033ee`; manifest podziału zawiera sumę listy przypisań `580ef1bba342a020c16fcef18760a6a6bdfebb21fd651e1a04b4c5c30ac5ec34`. Sprawdzenie SHA-256 polegało na porównaniu identyfikatorów w eksporcie i bazie; nie odczytano i nie zahaszowano ponownie wszystkich oryginalnych plików IES/LDT. Bieżące metadane produktów pochodzą z pierwszego powiązanego pakietu ZIP według ID, tak samo jak eksport; nie obejmuje to wszystkich możliwych aliasów produktu.

W pilocie pierwszych 50 rekordów żaden oryginał nie był dostępny lub poprawny w skonfigurowanym archiwum adresowanym skrótem. Inne źródła, w tym oryginalne ZIP-y, nie zostały w tym przebiegu sprawdzone. Nie można zatem wnioskować o integralności oryginałów całej próby na podstawie tego pilota.

## Wyniki

| Kontrola | Zgodne | Zakres |
|---|---:|---|
| ID, SHA-256 pliku, skrót cechy | 11 211 | cały eksport |
| Wektor bazy i eksportu, porównanie bitowe float32 | 11 211 | cały eksport |
| Wektor i skrót ponownie obliczone z bieżącej fotometrii | 11 211 | cały eksport, w tym 6768 treningowych |
| Producent, numer katalogowy i format względem eksportu | 11 211 | cały eksport |
| Status jakości względem eksportu | 11 210 | jeden rekord testowy zmieniony |

Wszystkie rekordy mają schemat fotometrii 1, wersję przetwarzania `reparse-2026-12-audit-v1` i cechę `shape-v2-c36-g19-maxnorm-weighted-canonical-centered-lsh96`. Brakuje co najmniej jednego składnika klucza produktu dla 520 rekordów, przez co nie da się zagwarantować wykluczenia wszystkich rodzin produktów. Nie wykryto grupy przydzielonej do więcej niż jednej części zamrożonego podziału; niezmienione wektory i metadane oznaczają zachowanie wejść użytych do tej definicji grup oraz polityki wykluczeń. Nie dowodzi to pełnej niezależności wobec brakujących metadanych lub nieujętych rodzin.

Rekord `880850` (test) zmienił status z `valid` na `valid with limitations`: aktualny parser ostrzega o niejednostkowych lub nieprawidłowych współczynnikach IES i ustawia `to_cd=null`, podczas gdy poprzednio wynosił 1. Kształt i skrót nie zmieniły się; rekord nadal dopuszcza porównanie kształtu, lecz nie umożliwia obliczenia bezwzględnego strumienia. Oba statusy były dopuszczane przez eksport; nie stwierdzono zmiany kwalifikacji z tego powodu.

Historia przetwarzania zawiera poprzedni stan wszystkich 11 211 rekordów. `to_cd` zmienił się dla 87 rekordów, w tym 54 treningowych; `source_flux_lm` dla 85, w tym 53 treningowych. Obecnie 11 rekordów nie ma `to_cd`, a 8743 nie ma `source_flux_lm`. W 11 przypadkach `to_cd` zmienił się na brak, a w dziewięciu tak samo `source_flux_lm`. Historia pokazuje stan przed ponownym przetwarzaniem, niekoniecznie stan podczas eksportu lub oceny eksperckiej. Nie potwierdza zgodności strumieni z oryginałami producentów.

## Matematyka i ograniczenia

Porównanie stosuje maksimum z interpolowanej siatki C=0–350° co 10° i γ=0–90° co 5°, osobno dla każdego rozsyłu. Dla próbek `w(c,γ)=sin(γ)/sum sin(γ)`, a `RMSE=sqrt(sum w(x−y)^2)`; ponieważ suma wag wynosi 1, nazwa ważony RMSE jest właściwa. Są to dyskretne wagi na tej siatce, a nie dokładna całka po kącie bryłowym: w szczególności nie są wagami trapezów przy brzegach. Wektor cech zawiera `sqrt(w)*x`, więc jego odległość euklidesowa daje tę samą ważoną miarę, z ograniczoną precyzją float32. Kosinus to iloczyn skalarny tych wektorów podzielony przez normy, ograniczony numerycznie do [-1,1]. Dokładne porównanie wyszukuje najlepszy obrót C w 36 krokach; nie zapewnia niezmienniczości dla dowolnego kąta.

Interpolacja jest liniowa i okresowa po C dla pełnego rozsyłu oraz liniowa po γ bez ekstrapolacji; obsługiwane symetrie są rozwijane zgodnie z kodem. Strumień dolny i strefowy to numeryczna całka `I(cd) sin(γ) dγ dC` metodą trapezów, a nie deklaracja producenta ani certyfikowane obliczenie. Dostępność wiarygodnego `to_cd` i pokrycie zakresu są warunkiem wyniku. Testy obejmują niezależny wzór RMSE i cosinusa, interpolację okresową, symetrie, obrót oraz całkę rozsyłu jednorodnego; nie dowodzą poprawności każdej odmiany plików producentów.

## Kompatybilność modeli

Sumy plików źródłowego indeksu PCA i modelu Fourier-PCA-32 zgadzają się z zapisanym manifestem. Integracja zmieniła `analysis.py` (kontrola normy i ograniczenie cosinusa), a ładowanie PCA porównuje skrót całego pliku. Początkowo `load_index` odrzucał ten historyczny artefakt, choć wszystkie badane wektory pozostały bitowo identyczne. Poniżej opisano późniejsze, wąsko ograniczone dopuszczenie tej konkretnej pary wersji i konkretnego artefaktu.

Wyniki są podstawą rozdziału o jakości danych i odtwarzalności, a nie oceną ekspercką ani dowodem zamienności opraw. Wynik późniejszej weryfikacji oryginalnych plików ZIP opisano poniżej. Niezależna ocena absolutnych strumieni pozostaje otwarta.

Pełny zestaw testów po integracji i nowych testach: `290 passed in 23.26s` (Python ze środowiska oryginalnego checkoutu, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`).

## Oryginały w ZIP — pilot i próba rozszerzona 9 grudnia 2026

Dostęp do `E:\zip` pozwolił odzyskać 100/100 źródeł pilota oraz 587/587 źródeł próby rozszerzonej, obejmującej wszystkie 87 rekordów z różnicą `to_cd` lub `source_flux_lm` względem historii i 500 innych rekordów wybranych równomiernie po uporządkowanych ID. Narzędzie `photolab.ml_zip_audit` korzysta z istniejących mechanizmów walidacji ZIP, sprawdza długość i SHA-256 każdego odczytanego pliku, parsuje bajty aktualnym parserem i porównuje wynik z bieżącą bazą w transakcji read-only. W próbie rozszerzonej wszystkie 587 zapisów fotometrii, wektorów i skrótów cech oraz statusów jakości było zgodnych. Szczegóły znajdują się w prywatnym katalogu `experiments/runs/zip-source-audit-extended-20261209`; 25,36 s bez czasu uruchomienia. To zgodność parsera z bieżącym zapisem, a nie niezależna weryfikacja poprawności wartości zadeklarowanych w pliku.

Spośród 87 rekordów ze zmianą parametrów 76 dotyczy LDT ze zmienionym `to_cd`, dziewięć LDT nie ma obecnie `to_cd`, a dwa IES nie mają obecnie `to_cd`. Pilotaż archiwum adresowanego skrótem opisany wyżej nie obejmował ZIP-ów. Próba rozszerzona nie jest reprezentatywnym losowaniem, a grupę 87 wybrano celowo; wyniku nie należy uogólniać na cały katalog.

## Pełna kontrola oryginałów próby — 9 grudnia 2026

Po pilotażu sprawdzono wszystkie **11 211** oryginałów z eksportu, w dwunastu partiach po maksymalnie 1000 rekordów. Wszystkie pliki ZIP zawierały źródła o rozmiarze i SHA-256 zgodnym z bazą. Dla 11 211/11 211 rekordów powtórne parsowanie dało bieżącą fotometrię, skrót i wektor cechy oraz status jakości identyczne z bazą. Lista ID z raportów odpowiada kolejno całemu eksportowi, bez powtórzeń; zweryfikowano też sumy kontrolne raportów per rekord. Suma czasów partii wyniosła 256,58 s, bez pełnego kosztu uruchomienia procesów. Każda partia korzystała z własnej transakcji `REPEATABLE READ READ ONLY`, zatem przebieg nie stanowi jednej atomowej migawki całej bazy.

Raport zbiorczy i szczegółowe pliki JSONL pozostają prywatne w `experiments/runs/zip-source-audit-full-summary-20261209.json` oraz katalogach `zip-source-audit-full-20261209-*` oryginalnego checkoutu. Przykład odtworzenia jednej partii:

```powershell
python -m photolab.ml_zip_audit --source <eksport> --env-file <konfiguracja> --zip-root E:\zip --output <nowy-katalog> --changed-limit 0 --distributed-limit 1000 --start-index 0 --stop-index 1000
```

Wynik potwierdza zgodność z surowymi plikami przy aktualnej implementacji parsera. Nie potwierdza niezależnie poprawności danych zadeklarowanych w oryginałach, nie odtwarza bezwzględnych parametrów z chwili wcześniejszych ocen i nie dowodzi zamienności opraw. Weryfikacja historycznej interpretacji pól i dostępność danych dla całego katalogu pozostają poza tym zakresem.

## Kontrola wersji i zgodność modelu — 9 grudnia 2026

W `ml_pipeline.load_index` dodano udokumentowane dopuszczenie `pca16-rotation-integration-20261209-v1`. Obejmuje wyłącznie historyczny indeks PCA-16 o konkretnych sumach SHA-256 `metadata.json` i `index.npz` oraz dokładnie określoną parę sum `analysis.py` i `features.py` sprzed integracji i po niej. Zmiana któregokolwiek pliku lub kodu powoduje odrzucenie; załadowanie dopuszczonego artefaktu emituje ostrzeżenie identyfikujące decyzję. Oryginalny indeks, manifest i model Fourier nie zostały zmienione. Nie jest to ogólne dopuszczenie innych artefaktów `shape-v2`, w tym historycznego `pca32-v5`.

Uzasadnienie ogranicza się do zmian z integracji: norma w `shape_matrix` jest teraz sprawdzana także pod kątem wartości niefinitywnych, a cosinus w `compare` ograniczany do [-1,1]. Obliczenie wektora cech dla przyjętych danych pozostało takie samo, co potwierdza bitowa zgodność 11 211 cech oraz testy różnych obrotów i skal. Nowa kontrola może odrzucić skrajne dane numeryczne, które stara przyjmowała; nie twierdzimy, że zbiory dopuszczalnych wejść są identyczne. Parsowanie innych, nowych plików może się różnić od historycznego parsera; kontrola skrótów obejmuje `analysis.py` i `features.py`, nie wszystkie zależności środowiska.

`load_inputs` potwierdził powiązanie eksportu, podziału, indeksu źródłowego i modelu Fourier-PCA-32: 11 099 indeksowanych kształtów i 6768 ID treningowych. Ponowne wyznaczenie 11 099 embeddingów dało maksymalną różnicę bezwzględną `6,1094761e-7` względem zapisanych wartości; wynik nie jest bitowo identyczny, więc przy remisach i bardzo małych odstępach kolejność kandydatów może się zmienić. Nie wykonano oceny ani strojenia na zamrożonym teście. Raport z sumami kodu, modelu i danymi środowiska zapisano lokalnie jako `experiments/runs/compatibility-audit-20261209.json`. Zmiany w `analysis.py` lub `features.py` wymagają nowego audytu, a nie automatycznego rozszerzenia dopuszczenia.

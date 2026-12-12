# Końcowe wyniki badań ML PhotometryLab

Stan zamknięcia: **12 grudnia 2026 r.**. Ten dokument jest podsumowaniem wyników do pracy magisterskiej. Metodykę i pełny dziennik zmian opisuje [ML_EXPERIMENTS.md](ML_EXPERIMENTS.md); pliki źródłowe agregatów i wersji modeli wskazuje [manifest końcowych artefaktów](ml_final_artifact_manifest.json). Tabele CSV i figury SVG/PNG są w [`ml_final_materials/`](ml_final_materials/).

## Dane i zakres

Eksport wykonany w migawce tylko do odczytu obejmował 1 486 853 rekordy z fotometrią i kwalifikującym się statusem jakości. Po deduplikacji `feature_digest` pozostało **441 413 unikalnych kształtów**. W eksporcie nie wykryto brakujących cech ani fotometrii. Indeks Fourier dla tych kształtów ma 228 091 829 bajtów. Suma manifestu eksportu: `ff14048e2bd814259c49bc700f02a81dca338519678b3c1ebe8bac0a833123d2`; manifestu indeksu: `dc88057ccc0ac042650c7ebae878ccaa6347bb684f91b70641fcfa6238abe696`.

To migawka istniejącego katalogu, nie duplikat bazy danych i nie certyfikat poprawności źródłowych plików. Kontrola 441 413 reprezentantów potwierdziła zgodność ID, skrótów i statusów względem bieżących zapisów. Kontrola nie przeliczała wszystkich fotometrii ani nie obejmowała rekordów niewybranych jako reprezentant danego kształtu.

## Wyszukiwanie klasyczne i ML

Zamrożony kandydat aplikacyjny pozostaje **Fourier-PCA-32, pula 2 000, dokładny ranking fizycznych rozsyłów z dopasowaniem obrotu C**. Pula, model i indeks nie zostały zmienione w etapie zamknięcia. W osobnym sprawdzianie 100 zapytań z odseparowanymi grupami, na korpusie 100 000 kształtów, metoda odzyskała pełne klasyczne top-10 dla 100/100 zapytań (Recall@10 = 1,000). Próba pochodzi z tej samej populacji, była selekcjonowana po dostępnych aliasach i przyjętym progu podobieństwa; nie jest zewnętrzną replikacją, a nieznane aliasy mogą ukrywać pokrewieństwo.

Końcowy pełny benchmark klasyczny objął 20 zapytań. Mediana pełnego rankingu po odczycie fotometrii z bazy wyniosła 98,322 s (p95 119,108 s, maksimum 121,066 s). Mediana przepływu Fourier-PCA z pulą 2 000 w oddzielnym wcześniejszym przebiegu wyniosła 2,079 s (p95 2,996 s, maksimum 3,034 s). To pomiary z różnych przebiegów, z innym stanem cache i kolejnością; nie są kontrolowanym porównaniem SLA ani pełną latencją zimnego uruchomienia. Test 100 zapytań i te pomiary mają inne korpusy oraz role; nie należy ich łączyć w jeden estymator jakości lub czasu.

Wyniki są w [`test_wyszukiwania.csv`](ml_final_materials/tables/test_wyszukiwania.csv) i [`wydajnosc_wyszukiwania.csv`](ml_final_materials/tables/wydajnosc_wyszukiwania.csv). `Recall@10` odnosi się do dokładnego rankingu ważonego RMSE, nie do zamienności produktów.

## Oceny eksperckie — 500 par

Jedna osoba oceniła 500/500 zaślepionych, unikalnych par w skali 0–3. Zbiór pozostał nietknięty w strojeniach i wyborze progów. Wystąpiły oceny: 0 — 147 par, 1 — 62, 2 — 76, 3 — 215. W 48 z 50 zapytań była co najmniej jedna oceniona pozycja top-10. Zaobserwowana średnia ocena pozycji top-10 wyniosła 2,556 dla rankingu klasycznego i Fourier-PCA oraz 2,365 dla LSH. Bootstrap 95% dla średniej na zaobserwanych zapytaniach: klasyczny [2,367; 2,731], Fourier [2,367; 2,731], LSH [2,125; 2,588].

To opis selektywnych pozycji z puli dobranej wcześniej przez metody, z nakładaniem metod i jednej oceniającej. Żadne z 50 zapytań nie miało kompletnego, ocenionego top-10; dlatego nie podajemy precision@10 dla pełnych list. Wynik nie mierzy jakości wszystkich kandydatów w katalogu, nie pozwala ocenić zgodności między oceniającymi i nie potwierdza zamienności opraw. Rozkład i podsumowanie: [`rozkład_ocen.csv`](ml_final_materials/tables/rozk%C5%82ad_ocen.csv), [`oceny_eksperckie.csv`](ml_final_materials/tables/oceny_eksperckie.csv), [figura rozkładu](ml_final_materials/figures/rozk%C5%82ad_ocen.png).

## Grupowanie rozsyłów

Wspólna deterministyczna próba obejmowała **12 000** kształtów wylosowanych równomiernie po pozycjach istniejącego eksportu 441 413. Porównano ważone cechy 684D, PCA-32 i Fourier-PCA-32. KMeans i MiniBatchKMeans dopasowano dla `k=8`; HDBSCAN (`min_cluster_size=60`, `min_samples=15`) zakończono tylko w przestrzeniach 32D. Silhouette liczono na wspólnej próbie 2 000 (seed 20261212), bez punktów szumu HDBSCAN: dla PCA uwzględniono 988/2 000 punktów, dla Fourier-PCA 1 046/2 000. Na wspólnym podzbiorze 832 bezszumowych obserwacji silhouette HDBSCAN wyniosło 0,334 (PCA) i 0,485 (Fourier). HDBSCAN w ważonym 684D przerwano i nie podajemy dla niego czasu ani metryk.

KMeans Fourier-PCA-32 uzyskał silhouette 0,391, ARI 0,943 dla innych ziaren i 0,920 dla 80-procentowych podprób; jego dopasowanie trwało 0,24 s. MiniBatchKMeans Fourier-PCA-32 uzyskał silhouette 0,355, ARI 0,837 i 0,662, a fit trwał 0,17 s. KMeans jest stabilniejszy w zbadanych powtórzeniach; MiniBatch wybrano do eksploracyjnego przypisania wszystkich kształtów ze względu na szybszy istniejący model oraz użyteczność batchową. To wybór techniczny, nie dowód lepszej typologii.

Test orientacji niezależnie obracał każde z 12 000 źródeł o wielokrotność 10°. MiniBatch Fourier-PCA zachował etykiety dokładnie (ARI 1,000; 0% zmian); ważone 684D zmieniło 15,2% etykiet (ARI 0,923), a PCA-32 15,5% (ARI 0,909). Silhouette pomiędzy reprezentacjami ma ograniczoną porównywalność: przestrzenie i ich metryki są różne.

Istniejący MiniBatchKMeans Fourier-PCA-32 przypisał wszystkie 441 413 kształtów do 8 klastrów o liczebnościach: 56 720; 118 455; 73 669; 35 254; 42 131; 64 301; 32 400; 18 483. To pełnokatalogowe przypisanie według centroidów nauczonych na próbie, **nie nowy fit na całym katalogu**. Deskryptory przekrojów sugerują grupy skupione ku osi i szersze rozsyły, lecz klastry nakładają się i nie mają etykiet eksperckich. Interpretacja jest jakościowa, bez wnioskowania o rodzinach produktów, skuteczności użytkowej ani jakości danych.

Wyniki i liczności: [`grupowanie.csv`](ml_final_materials/tables/grupowanie.csv), [`orientacja_klastrowania.csv`](ml_final_materials/tables/orientacja_klastrowania.csv), [`klastry_pelnego_katalogu.csv`](ml_final_materials/tables/klastry_pelnego_katalogu.csv). Wykresy: [silhouette](ml_final_materials/figures/silhouette_grupowanie.png), [liczebności katalogowe](ml_final_materials/figures/rozmiary_klastrow.png). Widok dwóch pierwszych wymiarów oparty jest na zapisanych embeddingach; nie stanowi kryterium dopasowania: [rzut PCA](ml_final_materials/figures/rzut_pca_klastry.png).

## Wykrywanie anomalii

Po wykrytej poprawce normalizacji (dawny generator zawyżał skalę perturbacji 20,7429×; dodatkowo przesuwał niewłaściwą oś) sześć konfiguracji odtworzono na zamrożonym protokole grupowym. Z 12 000 źródeł utworzono 5 957 grup, podzielonych bez przecięć: train/tune/test 3 574/1 191/1 192 grupy, czyli 7 104/2 351/2 545 oryginałów. Preprocessing dopasowano na normalnych danych treningowych; próg wybrano wyłącznie na tune. Test zawierał 2 545 normalnych i 2 545 kontrolowanie zaburzonych obserwacji. Porównano Isolation Forest i LOF w 684D, PCA-32 oraz Fourier-PCA-32.

Isolation Forest Fourier-PCA-32 wybrany na tune osiągnął na syntetycznym teście ROC-AUC 0,718, AP 0,651, precision 0,606, recall 0,945 i F1 0,739. Najlepszy wynik testowy nie jest podstawą do ponownego strojenia. LOF novelty raportuje ocenę nowych obserwacji; odmienny LOF outlier mode ocenia dane treningowe i nie jest równoważny. Dane nie dają etykiet rzeczywistych błędów. Rzeczywiste wyniki IF na 441 413 kształtach są wyłącznie eksploracyjną punktacją nietypowości. **278 462 (63,1%)** przekroczyły próg wybrany dla syntetycznych perturbacji; nie oznacza to błędów fotometrycznych i nie jest estymatorem odsetka błędnych plików.

Metryki kontrolowanych zaburzeń: [`anomalia_syntetyczna.csv`](ml_final_materials/tables/anomalia_syntetyczna.csv), [wykres F1](ml_final_materials/figures/f1_anomalii.png). Wykryta wcześniejsza tabela z błędną normalizacją jest metodologicznie unieważniona i nie włączona do tych materiałów.

## Ograniczony autoencoder

Porównano autoencoder `361 → 128 → 32 → 128 → 361` z PCA-32 i Fourier-PCA-32; trening odbywał się na 6 768 kształtach, z grupowym holdoutem do early stopping. Retrieval oceniono dla 50 zapytań walidacyjnych w puli 2 000; wyniki z 500 par wykorzystano opisowo, bez strojenia. Pokrycie ocen wyniosło 500/500. Fourier-PCA-32 osiągnął Recall@10 1,000, Spearman 0,784 i AUC dla oceny ≥2 równy 0,951; AE odpowiednio 0,940, 0,718 i 0,915. Czas fitu AE 61,336 s wobec 0,304 s dla Fourier-PCA; pełna transformacja 441 413 kształtów trwała odpowiednio 16,88 s i 13,97 s w oddzielnych pomiarach. Autoencoder nie wykazał mierzalnej przewagi i nie został zintegrowany.

To ograniczony eksperyment walidacyjny, nie test generalizacji. Korpus, 50 zapytań i oceny 500 par mają wskazane ograniczenia selekcji; RMSE w różnych przestrzeniach nie jest bezpośrednio porównywalny. [`autoencoder.csv`](ml_final_materials/tables/autoencoder.csv), [porównanie metryk](ml_final_materials/figures/ae_porownanie.png).

## Wydajność integracji i status aplikacji

Batchowy scoring 441 413 kształtów trwał 46,075 s przy batch size 512. Peak RSS procesu wyniósł 211 808 256 B (Windows `PeakWorkingSetSize`, high-water mark), a etykiety były zgodne w 100% z istniejącymi etykietami pełnego katalogu. Zapisane manifesty grupowania i IF mają rozdzielne bazy PCA, wersje cech/bibliotek i SHA-256. Aplikacja używa zapisanych modeli; nie trenuje ich przy odświeżaniu. Predykcja nietypowości jest oddzielona od raportu jakości.

UI weryfikuje teraz skrót cechy bieżącej fotometrii każdego reprezentanta względem eksportu oraz zgodność jego przypisania z ID klastra w manifeście. Przekroje C na wykresie danego reprezentanta współdzielą maksimum normalizacji. ID klastra jest pokazywane bez przeliczania przez numer kolejny. Historyczny, problematyczny artefakt PCA przeniesiono do zwijanego archiwum eksperymentalnego.

## Mapa do rozdziałów pracy (propozycja)

| Rozdział | Materiał i status dowodu |
|---|---|
| **3 — Dane** | Eksport 1 486 853 plików / 441 413 kształtów, filtrowanie i deduplikacja, kontrola spójności indeksu oraz ograniczenia migawki. Moduły `photolab/ml_export.py`, `photolab/ml_catalogue_index.py`, `photolab/ml_catalogue_audit.py`, `photolab/features.py`. |
| **4 — Metody klasyczne** | Ważone porównanie rozsyłów, klasyczny ranking katalogowy i jego metryki; zamrożony Fourier-PCA-32 jako metoda generowania kandydatów przed dokładnym rankingiem. Rozdzielić test odzyskania rankingu, ocenę ekspercką i pomiary czasu. Moduły `photolab/analysis.py`, `photolab/indexing.py`, `photolab/ml_catalogue_search.py`. |
| **5 — AI** | PCA/Fourier-PCA, KMeans/MiniBatchKMeans/HDBSCAN, Isolation Forest/LOF i ograniczony autoencoder; przesłanki doboru reprezentacji i wpływ orientacji. Wskazać, że statystyczna anomalia nie jest werdyktem jakości. Moduły `photolab/ml_clustering_study.py`, `photolab/ml_anomaly_study.py`, `photolab/ml_autoencoder_study.py`. |
| **6 — Implementacja** | Architektura PhotometryLab, parsowanie IES/LDT, diagnostyka, porównanie, wyszukiwanie, manifesty i zapisane modele, walidacja aktualności reprezentantów, CLI/UI i eksport. Moduły `app.py`, `photolab/parsers.py`, `photolab/ml_deployment.py`, `photolab/ml_inspect.py`; instrukcje w `ML_DEPLOYMENT.md`. |
| **7 — Badania eksperymentalne** | Klasyczny benchmark 20 zapytań: pomiar wydajności; 100 odseparowanych zapytań: test odzyskania rankingu w tej samej populacji; 500 ocen: opisowa ocena ludzka z niekompletnym top-10; grupowanie 12 000 i pełne etykiety: eksploracja; anomalie: grupowy test wyłącznie kontrolowanych zaburzeń; AE: ograniczona walidacja. Wstawiać CSV z `ml_final_materials/tables/` oraz PNG/SVG z `ml_final_materials/figures/`. Rozdzielać walidację, test, eksplorację i pomiary wydajności; podawać ograniczenia z tego dokumentu i `ML_EXPERIMENTS.md`. |
| **8 — Podsumowanie i wnioski** | Syntetyzować odpowiedzi na pytania badawcze, przydatność i ograniczenia metod, wynik integracji oraz kandydaturę do zamrożenia; uwzględnić pojedynczą oceniającą, syntetyczne zaburzenia, ograniczony zakres generalizacji i migawkowy indeks. Nie formułować twierdzeń o zamienności opraw ani błędach rzeczywistych na podstawie samego progu IF. |

Mapa odpowiada aktualnemu spisowi: rozdział 3 — dane, 4 — metody klasyczne, 5 — AI, 6 — implementacja, 7 — badania eksperymentalne, 8 — podsumowanie i wnioski. Walidacja, test na tej samej populacji, eksploracja katalogu i pomiar wydajności są osobnymi rodzajami wyniku; nie przedstawiać ich jako jednego „testu końcowego”.

## Artefakty i odtworzenie

Tabele i figury odtwarza lokalne polecenie `python -m photolab.ml_final_reports --output docs/ml_final_materials`. Skrypt składa wyłącznie istniejące agregaty; nie odczytuje PostgreSQL, nie eksportuje danych i nie dopasowuje modeli. Manifest [`ml_final_artifact_manifest.json`](ml_final_artifact_manifest.json) zawiera SHA-256 plików końcowych i źródeł, wersje, konfigurację modeli oraz komendy odtworzenia; weryfikuje manifest i składniki indeksu katalogowego. Kopia lokalna [`benchmark/local-final-backup-20261212/`](../benchmark/local-final-backup-20261212/) zawiera też zamrożony model retrieval `pca-32.npz` i konfigurację `run.json`; nie zawiera PostgreSQL ani całej bazy. Dane jednostkowych ocen i dane producentów pozostają lokalne.

## Ograniczenia końcowe

- Wyniki wyszukiwania dotyczą wskazanych korpusów i doboru zapytań; nie potwierdzają zamienności ani skuteczności dla wszystkich nowych produktów.
- Jedna osoba oceniła 500 par; dobór nie jest losową próbką wszystkich możliwych par, a complete top-10 nie został oceniony dla żadnego zapytania.
- Klastry są eksploracyjne; centroidy pełnokatalogowe przypisują dane modelem fitowanym na 12 000 elementach. Opisy fotometryczne nie są etykietami funkcji ani producenta.
- Anomaly detection zmierzono na zdefiniowanych perturbacjach. Brak etykiet rzeczywistych błędów; statystyczne przekroczenie progu nie klasyfikuje błędu jakości.
- AE nie wnosi potwierdzonej wartości, a jego pomiar nie dotyczy zamrożonego testu.
- Czasy są lokalnymi pomiarami; część porównywanych przepływów pochodzi z różnych przebiegów i nie obejmuje pełnego zimnego startu/UI.
- Artefakty są związane z manifestem konkretnej migawki. Zmiany bazy wymagają nowego audytu zgodności; nie wchodzą do tego zamrożenia.

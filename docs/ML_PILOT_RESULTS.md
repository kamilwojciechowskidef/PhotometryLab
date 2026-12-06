# Pilotaż ręcznej oceny podobieństwa rozsyłów

Stan: 6 grudnia 2026. Oceny wykonała jedna osoba. Jest to kontrola procedury oceniania i doboru przykładów, nie końcowa walidacja modeli.

## Materiał i kompletność

- 16 zapytań: 8 IES i 8 LDT.
- 96 różnych par zapytanie–kandydat, po 6 na zapytanie.
- 96/96 par ocenionych w skali 0–3; 0 wpisów z uwagami tekstowymi.
- Pliki prywatne: `benchmark/ml_query_sample.csv`, `benchmark/ml_candidate_pairs.csv`, `benchmark/ml_human_ratings.csv`.
- Kopia po zakończeniu pilotażu: `benchmark/ml_human_ratings_pilot_frozen.csv`.

SHA-256 plików pozwalające odtworzyć dokładnie analizowany stan:

| Plik | SHA-256 |
|---|---|
| Zapytania | `544c175a6f67a814d656fd6d28cb4ddc7a12d86766e6a1ac7ba917d2eacd5166` |
| Pary | `00ec33ff6d9eb544134dcace11bc8761e5f2e3ee7c5eb06fc77ce887e85d4653` |
| Oceny | `0e79ee5018f75dd3ec28a368de7c815b170d8b94fd3dabb087333cc53d3fd7b3` |

## Rozkład ocen

| Sposób doboru | 0 | 1 | 2 | 3 | Razem |
|---|---:|---:|---:|---:|---:|
| Bliskie w ograniczonej puli LSH | 5 | 3 | 11 | 13 | 32 |
| Środkowe w ograniczonej puli LSH | 8 | 8 | 10 | 6 | 32 |
| Koniec ograniczonej puli LSH | 23 | 8 | 1 | 0 | 32 |
| **Razem** | **36** | **19** | **22** | **19** | **96** |

Przy roboczym progu ocena ≥2 jako „podobne” występuje 41 par, a 55 ma ocenę 0–1. Próg nie został jeszcze zatwierdzony jako definicja trafności w badaniu końcowym. Pięć par z grupy „bliskie” otrzymało ocenę 0; warto obejrzeć je jako przykłady błędów reprezentacji lub doboru kandydatów. Brak uwag tekstowych ogranicza interpretację przyczyn tych ocen.

## Ograniczenia i decyzja na kolejny etap

Pary dobrano przy pomocy istniejących cech i LSH, więc ten zestaw jest obciążony metodą doboru. Obejmuje tylko sześciu kandydatów na zapytanie, a nie pełny katalog. Z tych ocen nie należy wyliczać Precision@k ani Recall@k dla pełnego wyszukiwania i porównywać ich jako końcowego wyniku pracy. Oceny pochodzą od jednej osoby; nie można oszacować zgodności między oceniającymi.

Właściwy zbiór testowy powinien powstać według zamrożonego protokołu, obejmować kandydatów z więcej niż jednej metody oraz losowe kontrole niezależne od LSH. Należy odseparować go od próby do strojenia modelu. Po zatwierdzeniu skali i progu trzeba ocenić nową próbkę, zamrozić jej identyfikatory oraz dopiero wtedy mierzyć ranking metod klasycznych i ML.

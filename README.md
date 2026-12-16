# ClarifyRoom — projekt 188

**Ewaluacja zachowania systemu przy nieprecyzyjnych poleceniach**

Autor: Plut. pchor. Damian Odroniec, nr albumu 83155, grupa WCY22IT1S0.  
Prowadzący: Mgr inż. Jerzy Dorobisz.

Lokalny system rezerwacji sal z kontekstem rozmowy. Porównuje strategię
bazową z doprecyzowywaniem niepełnych poleceń. Obsługuje rezerwację, zmianę,
anulowanie oraz informacje o salach i własnych rezerwacjach. Wiadomości można
wpisywać lub dyktować po polsku. Asystent może też czytać odpowiedzi na głos.

## Linki do materiałów

Repozytorium: [Odronczyk/Projekt_188](https://github.com/Odronczyk/Projekt_188).

- Dokumentacja: [PDF](deliverables/Dokumentacja_188.pdf) · [DOCX](deliverables/Dokumentacja_188.docx).
- Sprawozdanie: [PDF](deliverables/Sprawozdanie_188.pdf) · [DOCX](deliverables/Sprawozdanie_188.docx).
- [Prezentacja PowerPoint](deliverables/Prezentacja_188_Damian_Odroniec.pptx).
- Karta projektu: [PDF](deliverables/Karta_projektu_188.pdf) · [DOCX](deliverables/Karta_projektu_188.docx).
- SUS — procedura i oznaczona symulacja: [PDF](deliverables/Badanie_SUS_188.pdf) · [DOCX](deliverables/Badanie_SUS_188.docx).
- [Zakończony pomyślnie przebieg CI z 10.12.2026](https://github.com/Odronczyk/Projekt_188/actions/runs/48565689408).

## Materiały projektu

- `deliverables/`: dokumentacja, sprawozdanie, karta projektu i materiał SUS
  w PDF/DOCX oraz prezentacja PowerPoint (15 slajdów).
- `app/`, `web/`, `run_local.py`: kod aplikacji.
- `data/`: zbiór poleceń, scenariusze i dane ewaluacyjne.
- `tests/`, `scripts/`, `reports/`: testy, skrypty odtworzenia pomiarów i wyniki.
- `docs/`, `mkdocs.yml`: źródła dokumentacji MkDocs oraz diagramy DRAWIO/PNG.
- `openapi.yaml`: specyfikacja API OpenAPI 3.1.
- `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`: konfiguracje
  kontenera i automatycznej kontroli jakości.

## Instalacja i konfiguracja

Wymagany jest Python 3.12 lub 3.13. W katalogu rozpakowanego projektu:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe run_local.py --open-browser
```

Aplikacja jest dostępna pod adresem http://127.0.0.1:8188.
Po przygotowaniu środowiska w Windows aplikację można też uruchomić przez
**URUCHOM.bat**. Skrypt rozpoznaje działający serwer ClarifyRoom i otwiera go
ponownie. Jeśli domyślną przeglądarką jest Opera GX i na komputerze jest Chrome,
skrypt wybierze Chrome dla tej strony. Ustawienia Windows pozostaną bez zmian.

Na Linux/macOS odpowiednikami są `python3.13` i `.venv/bin/python`.
Do samego działania aplikacji wystarcza `requirements.txt`.
`DATABASE_PATH` wskazuje bazę SQLite; domyślnie jest to `var/app.sqlite3`.
Plik `.env.example` dokumentuje ustawienia i nie zawiera sekretów.
Nie jest automatycznie wczytywany przez uruchomienie lokalne.
Pełny opis środowiska, konfiguracji i API znajduje się w rozdziałach 8–9 dokumentacji.

Wariant kontenerowy: `docker compose up --build`.
Dane kontenera zapisują się w wolumenie `booking-data`.

## Rozmowa głosowa

1. Kliknij **Mikrofon**, zezwól stronie na dostęp i poczekaj na komunikat **Słucham**.
2. Powiedz np. „Zarezerwuj B dwieście dwa”. Po zakończeniu wypowiedzi aplikacja
   wyśle rozpoznany tekst. **Zatrzymaj mikrofon** kończy nasłuchiwanie, a **Esc**
   anuluje je i przywraca szkic. Przed zapisem sprawdź podsumowanie i potwierdź je słowem „tak”.
3. Włącz **Czytanie odpowiedzi** (ON), by odtworzyć ostatnią i kolejne odpowiedzi.
   OFF przerywa odczyt. Obie funkcje działają niezależnie.

Rozpoznawanie mowy zależy od przeglądarki. Może wymagać internetu i przesyłać
dźwięk do jej dostawcy. Serwer ClarifyRoom otrzymuje tekst i nie zapisuje nagrań.
Jeśli mikrofon nie rusza, sprawdź uprawnienia strony lub otwórz ją w Chrome.
W Windows możesz też kliknąć pole wiadomości, nacisnąć Win+H i wysłać tekst ręcznie.

## Odtworzenie wyników

Polecenia poniżej należy wykonać interpreterem utworzonego środowiska:

```text
python -m pytest --cov-fail-under=70
python -m scripts.evaluate
python -m scripts.load_test
python -m scripts.export_api
python -m scripts.sus_score --simulate
python -m mkdocs build --strict
```

Pomiar NLG wymaga dodatkowo `requirements-nlg.txt` oraz polecenia
`python -m scripts.nlg_evaluate`. Model BERTScore jest pobierany przy pierwszym użyciu.
Test E2E i audyt dostępności wymagają działającej aplikacji oraz Node.js:

```text
npm install
npx playwright install chromium
npm run qa:browser
```

## Pochodzenie danych i ograniczenia

Zbiór scenariuszy jest autorski. OpenAI Codex wspierało kod, zbiór,
dokumentację i prezentację. Raporty automatyczne pochodzą z uruchomień programu.
SUS obejmuje oznaczoną symulację pięciu profili (średnia 74,5/100),
nie badanie z uczestnikami. Dane i wynik symulacji przechowywane są oddzielnie
od pustego formularza odpowiedzi uczestników i raportu rzeczywistego badania.

Dokumentacja opisuje stan v1.0-rc1. Zdalny CI, w tym skan zależności
i budowa obrazu Docker, zakończył się powodzeniem 10.12.2026. Start kontenera
i niezależna instalacja wymagają weryfikacji. Ograniczenia parsera
i metryk oraz status wymagań są opisane w dokumentacji i sprawozdaniu.

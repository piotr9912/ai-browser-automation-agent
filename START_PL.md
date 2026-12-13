# Relay · projekt nr 12

## Start na Windows 11

1. Rozpakuj cały ZIP. W VS Code wybierz File → Open Folder i otwórz folder, w którym widzisz start_windows.bat.
2. W Terminal → New Terminal wpisz `py -3 --version`. Zalecany jest Python 3.12–3.14 x64.
3. W PowerShell uruchom `.\start_windows.bat`. Pierwszy start wymaga internetu. Instalator pobierze biblioteki i przeglądarkę Chromium do automatyzacji.
4. Poczekaj na nową kartę. Jeśli się nie pojawi, skopiuj adres z wiersza „Relay 1.0 | http://127.0.0.1:…”. Port jest wybierany przy każdym starcie. Zostaw terminal otwarty. Ctrl+C zatrzyma program.

Jeżeli pobranie Chromium zawiedzie, skrypt spróbuje użyć lokalnego Edge. Możesz też uruchomić `.\start_windows.bat edge`. Edge działa w oddzielnej sesji. Agent nie steruje Twoimi otwartymi kartami.

## Prezentacja dla klienta

- **Porównaj systemy** → Uruchom. Zobaczysz cztery różnice. Rozwiń zrzut ekranu, otwórz oba portale z prawego górnego rogu i sprawdź pozycję FX-106 na drugiej stronie Cedar Custody. Różnica wynosi 50 EUR. Pobierz CSV.
- **Nierozliczone** → Uruchom. Wynik zawiera FX-102, FX-104 i FX-105. FX-104 ma w obu portalach status FAILED. Przypadek jest nierozliczony, mimo że dane obu systemów są zgodne.
- **Raport CSV** → Uruchom → Pobierz CSV. To osiem transakcji z Summit Desk.
- **Formularz z Excela** → Pobierz wzór XLSX. Zmień w Excelu opiekuna z Marta na Leon, zapisz i wybierz plik. Możesz też pozostawić pole puste i użyć wzoru. Kliknij Uruchom. Obejrzyj zrzut wypełnionego formularza. Zatwierdź lub anuluj. Po zatwierdzeniu odśwież Summit Desk i sprawdź przypisanie u dołu strony. Zmienia się tylko lokalny rejestr opiekunów.

Formularz przyjmuje jeden rekord, maksymalnie 250 KB. Nagłówki to trade, owner, note. Użyj FX-102, FX-104 lub FX-105. Dostępni opiekunowie to Marta, Leon i Anna. Notatka powinna mieć 5–140 znaków. Wpisuj wyłącznie fikcyjne dane. Nie używaj formuł.

Dla opcjonalnego podsumowania uruchom lokalnie Ollamę, ustaw przed startem programu `$env:RELAY_MODEL = "nazwa-zainstalowanego-modelu"` i zaznacz pole przy porównaniu. Do modelu trafiają tylko liczby rozbieżności w poszczególnych kategoriach. Zweryfikuj opis z tabelą.

## Ćwiczenie z Pythona

W relay/domain.py znajdź listę BANK. Zanim zmienisz kwotę FX-106 z 8650.00 na 8600.00, przewidź liczbę rozbieżności. Zapisz plik, zrestartuj aplikację i porównaj wynik. Wróć do pierwotnej kwoty, po czym uruchom w nowym terminalu:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

## Jak pokazać projekt na rozmowie FDE

“An operations team has two queues. One tracks unsettled trades. The other tracks disagreements between systems. I use FX-104 to show why they differ. The agent collects evidence through the browser, then a reviewer decides whether to save an assignment. A stale preview cannot overwrite a newer decision.”

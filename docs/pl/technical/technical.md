[English version](../../en/technical/technical.md)

# Zone Boiler Demand for Versatile Thermostat — dokumentacja techniczna

Status: aktualny.

Ten dokument opisuje budowę wtyczki: jej części, jedną ocenę od początku do końca, cykl życia, to,
co zapisuje, i sposób testowania. Co wtyczka robi dla użytkownika, opisuje
[przewodnik użytkownika](../user-guide/user-guide.md). Skróty: Home Assistant (HA), Versatile
Thermostat (VT).

Nazwy modułów, klas i funkcji są takie jak w kodzie. Wartości domyślnych tu nie powtarzamy: każda
stoi razem z uzasadnieniem w `core/params.py`, a te, które użytkownik może zmienić, wymienia
przewodnik ([12](../user-guide/user-guide.md#12-opcje-i-ryzyko)).

## Spis treści

1. [Przegląd](#1-przegląd)
2. [Struktura repozytorium](#2-struktura-repozytorium)
3. [Zadania komponentów](#3-zadania-komponentów)
4. [Jedna ocena](#4-jedna-ocena)
5. [Cykl życia](#5-cykl-życia)
6. [Stan trwały](#6-stan-trwały)
7. [Testowanie](#7-testowanie)

## 1. Przegląd

Integracja (domena `vtherm_zone_boiler_demand`) jest wtyczką VT. Polecenia do kotła wysyła kocioł
centralny VT; wtyczka odpowiada na jego pytanie, czy grzać. Czyta termostaty, które liczy kocioł
centralny VT (strefy), ocenia każdy z nich, składa je w jedną decyzję dla domu i trzyma tę decyzję
gotową dla VT.

```mermaid
flowchart LR
    VT1[Termostaty VT] -- vtherm_api --> Z[zones.py]
    Z --> R[runtime.py]
    R <--> C[core/: reguły]
    R --> B[vt_boundary.py]
    B <-- pytanie i odpowiedź --> VT2[Kocioł centralny VT]
    VT2 -- polecenia --> K[Kocioł]
    R --> E[Encje, naprawy, diagnostyka]
    R --> D[Kafelki i zakładka w VTherm Dashboard]
    R --> L[Karty na własnych dashboardach użytkownika]
```

Całość trzyma się na pięciu zasadach:

- **Czysta logika w `core/`.** Każda reguła, która o czymś decyduje, to zwykły Python bez importów
  HA: wchodzą stan, dane, parametry i czas, wychodzą nowy stan i wynik. Ten sam rdzeń działa w
  testach jednostkowych, w symulatorze i w HA. Pilnuje tego `tests/core/test_core_isolation.py`.
- **Dwoje drzwi do VT, oba przez `vtherm_api`.** `zones.py` czyta strefy, `vt_boundary.py` rozmawia
  z kotłem centralnym. Własnych modułów VT wtyczka nigdy nie importuje. Jednego i drugiego pilnuje
  `tests/test_layout.py`.
- **Wtyczka niczym nie steruje sama.** Odpowiada, gdy VT pyta, i prosi VT o ponowną decyzję, gdy VT
  nie ma najnowszej odpowiedzi. Jej jedyny zapis to liczba aktywnych urządzeń w VT, ustawiana na 1
  po potwierdzeniu przez użytkownika w naprawie.
- **Trzy odpowiedzi.** Grzać, nie grzać albo brak odpowiedzi. Przy braku odpowiedzi decydują własne
  progi VT, więc awaria wtyczki prowadzi z powrotem do tego, co VT robi bez niej.
- **Co nieznane, to nie prosi.** Strefa, której nie da się odczytać, nic nie dodaje do wezwania i
  nikogo nie wstrzymuje. Wartość brakująca, błędna albo nieskończona jest nieznana; nigdy nie
  oznacza pełnego zaworu ani zimnego pokoju.

## 2. Struktura repozytorium

```text
custom_components/vtherm_zone_boiler_demand/   integracja (strona HA)
├── core/                                        czysta logika, bez importów HA
├── llm.py                                       narzędzia dla asystentów AI, tylko do odczytu
├── translations/                                en.json (źródło) i pl.json
└── frontend/                                    zbudowane moduły (dashboard, karty) i ich licencje
frontend/                                        ich źródło (TypeScript, Lit, Vite)
├── src/                                         kafelki, strony zakładki, wykres, karty
├── translations/                                własne teksty modułów
├── tests/                                       testy jednostkowe
└── e2e/                                         kafelki w prawdziwym VTherm Dashboard i karty, w przeglądarce
tests/                                           testy: core/, sim/ i strona HA
sim/                                             symulator domów, kotła i reguły VT
scripts/                                         skrypty pomocnicze
├── env.sh                                       uruchamia polecenie z narzędziami i pamięcią podręczną w projekcie
├── vendor.sh                                    pobiera wydane źródła VT do testów
├── bootstrap_node.sh                            wkłada Node.js do .tools/
├── bootstrap_browser.sh                         wkłada Chromium bez okna do .tools/
├── bootstrap_dashboard.sh                       wkłada wydanie VTherm Dashboard do .tools/
├── brand.py, readme_images.py                   rysują ikony i diagramy dokumentacji
├── ci_select.py                                 decyduje, co uruchamia workflow testów
└── release.py                                   sprawdza tag wydania i przygotowuje wydanie na GitHubie
.github/                                         workflowy, środowisko testów, reguły gałęzi
docs/                                            dokumentacja, jeden folder na język
├── en/                                          angielski, język główny
├── pl/                                          polski: każdy aktualny dokument, ten sam układ
└── images/                                      obrazki wspólne dla wszystkich języków
```

`.tools/`, `.venv/`, `.tmp/` i `vendor/` powstają na każdym komputerze osobno i nie ma ich w
repozytorium.

## 3. Zadania komponentów

### Reguły (`core/`)

| Moduł | Co robi |
|---|---|
| `reading.py` | Zamienia surowe wartości strefy (`ZoneRaw`) na to, co wiedzą o niej reguły (`ZoneInput`), z pierwszym znalezionym problemem: niepodłączona, niegotowa, tryb nieznany, za stara, zatrzymana przez zabezpieczenie VT |
| `zone.py` | Co robi jedna strefa, niezależnie od mechanizmu: czy chce ciepła, czy jej zawór lub przekaźnik liczy się jako otwarty, czy przekaźnik ma przerwę, ile brakuje jej do nastawy, czy jej termometr milczy (`step_zone`) |
| `house.py` | Decyzja domu ze wszystkich stref: udział każdej strefy według jej mechanizmu, suma, start i jego cofnięcie, kto jest w wezwaniu i kto je podtrzymuje oraz grzanie (`decide`) |
| `held_off.py` | Czy encja wstrzymuje ogrzewanie: wstrzymuje tylko „włączona”, a wstrzymanie, którego encji nie da się odczytać, trwa jeszcze `UNREADABLE_S`, 2 minuty |
| `answer.py` | Odpowiedź w czasie: jak długo obowiązuje, kiedy po przerwie wtyczka znów może odpowiadać, kiedy trzeba ponownie poprosić VT |
| `compare.py` | Odpowiedź obok tego, co zdecydowałyby progi VT, w minutach i w okresach |
| `rogue.py` | Oznaczenie strefy, która wciąż prosi o ciepło |
| `never.py` | Oznaczenie strefy, która nigdy nie może wezwać kotła |
| `persist.py` | Jak długo warunek musi trwać, zanim naprawa się pojawi albo zniknie |
| `heat.py` | Czy grzejniki nie dostają ciepła z kotła, ustalone z pytań VT, pompy i zegara |
| `history.py` | Ostatnie 24 godziny jako punkty, razem z przerwami, na wykres |
| `params.py` | Każdy parametr: wartość domyślna, uzasadnienie, zakres i sprawdzenia |

**Co robi strefa.** `step_zone` nic nie wie o mechanizmie. Mówi, czy strefa chce ciepła, czy zawór lub
przekaźnik zgłoszono jako otwarty i od jak dawna oraz czy przekaźnik ma fazę „wyłączony”, którą można
przetrzymać. Strefa bez świeżej temperatury jest niepewna: nie ma udziału ani miejsca w wezwaniu.

**Decyzja domu.** `decide` sumuje strefy każdego mechanizmu osobno i tych dwóch sum nigdy nie dodaje.
Według temperatury udział strefy to jej niedogrzanie przez jej własny próg, który wynika z jej mocy wobec
mediany stref; suma równa 1 rozpoczyna wezwanie. Według mocy strefa prosi o prośbę razy swoją moc, w
watach; suma równa progowi mocy VT rozpoczyna wezwanie. Każda z sum potrzebuje strefy, której zawór jest
zgłoszony jako otwarty. Strefa z własnymi watami też je rozpoczyna, gdy o nie poprosi; strefa, która nie
może wołać sama, dokłada najwyżej tyle, ile pozostałe jej mechanizmu. Po starcie wezwanie jest jedno dla
domu: cofa się, dopóki kocioł nie pracował, i trwa, aż strefy, które je trzymają, mają dość. Według
temperatury każda strefa trzyma je do swojego końca. Według mocy strefy, które się liczą, trzymają je razem,
dopóki ich suma nie spadnie poniżej progu minus `hysteresis_w`, a strefa z własnymi watami, dopóki nie prosi
o mniej niż one minus tyle samo; każde z nich dopiero, gdy w wezwaniu osiągnęło swój start, i znów, gdy było poniżej swojego końca. Przekaźnik w
przerwie zachowuje miejsce w wezwaniu, ale jego waty niczego nie trzymają. Gdy nie trzyma ani jedno, ani drugie, strefa według mocy tylko grzeje się przy okazji:
dla innych jest tak, jakby nie było jej w wezwaniu. Liczy się każda prośba powyżej 0. „Grzać” jest dawane
w jednym miejscu, tylko dopóki woda ma drogę. Gdy ogrzewanie jest wstrzymane
(`held_off`), „grzać” staje się „nie grzać” z własnym powodem; udziały, sumy i wezwanie liczą się jak bez
tego, a decyzja progów VT zostaje nietknięta. Ten powód stoi wszędzie tam, gdzie potrzeby stref
wystarczają do startu, i to dość długo, albo wezwanie trwa, także gdy żaden zawór nie jest otwarty. Każda decyzja nazywa udział w
niej każdej strefy (`ZoneShare`), a teksty na ekranie powstają wyłącznie z tych kodów.

**Oznaczenia** (`rogue.py`, `never.py`) mówią użytkownikowi o strefie. Nie zmieniają żadnej decyzji.

### Odczyt stref VT (`zones.py`)

- Rejestruje jedną fabrykę menedżerów funkcji w obiekcie API, który VT przechowuje dla siebie.
  Nigdy nie tworzy tego obiektu. VT przekazuje potem każdy termostat, a wtyczka trzyma po jednym
  łączu na termostat (`ZoneLink`).
- Strefa to termostat, który w VT ma zaznaczone, że używa go kocioł centralny, jest włączony i ma
  włączoną encję climate. Pozostałe są tylko wymieniane.
- `read_zone` czyta widok działającego termostatu, nie stan encji: tryb i powód wyłączenia,
  zapotrzebowanie, temperatury i wiek pomiaru, czy grzejnik jest czynny, opóźnienie zabezpieczenia VT.
  Moc, to, czy termostat podaje zapotrzebowanie jako liczbę, i cykl przekaźnika pochodzą z wpisu VT dla
  termostatu.
- Łącze niczego nie dodaje do VT. Każda metoda łapie każdy wyjątek, mówi VT „bez zmian” i tylko
  zamawia ocenę na później: wtyczka nigdy nie liczy wewnątrz wywołania VT.

### Kocioł centralny VT (`vt_boundary.py`)

- `BoilerDecider` to obiekt, który VT pyta. Odpowiada z pamięci, bez odczytów i zapisów, i
  zapamiętuje, co VT przekazał: co zdecydowałyby progi VT i jakie polecenie VT wysłał ostatnio.
- `DeciderRegistration` rejestruje go (`register_central_boiler_decider`), prosi VT o ponowną
  decyzję (`request_central_boiler_decision`) i go wyrejestrowuje. O tym, że działający VT nie umie
  zapytać wtyczki, mówi tylko typowany błąd biblioteki; sama obecność metody niczego nie dowodzi.
- VT ma jedno miejsce na taką wtyczkę. Innej, która już tam jest, wtyczka nie zastępuje ani nie
  przejmuje po niej miejsca.
- `read_central` czyta, czy ustawione są oba polecenia kotła, opóźnienie załączenia VT (czas, jaki
  dostają zawory na otwarcie) i jego dwa progi. Próg mocy podaje też w watach, według jednostki encji VT
  (W albo kW), dla stref według mocy. `set_count_threshold` to jedyny zapis wtyczki.

### Pętla (`runtime.py`)

`ZbdRuntime` trzyma stany stref i domu, ocenia, przechowuje ostatni wynik (`Snapshot`), daje
polecenie VT i powiadamia słuchaczy. Próg mocy VT, jego opóźnienie załączenia i moce stref czyta przy
każdej ocenie; ostatnie odczytane obowiązują, dopóki nie da się ich odczytać. Stan encji, która wstrzymuje ogrzewanie, czyta przy każdej ocenie `held_off.py`, a prowadzi go
`core/held_off.py`. `ControlView` mówi jednym
słowem, czy VT idzie za wtyczką: `active`, `waiting`, `unsupported`, `taken` albo `not_configured`. Jedną
ocenę krok po kroku opisuje [rozdział 4](#4-jedna-ocena).

### Ustawienia (`options.py`, `config_flow.py`, `settings_api.py`, `units.py`)

- `options.py` to jedyna tabela ustawień: która strona pokazuje które pole, jego jednostka i krok, kiedy
  jest widoczne (warunki `visible`), co jest odrzucane, co się zapisuje. Wartości domyślne i zakresy
  pochodzą z `core/params.py`. Nie importuje HA.
- `config_flow.py` rysuje z tej tabeli konfigurację i opcje: stronę „Dom”, listę stref i stronę każdej
  strefy. Nic się nie zapisuje przed „Utwórz” albo „Zapisz i zakończ”.
- `settings_api.py` podaje te same strony zakładce w dashboardzie, tylko administratorom. Strona
  zapisuje się cała albo wcale, a zapis zrobiony z ustawień, które od tego czasu się zmieniły, jest
  odrzucany. Każda strefa ma jeden
  wpis, a zapis strefy przepisuje ten wpis i nie rusza pozostałych.
- `units.py` to jedyne miejsce, które zna jednostkę temperatury użytkownika. Wewnątrz różnica jest
  zawsze w kelwinach.
- Encja, która wstrzymuje ogrzewanie, jest zapisana jako `"held_off": {"entity_id": ...}`, tylko gdy
  jest wybrana. Zakładka ją pokazuje, dopiero gdy jest wybrana, i nie może jej zmienić.

### Co użytkownik widzi w HA

| Moduł | Co robi |
|---|---|
| `entity.py` | Podstawa encji i jedyne miejsce, które zamienia wynik na stany i atrybuty; tu waty są zaokrąglane do całych |
| `binary_sensor.py` | Wezwanie do grzania: odpowiedź, którą dostaje VT; „Brak ciepła z kotła” |
| `heat.py` | `HeatWatch`: podaje regule z `core/heat.py` pytania VT, encję pompy i zegar, dla czujnika „Brak ciepła z kotła” |
| `sensor.py` | Zgodność z regułą VT, dwa liczniki minut, stan każdej strefy: czy potrzebuje ciepła, jej mechanizm, waty i własny próg |
| `issues.py` | Naprawy: `IssueWatcher` czyta każdy warunek po każdej ocenie i pokazuje naprawę albo ją usuwa po jej czasie |
| `repairs.py` | Dwie naprawy z przyciskiem: oba progi VT wyłączone oraz strefa, która wciąż prosi |
| `diagnostics.py` | Plik diagnostyki, bez nazw stref i identyfikatorów encji |

Encje strefy pojawiają się, gdy kocioł centralny VT zaczyna ją liczyć, i znikają, gdy przestaje. Ich
wpisy w rejestrze zostają, więc wracają te same encje.

### VTherm Dashboard i karty (`dashboard.py`, `cards.py`, `websocket_api.py`, `history.py`, `frontend/`)

- `dashboard.py` udostępnia zbudowany moduł i zgłasza go przez API VT (`register_ui_plugin`). Bez
  dashboardu nic się nie dzieje. Odmowa trafia raz do dziennika i nigdy nie przerywa pracy.
- Moduł ma trzy kafelki: dla domu, dla wszystkich stref i dla każdego termostatu, oraz zakładkę ze
  stronami Podgląd i Ustawienia. Kafelki zajmują miejsca własnych kafelków dashboardu dla kotła i dla
  podsumowania termostatów.
- `cards.py` udostępnia drugi moduł, z trzema kartami na własne dashboardy użytkownika. Dopóki wtyczka
  działa, interfejs HA ładuje go na każdej stronie (`add_extra_js_url`); zatrzymanie wtyczki zabiera ten
  adres. Nie potrzebuje VTherm Dashboard ani API VT. Adres każdego modułu ma skrót jego treści, więc
  przeglądarka nigdy nie trzyma starej kopii.
- Wskaźnik, wykres i lista stref to ten sam kod w zakładce i w kartach.
- Moduły używają czterech poleceń WebSocket; karty tylko dwóch pierwszych:

| Polecenie | Kto może pytać | Co daje |
|---|---|---|
| `vtherm_zone_boiler_demand/dashboard` | każdy zalogowany użytkownik | to, co teraz pokazują encje i naprawy, z tym, jak blisko startu jest każdy mechanizm, progiem mocy VT, histerezą i tym, gdzie kończy się wezwanie według mocy, oraz mechanizmem, udziałem albo watami, mocą, własnym progiem, temperaturą i nastawą każdej strefy w jednostce HA |
| `vtherm_zone_boiler_demand/history` | każdy zalogowany użytkownik | ostatnie 24 godziny na wykres |
| `vtherm_zone_boiler_demand/settings` | administratorzy | strony ustawień z tekstami, wartościami i zakresami |
| `vtherm_zone_boiler_demand/settings/save` | administratorzy | zapisuje jedną stronę albo mówi, co jest w niej źle |

- Pierwsze trzy tylko czytają i nigdy nie uruchamiają oceny, więc żadna liczba otwartych stron nie
  wpłynie na grzanie.
- Co nieaktualne, nie jest pokazywane jako aktualne: po nieudanej ocenie albo gdy wynik jest za
  stary, odpowiedź nie zawiera żadnej strefy ani liczby dotyczącej domu.

### Narzędzia dla asystentów AI (`llm.py`)

- Home Assistant zbiera cztery narzędzia z tego pliku, gdy składa zestaw narzędzi AI, dla swojego
  serwera MCP i dla asystenta głosowego z modelem językowym. Wtyczka nie ma własnego kodu MCP.
- Nic w paczce nie importuje tego modułu, więc jego błąd nie dotyka ogrzewania. Narzędzie nigdy nie
  rzuca wyjątku: zwraca wynik z błędem.
- Narzędzia są tylko w zestawie „Assist” (nowszy Home Assistant pokazuje go jako „Device control”) i
  tylko dopóki jakaś encja wtyczki jest udostępniona pytającemu asystentowi. Każde wywołanie sprawdza
  to na nowo, bo raz złożony zestaw może być jeszcze w użyciu. Serwer MCP w HA składa go od nowa przy
  każdym wywołaniu: cofniętego narzędzia tam „nie ma” („not found”).
- Każda odpowiedź ma `notes`: co znaczą jej klucze. Aplikacja AI połączona przez MCP może nigdy nie
  poprosić o tekst, który objaśnia cały zestaw.
- O tym, czy strefę wolno nazwać, w każdym narzędziu decyduje jedna reguła: VT ma teraz ten
  termostat, a jego encja climate jest udostępniona. Strefa nosi obecny tytuł z VT. Pozostałe strefy
  są tylko liczone, a ich identyfikatory nigdy nie są podawane.
- Pytanie niczego nie ocenia, niczego nie zapisuje, nie wywołuje usług i nie prosi VT o decyzję.
  Odpowiedzi pochodzą z tego, co wtyczka już ma, z tych samych funkcji co encje i komendy dashboardu.
  Narzędzia nie mają własnych wzorów reguły.
- Co nieaktualne, nie jest podawane jako aktualne, a o domu, którego nie oceniono, nie pada żadna
  liczba o strefach razem ani o wezwaniu.

## 4. Jedna ocena

`ZbdRuntime.async_evaluate` działa co 30 sekund. Poza tym rusza wkrótce po zmianie stanu encji
climate strefy, po zmianie stanu encji, która wstrzymuje ogrzewanie, po cyklu sterowania VT i gdy termostat
pojawia się lub znika, najwyżej raz na 5 sekund. Tylko początek wstrzymania nie czeka tych 5 sekund. Zmiana
progu mocy w VT nie wywołuje oceny: próg jest czytany przy następnej. Nie czeka na żaden plik ani sieć i
nigdy nie zgłasza wyjątku.

```mermaid
flowchart TD
    A[Zegar albo zdarzenie] --> B[Sprawdź rejestrację łączy stref, odczytaj ustawienia centralne VT]
    B --> C[Dla każdej liczonej strefy: read_zone, read, step_zone]
    C --> D[Oznaczenia: observe, observe_never]
    D --> E[Dom: decide]
    E --> F{Czy ta ocena mogła osądzić dom?}
    F -- tak --> G[Staje się odpowiedzią, ze swoim czasem]
    F -- nie --> H[Zostaje poprzednia odpowiedź, najwyżej 2 minuty]
    G --> I[Porównaj z progami VT, zachowaj wynik]
    H --> I
    I --> J{Czy VT ma tę odpowiedź i za nią idzie?}
    J -- nie --> K[Poproś VT o ponowną decyzję]
    J -- tak --> L[Encje, naprawy, wykres]
    K --> L
```

- **Wszystko albo nic.** Najpierw liczy się wszystko, a zachowuje dopiero wtedy, gdy nic już nie
  może zawieść. Ocena, która zgłosiła wyjątek, zostawia każdy stan bez zmian, a błąd trafia do
  dziennika raz na serię awarii.
- **Która ocena się liczy.** Nie ta, która zgłosiła wyjątek, nie ta, w której nie da się użyć
  własnych ustawień lub zegara wtyczki, i nie ślepa, czyli taka, w której VT nie przyjmuje łączy
  wtyczki albo nie da się odczytać żadnej liczonej strefy. Termometr, który zamilkł, to nie ślepota:
  ta strefa się nie liczy, a pozostałe są oceniane; gdy milczą wszystkie, odpowiedź brzmi „nie grzać”.
- **Czy kocioł pracował**, wynika z pytań VT, które niosą polecenie wysłane przez VT wcześniej. Mówi to
  rdzeniowi, czy wezwanie można jeszcze cofnąć.
- **„Grzać” po „nie grzać”** pada dopiero, gdy VT przyjął to „nie grzać”, żeby VT odliczył opóźnienie
  załączenia od początku. Dopóki VT nie ma kotła centralnego, niczego nie przyjmuje, więc nowe
  „grzać” nie pada.
- **Odpowiedź, której nie dało się ocenić,** zostaje „grzać” tylko wtedy, gdy kocioł pracuje, a
  ogrzewanie nie jest wstrzymane; inaczej to „nie grzać”, a rdzeń się o tym dowiaduje.
- **Gdy ogrzewanie jest wstrzymane,** odpowiedź nie jest porównywana z progami VT, a ten czas nie liczy
  się żadnej strefie ani jako praca, ani jako proszenie (`rogue.py`).
- **Jak długo obowiązuje odpowiedź.** `ANSWER_MAX_AGE_S`, 2 minuty, mierzone w chwili pytania VT.
  Potem odpowiedzi nie ma, a wtyczka odpowiada znowu dopiero, gdy udane oceny trwają przez
  `RECOVER_S`, 3 minuty. Pierwsza po starcie odpowiada od razu.
- **Kiedy wtyczka prosi VT o ponowną decyzję.** VT decyduje tylko wtedy, gdy coś zmieni się po jego
  stronie. Dlatego po każdej ocenie, także nieudanej, wtyczka prosi VT o ponowną decyzję w trzech
  przypadkach: VT dostał ostatnio inną odpowiedź, VT został przeładowany albo ostatnie znane
  polecenie VT wciąż różni się od odpowiedzi po 90 sekundach (`FOLLOW_MARGIN_S`), a przy starcie
  jeszcze po opóźnieniu załączenia VT. VT zadaje wtedy swoje pytanie jak zawsze.
- **„Brak ciepła z kotła” działa obok.** `HeatWatch` dowiaduje się o każdym pytaniu VT w następnym obrocie
  pętli zdarzeń i ma własny zegar. O nic nie prosi VT i nic nie zmienia w odpowiedzi. Pytanie VT niesie
  polecenie wysłane przed nim, więc start jest tylko założony, dopóki nie potwierdzi go późniejsze pytanie;
  start, którego VT w końcu nie wysłał, zostawia dawne liczenie bez zmian.
- **Po decyzji.** Encje, naprawy i zapis do wykresu to słuchacze. Ten, który zawiedzie, trafia do
  dziennika i nie zatrzymuje ani pozostałych, ani odpowiedzi.

## 5. Cykl życia

**Uruchomienie** (`async_setup_entry`). Kolejność ma znaczenie, bo rejestracja sprawia, że VT od
razu decyduje:

1. Ustawienia są czytane z opcji. To, którego nie da się użyć, wraca do wartości domyślnej, a
   naprawa o tym mówi.
2. Pętla odtwarza sumy, rejestruje łącza w VT i robi pierwszą ocenę.
3. Ruszają: `HeatWatch` czujnika „Brak ciepła z kotła”, encje i naprawy. Gdy `HeatWatch` zawiedzie, wtyczka
   działa bez tego czujnika.
4. Wtyczka zgłasza się do decyzji: od tej chwili VT ją pyta.
5. Na końcu ruszają moduł dashboardu, moduł kart, zapis 24 godzin i polecenia ustawień. Cokolwiek tam zawiedzie,
   trafia do dziennika i nie rusza ogrzewania.

Gdy zawiedzie krok przed czwartym, pętla się zatrzymuje i nic nie zostaje zarejestrowane. Brak VT to
nie awaria: wtyczka działa, mówi o tym i rejestruje się, gdy VT się pojawi.

**Zmiana ustawień** działa w pracującej pętli, bez przeładowania: liczniki czasu stref i rejestracja
w VT zostają.

**Restart HA.** Nic nie czeka na wszystkie strefy: każda liczy się, gdy tylko zostanie odczytana.
Otwarcie zaworu liczy się od pierwszego zgłoszenia, więc pracujący kocioł jest raz zatrzymywany i nie
ma grzania przez opóźnienie załączenia VT.

**Przeładowanie VT.** VT przekazuje termostaty od nowa, a wtyczka dostaje nowe łącza. Potem prosi VT
o ponowną decyzję.

**Zatrzymanie, wyłączenie, usunięcie.** Najpierw znikają encje, potem zatrzymuje się pętla: wtyczka
wyrejestrowuje się z VT, więc od razu decydują progi VT, a sumy zostają zapisane. Gdyby encje nie
dały się usunąć, pętla pracuje dalej, a VT nadal pyta; wtyczka wyłączona albo usunięta
wyrejestrowuje się z VT w każdym przypadku. Przeładowanie zostawia naprawy następnemu startowi,
wyłączenie je kasuje, a usunięcie kasuje też zapis 24 godzin.

## 6. Stan trwały

| Co | Gdzie | Kiedy zapisywane |
|---|---|---|
| Ustawienia, z jednym wpisem na strefę | opcje wpisu konfiguracji | przy „Zapisz i zakończ” i przy zapisie w zakładce |
| Sumy obu oznaczeń i porównania z VT | magazyn HA, `vtherm_zone_boiler_demand.checks` | najwyżej co 10 minut i przy zatrzymaniu |
| Ostatnie 24 godziny na wykres | magazyn HA, `vtherm_zone_boiler_demand.<wpis>.history` | najwyżej co 10 minut i przy zatrzymaniu |

- **Opcje** trzymają tylko to, co różni się od wartości domyślnych, w jednostkach rdzenia.
  Ustawienie, którego nikt nie ruszał, idzie za wartością domyślną, gdy aktualizacja ją poprawi.
  Mechanizm strefy zapisuje się zawsze. Nieznany klucz obok nich zostaje bez zmian i nie jest
  czytany; nieznane ustawienie we wpisie znika przy następnym zapisie.
- **Sumy** odtwarzają się część po części: ta, której nie da się odczytać, zaczyna od nowa, a
  pozostałe zostają.
- **Zapis 24 godzin** ma najwyżej jeden punkt na minutę, a oprócz tego każdą zmianę wezwania, i nigdy
  nie więcej niż 3000. Czas, którego nikt nie obserwował, to przerwa, a nie zero. Uszkodzony plik
  może co najwyżej opróżnić wykres. Plik w starszym formacie jest odrzucany i wykres zaczyna się od nowa.
- **Nie zapisuje się nic, co decyduje.** Otwarcia, wezwanie i liczenie
  czujnika „Brak ciepła z kotła” zaczynają się od nowa przy każdym starcie, więc żaden stary stan nie uruchomi ani nie podtrzyma kotła. Nagłe
  przerwanie pracy zabiera najwyżej 10 minut sum i wykresu.
- Z tych trzech tylko zapis 24 godzin zawiera nazwy stref.

## 7. Testowanie

1. **Testy rdzenia** (`tests/core/`): zwykły pytest, bez HA, bez sieci. Zmiana w `core/` zaczyna się
   tutaj.
2. **Testy strony HA** (`tests/`): HA działa wewnątrz procesu testów, bez instancji i bez sieci. VT
   udaje `tests/vt_fakes.py`; `tests/test_with_vt.py` uruchamia wtyczkę obok prawdziwego, wydanego
   VT, pobranego po commicie wydania.
3. **Moduły dashboardu i kart** (`frontend/`): ich testy jednostkowe, typy, kafelki i strony w
   prawdziwym VTherm Dashboard oraz karty na własnej stronie, w przeglądarce bez okna.
   `tests/test_frontend.py` sprawdza, że zbudowane moduły zgadzają się ze źródłem.
4. **Testowy Home Assistant**: scenariusze nazwane w pull requestach, wykonywane przed wydaniem.

`tests/test_llm.py` sprawdza też, że strefa, która nie jest udostępniona, nie pojawia się z nazwy w
odpowiedzi żadnego narzędzia, i że pytania niczego nie zmieniają.

Każde wejście ma też testy negatywne: zły typ, poza zakresem, nie liczba, brak, za stare, sprzeczne.
Sprawdzają, co zrobiłby dom, a nie tylko to, że nic się nie wywróciło.

**Symulator** (`sim/`, `python -m sim.run`) prowadzi ogólne domy, kocioł i regułę VT przez zmyśloną
pogodę, z prawdziwym rdzeniem wtyczki w środku, i mierzy komfort, starty i zbędne grzanie. To, według czego
oceniany jest przebieg, zawiera `sim/criteria.py`. Model VT powstał z udokumentowanego zachowania VT.
Nie ma w nim żadnego prawdziwego domu.

**Strażnicy repozytorium** pilnują zasad opisanych wyżej: `test_layout.py` (jak wtyczka sięga do VT,
żadnego innego zapisu), `test_translations.py` (te same klucze w każdym języku), `test_docs.py`
(odnośniki i te same nagłówki w obu językach), `test_release.py` i `test_ci_select.py` (wydanie i
sprawdzenia na GitHubie).

**Uruchamianie sprawdzeń.** U siebie uruchamiaj tylko to, czego dotyczy zmiana; pull request
uruchamia każdy test raz, na najnowszym i najstarszym obsługiwanym HA. Każdy moduł ma co najmniej
95 % pokrycia razem z rozgałęzieniami, a konfiguracja i opcje 100 %. Polecenia są w
[`CONTRIBUTING.md`](../../../CONTRIBUTING.md), „Before a pull request”.

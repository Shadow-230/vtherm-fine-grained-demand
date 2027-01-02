[English version](../../en/development/plan.md)

# Plan rozwoju

Ten plik to jedna tablica pracy projektu: co jest zrobione, co jest w budowie i co zostało do
zrobienia, każdy wiersz z jego planem. Znaczniki ✅ w samym planie to szczegóły jednego wiersza.
Plany są po angielsku.

Status: aktualny.

**W skrócie:** wersja 0.1 jest wydana. Jej sprawdzenia na testowym Home Assistant z Versatile Thermostat
14.0.0 przeszły, a dobowa praca ze SmartPI jeszcze trwa; co znajdzie, zostanie poprawione. Po niej nowych funkcji nie planujemy. Wcześniejsze pomysły odpadły; dlaczego, mówi część „Odrzucone”.

## W pracy

| Kod | Co | Stan | Czeka na | Plan |
|---|---|---|---|---|
| P6 | Testy na testowym Home Assistant, według scenariuszy z pull requestów | Wszystkie wykonane sprawdzenia przeszły, z Versatile Thermostat 13.0.2, 13.1.0, 14.0.0-beta1 i 14.0.0. Reguła trzeciej bety przeszła tam 29.12.2026: wołanie według mocy, oba mechanizmy w jednym domu, próg mocy wyłączony, poza zasięgiem i zmieniony, granice ustawień, panel i karty. 30.12.2026 przeszedł też jej koniec w watach, z histerezą, wskaźnikiem i nową linią na wykresie, ustawianie wielu stref naraz w przeglądarce i aktualizacja z trzeciej bety. 1.01.2027, z Versatile Thermostat 14.0.0-beta1, przeszły: pomocnik „przełącznik logiczny”, który wstrzymuje ogrzewanie, także usunięty w trakcie wstrzymania, wstrzymanie dłuższe niż godzina, wyłączona głowica, której zawór zgłasza otwarcie, i wiersz „Teraz grzeją” na kafelku domu. 2.01.2027, z Versatile Thermostat 14.0.0, przeszły też: `binary_sensor` i `switch`, które wstrzymują ogrzewanie, encja, która je wstrzymuje, gdy jest niedostępna, ponowne uruchomienie Home Assistanta w trakcie wstrzymania, głowica, którą wyłączono albo która stała się niedostępna (stan ustawiony ręcznie), gdy kocioł grzał dla jej strefy, oraz oba kafelki i „Przegląd” wtyczki w VTherm Dashboard 0.6.0. Wcześniejsza postać reguły przeszła ze strefami o różnej mocy, zaworami, które otwierają się częściowo, aktualizacją z drugiej bety i narzędziami dla asystentów AI; ze SmartPI około dwóch godzin, bez błędu. Złe były tam tylko słowa przy strefie, której głowicę wyłączono albo której głowica stała się niedostępna, gdy kocioł grzał dla niej według temperatury: już poprawione, a nowe słowa były tam dobre. Trwa: dobowa praca według mocy ze SmartPI i Versatile Thermostat 14.0.0, do 3.01.2027, która pokaże też, czy histereza 50 W wystarcza, gdy prośby stref się wahają. Jeszcze niesprawdzone: długa praca według mocy z Auto TPI, strefy według mocy bez podanej mocy, czujnik mocy w kW, temperatury w °F, klikanie w pozostałych ustawieniach w przeglądarce, strona „Ustawienia” wtyczki w VTherm Dashboard 0.6.0, termostat, który nie podaje, o ile prosi, odmowa wtyczce przez Versatile Thermostat, narzędzia AI z watami, z prawdziwym modelem językowym i głosem | koniec długiej pracy ze SmartPI | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P6 |
| DOC | Dokumentacja wersji 0.1: README, przewodnik, dokumentacja techniczna, mapa dokumentacji, ta tablica | Wszystkie opisują wydaną wersję 0.1; trzeba jeszcze dodać wynik długiej pracy z P6 | P6 | — |

## Do zrobienia

| Wydanie | Kod | Co | Plan |
|---|---|---|---|
| 0.1.1 | — | Poprawki, jeśli testy z P6 albo zgłoszenia użytkowników coś znajdą | — |

## Odrzucone

Pomysły, które stały na tej tablicy i nie powstaną. Zgłoszenia użytkowników mogą któryś przywrócić.

| Co | Dlaczego |
|---|---|
| Progi, które same się dostrajają | Według temperatury próg każdej strefy już wynika z jej mocy. Według mocy progi ustawiasz sam, w watach: próg mocy w Versatile Thermostat i, jeśli chcesz, własny próg strefy |
| Powiadomienie, gdy wezwanie kotła zmienia się zbyt często | Przyczyna w większości zniknęła: przy ustawieniach domyślnych wezwanie kończy się trochę dalej, niż się zaczęło. Każde wezwanie widać na wykresie ostatnich 24 godzin, a przewodnik mówi, [co zmienić](../user-guide/user-guide.md#125-jak-dobrać-próg), gdy jest ich za dużo |
| Mniej startów dla strefy na przekaźniku z cyklem około 10 minut | Lepiej pomaga dłuższy cykl: w symulatorze, z regułą wcześniejszej bety i przy -8 °C na dworze, grzejniki uruchamiały kocioł 69 razy na dobę przy 10 minutach i 32 razy przy 30, a w pokojach było cieplej. Przewodnik radzi [30 minut dla każdego przekaźnika](../user-guide/user-guide.md#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia) |
| Pomijanie opóźnienia załączenia w Versatile Thermostat, gdy decyduje wtyczka | To opóźnienie jest teraz czasem na otwarcie zaworów. Bez niego wtyczka musiałaby sama na nie czekać, a Versatile Thermostat musiałby się zmienić |
| Specyfikacja jako osobny dokument (DOC-2) | README mówi, co wtyczka robi, a czego nie, [dokumentacja techniczna](../technical/technical.md), jak jest zbudowana, a [wyniki symulatora](../technical/simulator-results.md), skąd wzięły się wartości |

## Zrobione

Od najnowszych. Wszystko jest w wersji 0.1.0.

| Wydanie | Kod | Co | Plan |
|---|---|---|---|
| 0.1 | — | [Wersja 0.1.0](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0), 2027-01-02, pełne wydanie: potrzebuje Versatile Thermostat 14.0.0, pierwszego zwykłego wydania, które umie zapytać wtyczkę o kocioł | — |
| 0.1 | — | Strefa z wyłączoną głowicą mówi o tym wprost, zamiast wskazywać zawór; wiersz „Teraz grzeją” na kafelku domu idzie za własnym znacznikiem Versatile Thermostat | — |
| 0.1 | HOLD | Encja może wstrzymać ogrzewanie: dopóki jest włączona, wtyczka nie woła kotła; idą za tym powód, dwie naprawy i statystyki. Zbudowane na polecenie właściciela | — |
| 0.1 | — | [Drugi kandydat do wydania](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-rc.2), 2026-12-31: według mocy wezwanie trzymają tylko strefy z otwartym zaworem | — |
| 0.1 | — | Według mocy wezwanie trzymają tylko strefy z otwartym zaworem, tak jak tylko one je zaczynają: przekaźnik w przerwie nie dodaje watów | — |
| 0.1 | — | [Pierwszy kandydat do wydania](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-rc.1), 2026-12-30: wezwanie według mocy, które kończy się w watach, wiele stref ustawianych naraz i strefa, której głowice są wszystkie wyłączone albo niedostępne: z pierwszą betą Versatile Thermostat 14 nie uruchamia już kotła | — |
| 0.1 | — | Wezwanie według mocy kończy się w watach, poniżej progu mocy z Versatile Thermostat minus histereza, nowe ustawienie (50 W); liczy się każda prośba; wskaźnik w dashboardzie zawsze pokazuje, gdzie kocioł rusza. Niesymulowane | — |
| 0.1 | — | Wiele stref ustawianych naraz w ustawieniach wtyczki, grupa po grupie: zaznaczasz je i raz wybierasz, jak mają wołać kocioł | — |
| 0.1 | — | [Trzecia beta](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.3), 2026-12-29: nowa reguła wołania kotła (N) i dane dla asystentów AI (M) | — |
| 0.1 | M | Dane wtyczki dla asystentów AI: cztery narzędzia, które tylko czytają jej odpowiedź, strefy, historię i ustawienia, wyłączone, dopóki żadna jej encja nie jest udostępniona | — |
| 0.1 | N | Nowa reguła, osobna strona dla każdej strefy: strefa woła według temperatury, z tego, ile jej brakuje, i z jej mocy, albo według mocy, z watów, o które prosi jej regulator, wobec progu mocy z Versatile Thermostat. Kocioł rusza, gdy wystarczą otwarte strefy jednego mechanizmu; obu się nie dodaje. Zastępuje głosy, czasy oczekiwania i przełączniki z wierszy niżej | — |
| 0.1 | NAME | [Druga beta, pod nową nazwą](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.2), 2026-12-27: Zone Boiler Demand for Versatile Thermostat we wtyczce, jej identyfikatorach, dokumentach i repozytorium; o kotle wtyczka decyduje tak jak w pierwszej becie | — |
| 0.1 | P7 | [Pierwsza beta, pod nazwą VTherm Fine-Grained Demand](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.1), 2026-12-27: bez czekania na koniec testów z P6 i na pełne wydanie Versatile Thermostat 13.1.0 | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P7 |
| 0.1 | — | Nowe wartości domyślne po próbach z regulatorami Versatile Thermostat: zimne strefy proszą wcześniej, a prośba regulatora w ciepłych kończy się szybciej | — |
| 0.1 | L | Strefa na przekaźniku liczy się dalej przez krótkie przerwy przekaźnika, więc kocioł nie gaśnie przy każdej z nich | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P8 |
| 0.1 | K | Czujnik „Brak ciepła z kotła”: czy grzejniki nie dostają ciepła z kotła, dla regulatora takiego jak SmartPI | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P8 |
| 0.1 | J | Korekty właściciela przed pierwszą betą: prostsze ustawienia, jaśniejsze teksty, głosy, każda strefa dogrzana do nastawy, zakładka w dashboardzie z ostatnimi 24 godzinami | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P8 |
| 0.1 | G, H, I | Sterowanie: o kotle decyduje odpowiedź wtyczki, przez Versatile Thermostat; kafelki w VTherm Dashboard; przełącznik każdej strefy; bardzo zimna strefa prosi prawie od razu | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P8 |
| 0.1 | — | Nowy znak: ikony, logo i obrazki w README | — |
| 0.1 | P1.10 | Ustawienia GitHuba: gałęzie, sprawdzenia, wydanie | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P1 |
| 0.1 | G0 | Naprawa strefy, która nie jest otwarta dość długo, nie znika przy krótkich otwarciach | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P8 |
| 0.1 | F | Pierwszy przewodnik użytkownika, po angielsku i po polsku | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P5 |
| 0.1 | E1–E3 | Podstawa w Home Assistancie: odczyt stref, ustawienia, encje, naprawy, diagnostyka | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P4 |
| 0.1 | D | Symulator i pierwsze wartości domyślne na nim ocenione | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P3 |
| 0.1 | A–C | Logika decyzji strefa po strefie: prośby, otwarte zawory, wezwanie kotła, rozruch | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P2b |
| 0.1 | P1 | Szkielet: integracja, testy, sprawdzenia na GitHubie | [`plan-0.1.md`](../../en/development/plans/plan-0.1.md), P1 |

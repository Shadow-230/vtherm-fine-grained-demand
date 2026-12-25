# VTherm Fine-Grained Demand: podręcznik użytkownika

[English](../en/user-guide.md) · [Wróć do README](../../README.pl.md)

Ten podręcznik opisuje, co wtyczka robi dziś, jak ją ustawić, co pokazuje i co zrobić, gdy zgłosi
naprawę. Nazwy w cudzysłowie to dokładnie to, co Home Assistant pokazuje na ekranie.

## Co robi, a czego nie robi

Wtyczka obserwuje dom strefa po strefie. Strefa to jeden termostat [Versatile Thermostat][vt]
(VT), który liczy kocioł centralny VT. Dla każdej strefy wtyczka wylicza, czy naprawdę potrzebuje
ona kotła. Z tego wylicza, czy kocioł powinien teraz grzać, i kładzie tę odpowiedź obok tego, co
kocioł centralny VT faktycznie robi.

**Na razie wtyczka tylko obserwuje.** Niczego nie wysyła do VT ani do kotła. Ogrzewanie działa
dokładnie tak jak przed jej instalacją. Sterowanie przyjdzie później, gdy Versatile Thermostat
wyda punkt rozszerzenia, którego do tego potrzeba. Do tego czasu wtyczka pokazuje, co by
zdecydowała, więc możesz ją ocenić, zanim zacznie cokolwiek decydować.

Co zostaje po stronie innych:

- **Okna** należą do VT. Wykrywanie otwartego okna w VT wyłącza strefę; wtyczka to odczytuje i
  liczy strefę jako pominiętą.
- **Czasy kotła** (minimalny czas pracy, odpoczynek, opóźnienie przed zatrzymaniem) należą do
  Smart Boilera albo do samego kotła. Wtyczka żadnych nie ma.
- **Ciepło między strefami** to praca regulatorów samych stref (TPI i SmartPI z VT i tym
  podobne). Wtyczka nie zmienia tego, jak strefa reguluje; tylko odczytuje, ile strefa prosi.

## Czego potrzebuje Versatile Thermostat

Wtyczka działa przez VT, więc VT musi być ustawiony wcześniej:

- **Kocioł centralny** jest skonfigurowany w konfiguracji centralnej VT, razem z jego poleceniami
  (poleceniami, które włączają i wyłączają kocioł). Bez poleceń VT nie przełączy kotła.
- **Progi** kotła centralnego (liczba aktywnych urządzeń i moc) są ustawione na jeden lub więcej.
  To rezerwa VT: VT z niej korzysta, gdy wtyczka milczy, zawiedzie albo nie umie ocenić. Mniej
  niż jedno aktywne urządzenie albo moc równą zero VT traktuje jak wyłączenie. Przy obu progach
  wyłączonych VT nigdy sam nie uruchomi kotła.
- **Strefy** to termostaty, które grzeją z kotła. Zaznacz w każdym z nich kocioł centralny, w VT.
  Te termostaty to strefy wtyczki.
- **Strefę, która nigdy nie powinna uruchamiać kotła**, odznacza się w kotle centralnym w VT, nie
  we wtyczce.

Jeśli czegoś brakuje, wtyczka mówi o tym w menu ustawień i w Naprawach Home Assistanta (patrz
niżej).

## Instalacja

Wtyczkę instaluje się z jej wydań, wymienionych na
[stronie wydań](https://github.com/Shadow-230/vtherm-fine-grained-demand/releases). Dopóki ta
strona jest pusta, nie ma czego instalować. Wtyczka potrzebuje Home Assistant 2026.11.0 lub
nowszego oraz Versatile Thermostat ze skonfigurowanym kotłem centralnym.

Wybierz wydanie, a nie gałąź `main`. Gałąź nie ma pliku zip, więc pobieranie kończy się błędem.

- **Przez HACS:** dodaj to repozytorium jako repozytorium własne, typu „Integration”, potem pobierz
  wydanie. Wersje beta i kandydaci na wydanie są na liście tylko wtedy, gdy w HACS jest włączony
  przełącznik wersji testowych dla tego repozytorium. Potem uruchom Home Assistant ponownie.
- **Ręcznie:** pobierz z wydania plik `vtherm_fine_grained_demand.zip`. Rozpakuj go do
  `custom_components/vtherm_fine_grained_demand/` w folderze konfiguracji Home Assistanta, potem
  uruchom Home Assistant ponownie.

Po ponownym uruchomieniu wejdź na stronę integracji i wybierz „Dodaj integrację”.

## Ustawienia

Wtyczka ma jeden wpis dla całego domu. Dodawanie jej, a potem jej opcje pokazują to samo menu. Na
górze menu wymienia, co wtyczka znajduje w VT: że VT jest znaleziony, jego kocioł centralny, jego
progi i liczone strefy. Przejdź przez każdą część. Każda część po zatwierdzeniu wraca do menu.

- Nic nie jest zapisywane przed wyborem „Utwórz” (przy dodawaniu) albo „Zapisz i zakończ” (w
  opcjach). Zamknięcie okna porzuca zmiany.
- Zapis raz restartuje wtyczkę. Zmiana samego poziomu szczegółowości nie restartuje niczego.
- Zapisywane są tylko wartości, które zmienisz. Pozostałe idą za domyślnymi wtyczki. Każdy
  formularz pokazuje swoją bieżącą wartość, a każde pole mówi, co robi i czym grozi.
- Różnice temperatur są w kelwinach. 1 K = 1 °C różnicy. Stopnie Fahrenheita nie są przeliczane.

**Ogólne.** Poziom szczegółowości: „Prosty” albo „Zaawansowany”. Zmienia tylko to, co widzisz w
menu, nigdy sposób, w jaki wtyczka decyduje. Na poziomie zaawansowanym menu dodaje część
„Zaawansowane”. Jeśli zmieniłeś ustawienia zaawansowane, a potem wrócisz do poziomu „Prosty”,
działają dalej, choć ukryte; menu pokazuje wtedy „Ogólne (działają ukryte ustawienia
zaawansowane)”. Zaznacz „Przywróć ustawienia zaawansowane do domyślnych”, by wrócić wszystkie.
Ryzyko: Twoje strojenie przepada.

**Strefy.** „Strefy, które mogą same uruchomić kocioł”. Zaznaczona strefa liczy się podwójnie:
jej częściowe żądanie liczy się jak jedno pełne, co wystarcza, by samo wezwać kocioł przy
standardowym progu wezwania (jedno pełne żądanie). Zaznacz tylko strefę, która inaczej się nie
dogrzeje, na przykład małą strefę, której jeden próg VT nigdy nie obsługuje. Ryzyko: krótkie cykle pracy kotła przy małym obciążeniu. Każda inna strefa liczy
się raz. Lista pokazuje tylko strefy, które liczy kocioł centralny VT.

**Kiedy grzać.** Kiedy strefa, która pozostaje zimna, prosi o ciepło niezależnie od tego, co mówi
jej własny regulator:

- „Zimna strefa: niedogrzanie (K)” mówi, jak daleko poniżej nastawy musi być strefa, by zaczęło
  się ograniczone czekanie. „Zimna strefa: czekanie (min)” mówi, jak długo czeka ona na własny
  regulator. Gdy czekanie się skończy, strefa prosi w pełni, cokolwiek mówi jej zawór; kocioł
  jest nadal wzywany tylko wtedy, gdy jakaś strefa jest naprawdę otwarta (patrz [Wolne zawory
  (siłowniki termiczne) i próg otwarcia](#wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).
  Niżej i krócej: zimne strefy obsłużone szybciej, więcej startów kotła. Wyżej i dłużej: strefa
  może dłużej zostać chłodna.
- „Kryterium mocy: start od (W)” i „Kryterium mocy: stop poniżej (W)” włączają kryterium mocy VT:
  kocioł jest też wzywany, gdy otwarte strefy poniżej nastawy osiągną razem tę moc. Wartość
  stopu musi być niższa niż start. Zostaw start pusty, a kryterium jest wyłączone. Za niski start
  wzywa kocioł przy małych obciążeniach.

**Zaawansowane.** Ma trzy części.

- *Żądania i histereza.* Kiedy strefa prosi w pełni lub częściowo i kiedy przestaje. Każdy próg
  to para: zaczyna się przy swojej wartości i kończy poniżej niższej, więc żądanie nie przełącza
  się w kółko. Bliskie wartości powodują to przełączanie; bardzo niska wartość końca trzyma
  żądanie, gdy potrzeby już nie ma. Ta część ma też „Utrzymanie strefy (s)” (jak długo zmiana musi
  trwać, zanim reguła za nią pójdzie) i „Opóźnienie otwarcia (s)” (patrz następny podrozdział).
- *Wezwanie kotła i rozruch.* Kiedy żądania stref razem wzywają kocioł: pełne żądanie liczy się
  jak jeden, częściowe jak pół, a podwójnie dla strefy, która może sama uruchomić kocioł.
  „Utrzymanie domu (s)” wygładza krótkie przerwy. Po starcie VT decyduje dalej, dopóki
  każda strefa nie będzie znana przez jeden swój cykl, najwyżej tak długo, jak mówi „Najdłuższe
  ustalanie przy rozruchu (min)”. Potem decyduje jeszcze przez „Opóźnienie startowe (min)”, nawet
  gdy każda strefa się ustaliła. Opóźnienie startowe wymaga utrzymania domu powyżej zera;
  formularz o tym mówi. Długie wartości znaczą, że VT dłużej decyduje po każdym restarcie.
- *Nieaktualne dane.* Kiedy temperatura strefy jest zbyt stara, by jej ufać. Wtyczka pomija
  nieaktualną strefę w wezwaniu kotła; gdy żadnej strefy nie da się odczytać, decyduje VT. Za
  krótko: strefy, których czujniki rzadko raportują, są pomijane. Za długo: decyzje na starych
  danych.

„Wstecz” wraca z części zaawansowanej do menu głównego. Wiersze menu, które wtyczka sama
generuje (lista sprawdzeń i to, co jeszcze do zatwierdzenia), idą za językiem systemowym Home
Assistanta.

### Wolne zawory (siłowniki termiczne) i próg otwarcia

Strefa liczy się dla kotła tylko wtedy, gdy jej zawór lub przekaźnik jest naprawdę otwarty. Dzięki
temu kocioł nie jest wzywany do domu, w którym wszystkie zawory są zamknięte.

Siłowniki termiczne (małe główki na rozdzielaczu) otwierają się minutami. Dla takich stref
„Opóźnienie otwarcia (s)” w części „Zaawansowane”, „Żądania i histereza”, może wymagać dłuższej
wartości. Za krótkie: kocioł może zostać wezwany, zanim zawór się otworzy. Za długie: strefa z
krótkimi fazami „włączony” przekaźnika nigdy się nie liczy. Przy siłownikach termicznych pomaga
dłuższy cykl strefy w VT, bo każda faza „włączony” trwa wtedy znacznie dłużej niż opóźnienie
otwarcia. Dla szybkiego zaworu strefowego z napędem silnikowym lepsze jest krótsze opóźnienie.
Tekst samego pola mówi to samo: przy zerze wtyczka idzie za fazą włączenia przekaźnika.

Strefa z przekaźnikiem na krótkim cyklu VT wymaga uwagi. Domyślny cykl VT jest krótki. Przy
domyślnym opóźnieniu otwarcia taka strefa liczy się jako otwarta dopiero wtedy, gdy przekaźnik
pozostaje włączony przez całe opóźnienie, więc w każdym cyklu jest otwarta tylko krótko albo wcale.
Kocioł jest więc wzywany rzadko, a strefa może pozostać chłodna. Tak ma to działać: strefa, której
brakuje ciepła, a zawór jest zamknięty, jest zgłaszana, ale kocioł dla niej nie grzeje. Rozwiązanie
jest w VT: dla ogrzewania gazowego lub olejowego poradnik VT zaleca cykl 30–60 minut i minimalne
opóźnienie aktywacji 300 sekund. Każda faza „włączony” trwa wtedy dłużej niż opóźnienie otwarcia.
Żeby naprawa zniknęła, jedna faza „włączony” musi trwać około dwóch opóźnień, więc strefa o małym
zapotrzebowaniu może potrzebować dłuższego z tych cykli.

Jeśli strefa prosi o ciepło, ale nie jest otwarta dość długo, sprawdź też próg otwarcia jej zaworu
w VT. Naprawa „Strefa ... prosi o ciepło, ale nie jest otwarta dość długo”
wskazuje oba.

## Encje

Wtyczka tworzy jedno urządzenie, o nazwie wtyczki. Jego encje są zapisywane po każdym sprawdzeniu,
więc są niedostępne do pierwszego sprawdzenia i po zatrzymaniu wtyczki. Tylko obserwują: żadna z
nich nie jest poleceniem. Gdy ostatnie sprawdzenie wtyczki się nie powiodło, wezwanie do grzania
jest nieznane, a jego „Dlaczego” pokazuje „Ostatnie sprawdzenie wtyczki nie powiodło się”,
zgodność pokazuje „Nie porównano”, a czujniki próśb stref są nieznane i mają puste wszystkie
atrybuty.

Poniższe identyfikatory to te, które Home Assistant wygenerowałby z polskich nazw dla wpisu
wtyczki i strefy o nazwie „Strefa A”. Sprawdź identyfikatory w swoim Home Assistancie.

**Wezwanie do grzania** (`binary_sensor.vtherm_fine_grained_demand_wezwanie_do_grzania`). Czy
wtyczka by teraz grzała. Pokazuje „Grzałoby” albo „Nie grzałoby”. Pokazuje stan nieznany, gdy
wtyczka zostawia decyzję VT (na przykład przy starcie albo gdy nie umie ocenić). Atrybuty mówią,
dlaczego:

- „Odpowiedź wtyczki”: „Grzać”, „Nie grzać” albo „Decyduje Versatile Thermostat”.
- „Dlaczego”: powód, słowami.
- „Tryb”: „Tylko obserwacja (wtyczka nic nie wysyła)”.
- „Kocioł w Versatile Thermostat”: co pokazuje kocioł centralny VT („Włączony”, „Wyłączony”,
  „Nieznany”, „Niegotowy”, „Niedostępny”, „Nie znaleziono”) oraz „Stan kotła odczytany z”:
  czujnika VT, encji wybranej w naprawie albo nie wiadomo skąd.
- „Prośby (suma)” i „Kryterium mocy” („Włączone”, „Wyłączone”, „Nieużywane”).
- Strefy: „Strefy proszące o ciepło (otwarte)” z regułą dla każdej, „Strefy proszące o ciepło, ale
  nieotwarte”, „Strefy, których nie da się odczytać” i „Strefy brane pod uwagę”.

**Zgodność z Versatile Thermostat** (`sensor.vtherm_fine_grained_demand_zgodnosc_z_versatile_thermostat`).
Odpowiedź wtyczki obok kotła VT: „Zgodne”, „Versatile Thermostat grzeje, wtyczka by nie grzała”,
„Wtyczka by grzała, Versatile Thermostat nie grzeje” albo „Nie porównano”. Atrybut „Od” mówi, od
kiedy.

**Dwa liczniki minut.**

- „Czas grzania przez Versatile Thermostat, gdy wtyczka by nie grzała”: minuty, przez które kocioł
  VT grzał, choć wtyczka by nie grzała. To oszczędność, jaką wtyczka mogłaby przynieść.
- „Czas czekania strefy, gdy wtyczka by grzała”: minuty, przez które strefa czekała, choć wtyczka
  by grzała. To cena w komforcie.

Oba zachowują sumę po restartach. Każdy ma atrybuty „Liczba przypadków” i „Liczone od”. Jak je
czytać:

- VT działa na końcach cykli swoich stref i po swoim opóźnieniu aktywacji. Kilka minut przy każdej
  zmianie to więc kwestia czasu, nie błędna decyzja. Czytaj minuty razem z liczbą przypadków: dużo
  krótkich przypadków po kilka minut to kwestia czasu; kilka długich przypadków to prawdziwe
  różnice.
- Każdy zapis opcji w trakcie trwającego okresu dodaje jeden do liczby przypadków.
- Restart Home Assistanta albo wtyczki zachowuje sumy.

**Jeden czujnik prośby na strefę** (`sensor.vtherm_fine_grained_demand_prosba_strefy_strefa_a`), o
nazwie „Prośba strefy Strefa A”. Jego stan to „Brak”, „Częściowa”, „Pełna” albo „Pominięta (strefa
wyłączona lub otwarte okno)”. Jest nieznany, gdy strefy nie da się odczytać. Strefa dostaje swój
czujnik prośby, gdy kocioł centralny VT zaczyna ją liczyć. Gdy VT przestaje ją liczyć, jej
czujnik znika, a wraca, z tym samym identyfikatorem, gdy strefa jest znów liczona. Atrybuty mówią,
dlaczego: „Reguła” (która reguła kazała jej prosić), „Udział w wezwaniu kotła”, „Wstrzymana, bo”,
„Problem”, „Może sama uruchomić kocioł”, „Naprawdę otwarta”, „Zapotrzebowanie (%)”, „Niedogrzanie
(K)”, „Czeka od”, „Znana od pełnego cyklu”, „Udział czasu z pełnym zapotrzebowaniem (%)”, „Prosi o
ciepło niemal bez przerwy” i „Nigdy nie wezwie kotła”. Czujniki stref to encje diagnostyczne.
Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje;
encję można też przemianować ręcznie.

**Karta statystyk.** Liczniki minut zasilają długoterminowe statystyki Home Assistanta. Ta karta
pokazuje zmianę na dobę. Zamień identyfikatory na te z Twojego Home Assistanta.

```yaml
type: statistics-graph
title: Co wtyczka by zmieniła
chart_type: bar
period: day
days_to_show: 14
stat_types:
  - change
entities:
  - sensor.vtherm_fine_grained_demand_czas_grzania_przez_versatile_thermostat_gdy_wtyczka_by_nie_grzala
  - sensor.vtherm_fine_grained_demand_czas_czekania_strefy_gdy_wtyczka_by_grzala
```

## Naprawy

Gdy coś wymaga Twojej uwagi, wtyczka zgłasza naprawę w Naprawach Home Assistanta. Większość
napraw pojawia się dopiero wtedy, gdy ich przyczyna trwa już jakiś czas, więc krótkie zakłócenie
niczego nie zgłosi; „Części ustawień nie dało się użyć” pojawia się od razu. Naprawa znika sama,
gdy przyczyna ustąpi, z wyjątkiem „Strefa ... ciągle prosi o ciepło”, którą zamykasz sam (patrz
„Strefa, która ciągle prosi”). Naprawy strefy czekają, dopóki brakuje VT albo nie pozwala on
wtyczce odczytać swoich stref, a także gdy ostatnie sprawdzenie samej wtyczki się nie powiodło, bo
wtedy każda strefa wyglądałaby na zepsutą z tej samej przyczyny.

**Versatile Thermostat**

- „Nie znaleziono Versatile Thermostat”: VT nie jest załadowany. Zainstaluj go lub włącz.
- „Versatile Thermostat nie pozwala wtyczce odczytać swoich stref”: ta wersja VT nie przyjmuje
  połączenia wtyczki. Zaktualizuj VT i przeładuj go.
- „Nie znaleziono czujnika kotła Versatile Thermostat”: patrz „Wybór stanu kotła” niżej.
- „Kocioł centralny Versatile Thermostat nie ma polecenia”: ustaw polecenia w konfiguracji
  centralnej VT.
- „Oba progi Versatile Thermostat są wyłączone”: ustaw w VT przynajmniej jeden próg na jeden lub
  więcej.
- „Kocioł centralny Versatile Thermostat nie liczy żadnej strefy”: zaznacz kocioł centralny w
  termostatach, które grzeją z kotła.

**Strefy** (nazwa strefy jest w tytule)

- „Nie można dotrzeć do strefy ...”: przeładuj VT; napraw wpis samego termostatu, jeśli pokazuje
  błąd.
- „Strefa ... nie jest gotowa”: VT od dawna nie zgłosił jej gotowości, często to niedostępne
  urządzenie. Sprawdź jej urządzenia.
- „Strefa ...: jej dane są za stare albo nieznane”: sprawdź jej czujnik temperatury i jej stan w
  VT.
- „Strefa ... jest w trybie bezpieczeństwa Versatile Thermostat”: VT nie ufa danym strefy. Strefa
  wraca, gdy VT wyjdzie z trybu bezpieczeństwa.

Dopóki trwa któraś z tych czterech, wtyczka pomija strefę w wezwaniu kotła.

- „Strefa ... ciągle prosi o ciepło”: patrz „Strefa, która ciągle prosi” niżej.
- „Strefa ... prosi o ciepło, ale nie jest otwarta dość długo”: strefa długo prosi o ciepło, ale nie
  pozostaje otwarta na tyle długo, by kocioł ją ogrzał. Przy przekaźniku wydłuż cykl strefy w VT (patrz
  „Wolne zawory”) albo sprawdź opóźnienie otwarcia we wtyczce względem czasu włączenia przekaźnika.
  Przy zaworze sprawdź jego próg otwarcia w VT. Naprawa znika, gdy strefa pozostanie otwarta dość długo bez
  przerwy (jedna faza „włączony” trwająca około dwóch opóźnień otwarcia) albo znów będzie blisko
  nastawy.
- „Strefa ... nigdy nie może poprosić o ciepło”: jej temperatura lub nastawa jest nieznana, a
  zapotrzebowanie pozostaje niskie. Sprawdź jej czujnik i nastawę w VT.

**Wtyczka**

- „Start trwa dłużej, niż powinien”: naprawa wymienia strefy, które nie są jeszcze znane przez
  pełny cykl. Sprawdź, czy ich termostaty i urządzenia są dostępne w VT.
- „Części ustawień nie dało się użyć”: zapisane ustawienia, których nie dało się użyć, wróciły do
  domyślnych. Otwórz opcje; „Zapisz i zakończ” zapisuje wartości domyślne i naprawa znika.

### Wybór stanu kotła

Wtyczka porównuje swoją odpowiedź z tym, co robi kocioł centralny VT, więc potrzebuje własnego
czujnika kotła VT. Gdy go brakuje, najlepszym rozwiązaniem jest włączenie kotła centralnego w
konfiguracji centralnej VT: czujnik się pojawia i naprawa znika sama.

Jeśli kocioł przełącza coś innego, naprawa pozwala wskazać encję, która pokazuje, kiedy kocioł
grzeje. Musi to być czujnik binarny, przełącznik logiczny (input boolean) albo przełącznik, których
stan jest włączony, gdy kocioł grzeje, i wyłączony w pozostałym czasie. Wtyczka tylko ją czyta.
Raz się restartuje, by z niej korzystać. Formularz odrzuca encję, która nie istnieje, jedną z
encji samej wtyczki, własny czujnik kotła VT pozostawiony po wyłączeniu jego kotła centralnego
oraz encję bez bieżącego stanu. Zły wybór psuje porównanie, nigdy ogrzewanie.

Jeśli wybrana encja zostanie później usunięta albo przestanie podawać stan, naprawa wraca i
pozwala wybrać ponownie. Wybór, który działa, nie może być zmieniony w tej wersji; usunięcie
integracji go czyści. Wybieraj ostrożnie.

### Strefa, która ciągle prosi

Ta naprawa mówi, że strefa miała pełne zapotrzebowanie (jej regulator chciał w pełni otwartego
zaworu lub włączonego przekaźnika) przez niemal cały swój czas pracy w ciągu wielu godzin: ciągle
prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały
grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik),
czujnik w zimnym lub przewiewnym miejscu. Decyzja wtyczki się nie zmienia. Gdy usuniesz przyczynę, otwórz naprawę
i potwierdź, że to naprawiono: wtyczka zacznie liczyć czas strefy od zera.

## Diagnostyka

Na stronie integracji „Pobierz diagnostykę” daje plik do zgłoszenia błędu. Zawiera wersje wtyczki,
Home Assistanta i VT, ustawienia wtyczki, jej ostatnie sprawdzenie w całości, zapisane sumy minut
i stan jej napraw. Usuwa nazwy stref (mogą wskazywać osoby), każdy identyfikator encji (termostaty
VT, czujnik kotła VT i wybrana przez Ciebie encja) oraz zapisany wybór kotła. Identyfikatory wpisów
VT zostają: są losowe i pozwalają osobie, która utrzymuje wtyczkę, dopasować je do diagnostyki
samego VT.

## Ze Smart Boilerem i bez niego

Wtyczka działa ze [Smart Boilerem][sb] i bez niego. Smart Boiler dalej podąża za kotłem
centralnym VT, więc nie ma w nim nic do zmiany. Czasy kotła (minimalny czas pracy, odpoczynek,
opóźnienie przed zatrzymaniem) zostają przy Smart Boilerze. Bez Smart Boilera zostają przy
własnych układach sterowania kotła.

## Znane ograniczenia

- Wtyczka tylko obserwuje. Sterowanie przyjdzie później, gdy VT wyda swój punkt rozszerzenia.
- Wybór stanu kotła, który działa, nie może być zmieniony w tej wersji. Usunięcie integracji go
  czyści.
- Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje.
  Encję można przemianować ręcznie.
- Wiersze menu, które wtyczka sama generuje (lista sprawdzeń i to, co jeszcze do zatwierdzenia),
  idą za językiem systemowym Home Assistanta, nie Twoim.
- Różnice temperatur są w kelwinach i nigdy nie są przeliczane na stopnie Fahrenheita.
- Każde przeładowanie wtyczki, w tym każdy zapis opcji, zaczyna od nowa czas oczekiwania napraw, a
  każdy zapis w trakcie trwającego okresu dodaje jeden do liczby przypadków w licznikach.

## Usuwanie

Usuń integrację na jej stronie w Home Assistancie. Jej urządzenie i encje znikają razem z nią, a
także wybór stanu kotła. VT dalej działa na własnych progach, tak jak przed instalacją wtyczki.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler

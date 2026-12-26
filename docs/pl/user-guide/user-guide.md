[English version](../../en/user-guide/user-guide.md)

# VTherm Fine-Grained Demand — przewodnik użytkownika

Status: aktualny.

> **Na razie wtyczka tylko obserwuje.** Pokazuje, co by zdecydowała o kotle, obok tego, co robi
> Versatile Thermostat, i niczym nie steruje. Sterowanie przyjdzie z wydaniem Versatile Thermostat,
> które umie zapytać wtyczkę o kocioł; żadne do 13.0.2 nie umie.

VTherm Fine-Grained Demand to wtyczka (nie jest częścią VT ani dziełem jego autorów) do
[Versatile Thermostat][vt] (VT), integracji Home Assistanta, która prowadzi pomieszczenia domu.
Obserwuje dom strefa po strefie i wylicza, kiedy kocioł powinien grzać. Nie steruje
pomieszczeniami, zaworami ani wodą w kotle.

Ten przewodnik to pełna instrukcja używania wtyczki takiej, jaka jest dziś. Nazwy w cudzysłowie to
dokładnie to, co Home Assistant pokazuje na ekranie.

## Spis treści

1. [Wymagania](#1-wymagania)
2. [Instalacja](#2-instalacja)
3. [Szybki start](#3-szybki-start)
4. [Jak to działa](#4-jak-to-działa)
5. [Połączenie z Versatile Thermostat](#5-połączenie-z-versatile-thermostat)
6. [Bezpieczeństwo: kto kiedy decyduje](#6-bezpieczeństwo-kto-kiedy-decyduje)
7. [Naprawy](#7-naprawy)
8. [Diagram stanów odpowiedzi](#8-diagram-stanów-odpowiedzi)
9. [Encje](#9-encje)
10. [Jak często odświeżają się dane](#10-jak-często-odświeżają-się-dane)
11. [Co zostaje lokalnie](#11-co-zostaje-lokalnie)
12. [Opcje i ryzyko](#12-opcje-i-ryzyko)
13. [Przykłady automatyzacji](#13-przykłady-automatyzacji)
14. [Rozwiązywanie problemów](#14-rozwiązywanie-problemów)
15. [Znane ograniczenia](#15-znane-ograniczenia)
16. [Usuwanie](#16-usuwanie)

<a id="prerequisites"></a>

## 1. Wymagania

- **Home Assistant 2026.11.0 lub nowszy.** Wymaga go też najnowszy Versatile Thermostat (13.0.2).
- **Versatile Thermostat z ustawionym kotłem centralnym**, jak niżej.
- Biblioteka `vtherm_api`, 0.14.1 lub nowsza. Home Assistant instaluje ją z VT i wtyczką.
- **Smart Boiler** jest opcjonalny ([4.3](#43-ze-smart-boilerem-i-bez-niego)).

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
- **Moc stref**, tylko jeśli chcesz kryterium mocy: wpisz w VT moc urządzenia każdego termostatu.
  Strefa bez niej nic nie dodaje, więc bez wpisanych mocy kryterium nigdy nie wezwie kotła i nic o
  tym nie powie.

Jeśli czegoś brakuje, wtyczka mówi o tym w menu ustawień i w Naprawach Home Assistanta
([7](#7-naprawy)).

<a id="installation"></a>

## 2. Instalacja

Wtyczkę instaluje się z jej wydań, wymienionych na
[stronie wydań](https://github.com/Shadow-230/vtherm-fine-grained-demand/releases). Dopóki ta
strona jest pusta, nie ma czego instalować. Wtyczka potrzebuje Home Assistant 2026.11.0 lub
nowszego oraz Versatile Thermostat ze skonfigurowanym kotłem centralnym.

Wybierz wydanie, a nie gałąź `main`. Gałąź nie ma pliku zip.

Nazwy menu i przycisków podano po angielsku, jak w dokumentacji Home Assistanta; w polskim
interfejsie mogą brzmieć inaczej.

**Przez Marketplace**

1. Settings → **Marketplace** → **Add from link** (w prawym górnym rogu), wpisz
   `Shadow-230/vtherm-fine-grained-demand` i wybierz **Add**. Repozytorium dodane z linku wymaga
   połączenia z GitHubem; Home Assistant poprosi o nie za pierwszym razem.
2. Otwórz **VTherm Fine-Grained Demand** i zainstaluj: proponuje najnowsze wydanie. Bety i kandydatów
   do wydania proponuje dopiero, gdy włączysz wydania wstępne dla tego repozytorium.
3. Uruchom ponownie Home Assistant.

**Ręcznie:** pobierz z wydania plik `vtherm_fine_grained_demand.zip`. Rozpakuj go do
`custom_components/vtherm_fine_grained_demand/` w folderze konfiguracji Home Assistanta, potem
uruchom Home Assistant ponownie. Aktualizacje są wtedy po Twojej stronie.

Może istnieć tylko jeden wpis wtyczki: obsługuje cały dom. Po ponownym uruchomieniu przejdź przez
[szybki start](#3-szybki-start).

<a id="quick-start"></a>

## 3. Szybki start

1. **Przygotuj VT.** Ustaw kocioł centralny z jego dwoma poleceniami, zaznacz go w każdym
   termostacie, który grzeje z kotła, i zostaw włączony przynajmniej jeden z progów
   ([Wymagania](#1-wymagania)).
2. **Dodaj wtyczkę.** Ustawienia → Urządzenia i usługi → Dodaj integrację → **VTherm Fine-Grained
   Demand**.
3. **Przejdź przez menu.** Na górze menu wymienia, co wtyczka znajduje w VT. Potwierdź każdą część;
   każda wartość jest domyślnie ostrożna, a na początek wystarczy poziom „Prosty”. Dopóki nie
   potwierdzisz wszystkich, ostatni wiersz to „Konfiguracja niekompletna”; potem zmienia się w
   „Utwórz”.
4. **Wybierz „Utwórz”.** Wtyczka zaczyna obserwować. Ogrzewanie działa jak dotąd.
5. **Spójrz na wezwanie do grzania.** „Dlaczego” podaje powód odpowiedzi ([Encje](#9-encje)). Zajrzyj
   też do Napraw: wymieniają to, czego brakuje.
6. **Porównuj przez tydzień lub dwa.** Dwa liczniki minut pokazują, kiedy odpowiedź wtyczki i kocioł
   VT się różniły ([13.1](#131-karta-z-tym-co-wtyczka-by-zmieniła)).

<a id="how-it-works"></a>

## 4. Jak to działa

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

### 4.1 Kiedy wtyczka wezwałaby kocioł

- **Prośba strefy** to brak, częściowa (liczy się za pół) albo pełna (liczy się za jeden). Strefa
  prosi w pełni, gdy jej regulator chce prawie pełnego grzania albo gdy przez pewien czas brakuje
  jej ciepła do nastawy, cokolwiek mówi regulator. Prosi częściowo, gdy brakuje jej niewiele.
- **Zapotrzebowanie w procentach** podaje tylko regulator, który pracuje w procentach. Strefa bez
  niego prosi tylko z powodu temperatury.
- **Liczą się tylko otwarte strefy.** Strefa liczy się, gdy VT zgłasza jej zawór lub przekaźnik jako
  otwarty przez całe opóźnienie otwarcia.
- **Wezwanie** zaczyna się, gdy prośby otwartych stref razem sięgną progu wezwania (przy
  standardowych ustawieniach to jedna pełna prośba albo dwie częściowe), a kończy, gdy żadna
  otwarta strefa już nie prosi.
- **Moc.** Kryterium mocy VT jest wyłączone, dopóki nie ustawisz wartości startu. Sumuje otwarte
  strefy, którym brakuje ciepła do nastawy, każdą jako moc wpisaną dla niej w VT razy jej
  zapotrzebowanie, i przełącza się, gdy suma utrzyma się przez utrzymanie domu.
- **Gdy nie umie ocenić**, wtyczka zostawia decyzję VT.

Każdy próg i to, czym grozi zły, opisują [Opcje i ryzyko](#12-opcje-i-ryzyko).

### 4.2 Wolne zawory (siłowniki termiczne) i próg otwarcia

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

### 4.3 Ze Smart Boilerem i bez niego

Wtyczka działa ze [Smart Boilerem][sb] i bez niego. Smart Boiler dalej podąża za kotłem
centralnym VT, więc nie ma w nim nic do zmiany. Czasy kotła (minimalny czas pracy, odpoczynek,
opóźnienie przed zatrzymaniem) zostają przy Smart Boilerze. Bez Smart Boilera zostają przy
własnych układach sterowania kotła.

<a id="link-with-vt"></a>

## 5. Połączenie z Versatile Thermostat

Wtyczka czyta VT; niczego mu nie odsyła.

**Co wtyczka czyta.** Dla każdego termostatu, który liczy kocioł centralny VT: jego tryb,
temperaturę, nastawę, zapotrzebowanie, to, czy jego zawór lub przekaźnik jest otwarty, i jego moc.
Czyta to przez interfejs wtyczek VT. Czyta też tryb centralny VT i stan kotła centralnego VT, by
położyć obok niego własną odpowiedź.

**Co wtyczka zapisuje.** Nic: ani do VT, ani do kotła.

**Co przyjdzie ze sterowaniem.** Gdy jakieś wydanie VT będzie umiało zapytać wtyczkę o kocioł, VT
będzie pytał, wtyczka odpowiadała, a wszystkie polecenia dalej wyśle VT.

### 5.1 Wybór stanu kotła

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

<a id="safety"></a>

## 6. Bezpieczeństwo: kto kiedy decyduje

**Dziś zawsze decyduje VT.** Kocioł przełączają jego progi (liczba aktywnych urządzeń i moc),
dokładnie tak jak bez wtyczki. Nic, co robi wtyczka, ani żadna jej awaria nie zmienia Twojego
ogrzewania.

**Zostaw włączony przynajmniej jeden próg.** Teraz tylko one decydują o grzaniu, a gdy wtyczka
będzie sterować, zostaną zabezpieczeniem VT. Przy obu wyłączonych VT nigdy sam nie uruchomi kotła.

**Kiedy wtyczka zostawia decyzję VT.** Jej odpowiedź to wtedy „Decyduje Versatile Thermostat”:

- po starcie, dopóki każda strefa nie będzie znana przez jeden swój cykl;
- gdy żadnej strefy nie da się odczytać albo stan samego VT jest nieznany;
- gdy nie wiadomo, czy prosząca strefa jest otwarta, a to przesądziłoby o wezwaniu;
- przez chwilę po takim okresie, by odpowiedź nie migotała;
- gdy jej własne sprawdzenie się nie powiodło.

<a id="repairs"></a>

## 7. Naprawy

Gdy coś wymaga Twojej uwagi, wtyczka zgłasza naprawę w Naprawach Home Assistanta. Większość
napraw pojawia się dopiero wtedy, gdy ich przyczyna trwa już jakiś czas, więc krótkie zakłócenie
niczego nie zgłosi; „Części ustawień nie dało się użyć” pojawia się od razu. Naprawa znika sama,
gdy przyczyna ustąpi, a „Strefa ... ciągle prosi o ciepło” możesz też zamknąć sam
([7.1](#71-strefa-która-ciągle-prosi)). Naprawy strefy czekają, dopóki brakuje VT albo nie pozwala on
wtyczce odczytać swoich stref, a także gdy ostatnie sprawdzenie samej wtyczki się nie powiodło, bo
wtedy każda strefa wyglądałaby na zepsutą z tej samej przyczyny.

**Versatile Thermostat**

- „Nie znaleziono Versatile Thermostat”: VT nie jest załadowany. Zainstaluj go lub włącz.
- „Versatile Thermostat nie pozwala wtyczce odczytać swoich stref”: ta wersja VT nie przyjmuje
  połączenia wtyczki. Zaktualizuj VT i przeładuj go.
- „Nie znaleziono czujnika kotła Versatile Thermostat”: patrz [wybór stanu kotła](#51-wybór-stanu-kotła).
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

- „Strefa ... ciągle prosi o ciepło”: patrz [7.1](#71-strefa-która-ciągle-prosi).
- „Strefa ... prosi o ciepło, ale nie jest otwarta dość długo”: strefa długo prosi o ciepło, ale nie
  pozostaje otwarta na tyle długo, by kocioł ją ogrzał. Przy przekaźniku wydłuż cykl strefy w VT
  ([4.2](#42-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)) albo sprawdź opóźnienie otwarcia we wtyczce względem czasu włączenia przekaźnika.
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

### 7.1 Strefa, która ciągle prosi

Ta naprawa mówi, że strefa miała pełne zapotrzebowanie (jej regulator chciał w pełni otwartego
zaworu lub włączonego przekaźnika) przez większość swojego czasu pracy w ciągu wielu godzin: ciągle
prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały
grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik),
czujnik w zimnym lub przewiewnym miejscu. Decyzja wtyczki się nie zmienia. Gdy usuniesz przyczynę, otwórz naprawę
i potwierdź, że to naprawiono: wtyczka zacznie liczyć czas strefy od zera.
Naprawa znika też sama, gdy strefa od godziny nie prosi już bez przerwy.

<a id="state-diagram"></a>

## 8. Diagram stanów odpowiedzi

Diagram pokazuje odpowiedź wtyczki: co widać w wezwaniu do grzania i co je zmienia.

```mermaid
stateDiagram-v2
    state "Decyduje Versatile Thermostat (stan nieznany)" as Defer
    state "Nie grzać" as Idle
    state "Grzać" as Heat

    [*] --> Defer
    Defer --> Idle: każda strefa jest znana, a otwarte proszą o za mało
    Defer --> Heat: każda strefa jest znana, a otwarte proszą dość mocno
    Idle --> Heat: prośby otwartych stref sięgają progu wezwania albo działa kryterium mocy
    Heat --> Idle: żadna otwarta strefa już nie prosi
    Idle --> Defer: wtyczka nie umie ocenić
    Heat --> Defer: wtyczka nie umie ocenić
```

Uwagi do diagramu:

- To odpowiedź wtyczki, a nie kocioł: dziś kocioł przełączają tylko progi VT.
- Gdy VT jest zatrzymany albo jego tryb centralny jest wyłączony, odpowiedź to „Nie grzać”.

<a id="entities"></a>

## 9. Encje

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
- Restart Home Assistanta albo wtyczki zachowuje sumy. Awaria albo zanik prądu może skasować
  ostatnie 10 minut.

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

Karta ze zmianą na dobę jest wśród [przykładów](#13-przykłady-automatyzacji).

<a id="data-updates"></a>

## 10. Jak często odświeżają się dane

- Wtyczka sprawdza każdą strefę co **30 s**, a najczęściej co **5 s**, gdy zmienia się termostat,
  tryb centralny VT albo kocioł VT lub gdy kończy się cykl VT.
- Każda encja jest zapisywana po każdym sprawdzeniu.
- Temperatura strefy jest nieaktualna po przekroczeniu limitu ([12](#12-opcje-i-ryzyko),
  „Nieaktualne dane”).
- Liczniki minut są zapisywane najwyżej co **10 minut** i przy zatrzymaniu Home Assistanta.

<a id="what-stays-local"></a>

## 11. Co zostaje lokalnie

Wszystko. Wtyczka nie łączy się z żadną usługą w chmurze i niczego nie wysyła poza Home Assistanta.
Przechowuje tylko swoje ustawienia oraz sumy liczników minut i kontroli, we własnym magazynie Home
Assistanta, a jej encje trafiają do rejestratora Home Assistanta jak każde inne. Pobrana diagnostyka
nie zawiera nazw stref ani identyfikatorów encji ([14.1](#141-diagnostyka)).

<a id="options-and-risks"></a>

## 12. Opcje i ryzyko

Każda opcja ma ostrożną wartość domyślną. Formularz mówi, co ona robi i czym grozi zła wartość.

Wtyczka ma jeden wpis dla całego domu. Dodawanie jej, a potem jej opcje pokazują te same części. Na
górze menu wymienia, co wtyczka znajduje w VT: że VT jest znaleziony, jego kocioł centralny, jego
progi i liczone strefy. Przejdź przez każdą część. Każda część po zatwierdzeniu wraca do menu.
Przy dodawaniu ostatni wiersz to „Konfiguracja niekompletna”, dopóki nie potwierdzisz wszystkich
części, potem „Utwórz”. W opcjach jest to zawsze „Zapisz i zakończ”.

- Nic nie jest zapisywane przed wyborem „Utwórz” (przy dodawaniu) albo „Zapisz i zakończ” (w
  opcjach). Zamknięcie okna porzuca zmiany.
- Zapis raz restartuje wtyczkę. Zmiana samego poziomu szczegółowości nie restartuje niczego.
- Zapisywane są tylko wartości, które zmienisz. Pozostałe idą za domyślnymi wtyczki. Każdy
  formularz pokazuje swoją bieżącą wartość, a każde pole mówi, co robi i czym grozi.
- Różnice temperatur w tych formularzach są w kelwinach: 1 K = 1 °C = 1,8 °F różnicy. Odczyty
  termostatów w °F są przeliczane.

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
  jest nadal wzywany tylko wtedy, gdy jakaś strefa jest naprawdę otwarta ([4.2](#42-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).
  Niżej i krócej: zimne strefy obsłużone szybciej, więcej startów kotła. Wyżej i dłużej: strefa
  może dłużej zostać chłodna.
- „Kryterium mocy: start od (W)” i „Kryterium mocy: stop poniżej (W)” włączają kryterium mocy VT:
  kocioł jest też wzywany, gdy otwarte strefy poniżej nastawy osiągną razem tę moc. Wartość
  stopu musi być niższa niż start. Zostaw start pusty, a kryterium jest wyłączone. Za niski start
  wzywa kocioł przy małych obciążeniach. Każda strefa dodaje moc wpisaną dla niej w VT razy
  swoje zapotrzebowanie (1000 W przy 20 % daje 200 W); strefa bez mocy albo bez zapotrzebowania
  nic nie dodaje.

**Zaawansowane.** Ma trzy części.

- *Żądania i histereza.* Kiedy strefa prosi w pełni lub częściowo i kiedy przestaje. Każdy próg
  to para: zaczyna się przy swojej wartości i kończy poniżej niższej, więc żądanie nie przełącza
  się w kółko. Bliskie wartości powodują to przełączanie; bardzo niska wartość końca trzyma
  żądanie, gdy potrzeby już nie ma. Ta część ma też „Utrzymanie strefy (s)” (jak długo zmiana musi
  trwać, zanim reguła za nią pójdzie) i „Opóźnienie otwarcia (s)” ([4.2](#42-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).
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

<a id="automation-examples"></a>

## 13. Przykłady automatyzacji

### 13.1 Karta z tym, co wtyczka by zmieniła

Liczniki minut zasilają długoterminowe statystyki Home Assistanta. Ta karta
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

### 13.2 Powiadomienie, gdy strefa czeka na kocioł

Ta automatyzacja mówi, że wtyczka grzałaby od pół godziny, a VT nie grzeje. Zamień identyfikator na
ten z Twojego Home Assistanta.

```yaml
alias: Wtyczka by grzała, VT nie grzeje
triggers:
  - trigger: state
    entity_id: sensor.vtherm_fine_grained_demand_zgodnosc_z_versatile_thermostat
    to: zone_waiting
    for: "00:30:00"
actions:
  - action: persistent_notification.create
    data:
      title: Strefa czeka na kocioł
      message: Wtyczka grzałaby od pół godziny; progi VT na to nie pozwoliły.
```

<a id="troubleshooting"></a>

## 14. Rozwiązywanie problemów

- **Kocioł nie idzie za wtyczką.** Na razie tak ma być: wtyczka tylko obserwuje
  ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).
- **Wezwanie do grzania jest nieznane.** Wtyczka zostawia decyzję VT. „Dlaczego” mówi, na co czeka. Po
  starcie czeka, aż każda strefa będzie znana przez jeden swój cykl.
- **Zimna strefa nie prosi.** Powód podaje jej czujnik „Prośba strefy …”: „Reguła” mówi, co kazało
  jej prosić, „Wstrzymana, bo” i „Problem”, co ją zatrzymuje, a „Naprawdę otwarta”, czy się liczy.
  Patrz też [wolne zawory](#42-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia).
- **Wtyczka nie wymienia strefy.** Zaznacz kocioł centralny w tym termostacie, w VT.
- **Kryterium mocy nigdy nie wzywa kotła.** Wpisz moc stref w VT ([1](#1-wymagania)).
- **Jest otwarta naprawa.** Co znaczy każda i co zrobić, mówi rozdział [Naprawy](#7-naprawy).
- **Dziennik.** Szczegółowe zapisy:

  ```yaml
  logger:
    logs:
      custom_components.vtherm_fine_grained_demand: debug
  ```

### 14.1 Diagnostyka

Na stronie integracji „Pobierz diagnostykę” daje plik do zgłoszenia błędu. Zawiera wersje wtyczki,
Home Assistanta i VT, ustawienia wtyczki, jej ostatnie sprawdzenie w całości, zapisane sumy minut
i stan jej napraw. Usuwa nazwy stref (mogą wskazywać osoby), każdy identyfikator encji (termostaty
VT, czujnik kotła VT i wybrana przez Ciebie encja) oraz zapisany wybór kotła. Identyfikatory wpisów
VT zostają: są losowe i pozwalają osobie, która utrzymuje wtyczkę, dopasować je do diagnostyki
samego VT.

<a id="known-limitations"></a>

## 15. Znane ograniczenia

- Wtyczka tylko obserwuje. Sterowanie przyjdzie później, gdy VT wyda swój punkt rozszerzenia.
- Wybór stanu kotła, który działa, nie może być zmieniony w tej wersji. Usunięcie integracji go
  czyści.
- Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje.
  Encję można przemianować ręcznie.
- Wiersze menu, które wtyczka sama generuje (lista sprawdzeń i to, co jeszcze do zatwierdzenia),
  idą za językiem systemowym Home Assistanta, nie Twoim.
- Ustawienia i atrybut „Niedogrzanie (K)” są w kelwinach, także tam, gdzie Home Assistant używa °F.
- Każde przeładowanie wtyczki, w tym każdy zapis opcji, zaczyna od nowa czas oczekiwania napraw, a
  każdy zapis w trakcie trwającego okresu dodaje jeden do liczby przypadków w licznikach.

<a id="removal"></a>

## 16. Usuwanie

Usuń integrację na jej stronie w Home Assistancie. Jej urządzenie i encje znikają razem z nią, a
także wybór stanu kotła. VT dalej działa na własnych progach, tak jak przed instalacją wtyczki.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler

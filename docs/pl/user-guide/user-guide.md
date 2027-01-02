[English version](../../en/user-guide/user-guide.md)

# Zone Boiler Demand for Versatile Thermostat — przewodnik użytkownika

Status: aktualny.

> **Po skonfigurowaniu wtyczka decyduje o kotle, a polecenia wysyła Versatile Thermostat.** Czego
> potrzebuje, mówią [wymagania](#1-wymagania).

Zone Boiler Demand for Versatile Thermostat to wtyczka do [Versatile Thermostat][vt] (VT),
integracji Home Assistanta, która prowadzi pomieszczenia domu. Nie jest częścią VT ani dziełem jego
autorów. Obserwuje dom strefa po strefie i decyduje, kiedy kocioł ma grzać. Nie steruje pomieszczeniami,
zaworami ani wodą w kotle.

Ten przewodnik to pełna instrukcja używania wtyczki. Nazwy w cudzysłowie to dokładnie to, co Home
Assistant pokazuje na ekranie.

## Spis treści

1. [Wymagania](#1-wymagania)
2. [Instalacja](#2-instalacja)
3. [Szybki start](#3-szybki-start)
4. [Jak to działa](#4-jak-to-działa)
5. [Połączenie z Versatile Thermostat](#5-połączenie-z-versatile-thermostat)
6. [Bezpieczeństwo: kto kiedy decyduje](#6-bezpieczeństwo-kto-kiedy-decyduje)
7. [Naprawy](#7-naprawy)
8. [Diagram stanów sterowania](#8-diagram-stanów-sterowania)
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

- **Home Assistant 2026.11.0 lub nowszy.**
- **Versatile Thermostat 13.1.0 lub nowszy**: 13.1.0 to pierwsze wydanie, które umie zapytać
  wtyczkę o kocioł. Dopóki 13.1 jest tylko wersją przedpremierową, zobaczysz ją dopiero, gdy
  wybierzesz **Include pre-releases** w menu na stronie Versatile Thermostat w Marketplace. Kocioł
  centralny musi być w nim ustawiony jak niżej. Ze starszym Versatile Thermostat wtyczka nie steruje
  kotłem: decydują własne progi VT, tak jak bez niej, a naprawa o tym mówi
  ([14](#14-rozwiązywanie-problemów)).
- **Biblioteka `vtherm_api` 0.15.0 lub nowsza.** Home Assistant instaluje ją z wtyczką.
- **VTherm Dashboard** jest opcjonalny: 0.5.2 lub nowszy, przed 1.0
  ([4.5](#45-w-vtherm-dashboard)).

Wtyczka działa przez VT, więc VT musi być ustawiony wcześniej:

- **Kocioł centralny** jest skonfigurowany w konfiguracji centralnej VT, razem z jego poleceniami
  (poleceniami, które włączają i wyłączają kocioł). Bez poleceń VT nie przełączy kotła.
- **Progi** kotła centralnego (liczba aktywnych urządzeń i moc) są ustawione na jeden lub więcej.
  To rezerwa VT: VT z niej korzysta, gdy wtyczka nie działa. Mniej niż jedno aktywne urządzenie
  albo moc równą zero VT traktuje jak wyłączenie. Zostaw przynajmniej jeden włączony; patrz
  [Bezpieczeństwo](#6-bezpieczeństwo-kto-kiedy-decyduje).
- **Próg mocy** jest potrzebny strefom według mocy (jaki ustawić, mówi
  [12.5](#125-jak-dobrać-próg)). Ustawia się go w encji VT „Power activation threshold”, nie na
  stronach ustawień VT. VT zaczyna od 0, czyli próg jest wyłączony.
- **Strefy** to termostaty, które grzeją z kotła. Zaznacz w każdym z nich kocioł centralny, w VT.
  Te termostaty to strefy wtyczki.
- **Strefę, która nigdy nie powinna uruchamiać kotła**, także gdy wtyczka nie działa, odznacza się
  w kotle centralnym w VT. Strefa, która tylko nie może sama wołać kotła, to coś innego: nadal może
  pomóc innym go uruchomić ([4.2](#42-ustawienia-każdej-strefy)).
- **Moc stref.** W każdym termostacie w VT wpisz **Moc urządzenia**. Bez niej strefa według
  mocy nigdy nie uruchomi kotła. Wartość 1, którą VT wpisuje sam, się nie liczy; dla 1 kW wpisz 1000 W.
  Strefy bez mocy wymienia naprawa ([12.4](#124-moc-strefy)).
- **Opóźnienie załączenia** kotła centralnego to czas, którego najwolniejszy zawór potrzebuje na
  otwarcie, nigdy 0 ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).
- **Zwłoka trybu bezpiecznego** w ustawieniach zaawansowanych VT jest wpisana. Mówi, jak stara może
  być temperatura strefy, zanim przestanie się jej ufać, a wtyczka używa tej samej granicy. Zobacz
  [ustawienia każdej strefy](#42-ustawienia-każdej-strefy).
- **Czujnik temperatury, który powtarza tę samą wartość**, po tej zwłoce wygląda na stary, a jego
  strefa przestaje się liczyć. Podaj termostatowi w VT encję „ostatnio widziany” tego czujnika.

Jeśli czegoś brakuje, wtyczka mówi o tym w menu ustawień i w Naprawach Home Assistanta
([7](#7-naprawy)).

<a id="installation"></a>

## 2. Instalacja

Wtyczkę instaluje się z jej wydań, wymienionych na
[stronie wydań](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases). Wtyczka potrzebuje
Home Assistant 2026.11.0 lub nowszego oraz VT ze skonfigurowanym kotłem centralnym.

Wybierz wydanie, a nie gałąź `main`. Gałąź nie ma pliku zip.

Nazwy menu i przycisków podano po angielsku, jak w dokumentacji Home Assistanta; w polskim
interfejsie mogą brzmieć inaczej.

**Przez Marketplace**

1. Settings → **Marketplace** → **Add from link** (w prawym górnym rogu), wpisz
   `Shadow-230/vtherm-zone-boiler-demand` i wybierz **Add**. Repozytorium dodane z linku wymaga
   połączenia z GitHubem; Home Assistant poprosi o nie za pierwszym razem.
2. Otwórz **Zone Boiler Demand for Versatile Thermostat** i zainstaluj: proponuje najnowsze
   wydanie. Bety i kandydatów do wydania proponuje dopiero, gdy wybierzesz **Include pre-releases**
   w menu na stronie wtyczki. Dopóki innych wydań nie ma, zrób to najpierw: bez tego instalacja
   kończy się błędem.
3. Uruchom ponownie Home Assistant.

**Ręcznie:** pobierz z wydania plik `vtherm_zone_boiler_demand.zip`. Rozpakuj go do
`custom_components/vtherm_zone_boiler_demand/` w folderze konfiguracji Home Assistanta, potem
uruchom Home Assistant ponownie. Aktualizacje są wtedy po Twojej stronie.

Może istnieć tylko jeden wpis wtyczki: obsługuje cały dom. Po ponownym uruchomieniu przejdź przez
[szybki start](#3-szybki-start). **Gdy wybierzesz „Utwórz”, wtyczka od razu zacznie decydować o
kotle**, więc najpierw sprawdź progi VT: to one są rezerwą.

**Aktualizacja z drugiej bety.** Ustawienia zaczynają od wartości domyślnych, poza minutami,
przez które woda jeszcze grzeje, i encją pompy kotła. **Zaraz po aktualizacji żadna strefa nie ma
mechanizmu, więc kocioł nie jest wzywany, a progi VT nie przejmują decyzji. Od razu otwórz opcje
wtyczki, w „Strefach” wybierz mechanizm dla każdej strefy i zakończ przez „Zapisz i zakończ”:** bez
tego nic się nie zapisze. Strefa według mocy potrzebuje też progu mocy w VT
([4.1](#41-kiedy-wtyczka-wzywa-kocioł)). Każda strefa znów może wołać sama; tam, gdzie przełącznik
był wyłączony, ustaw to od nowa. Przełączników już nie ma: te z drugiej bety zostają jako
„niedostępne”. Usuń je ręcznie i wyjmij ze swoich automatyzacji.

**Kolejne aktualizacje** zachowują mechanizm każdej strefy. Strefy według mocy potrzebują „Mocy
urządzenia” oraz progu mocy w VT albo ustawienia „Sama od”; o braku mówi naprawa.

<a id="from-the-first-beta"></a>

### 2.1 Przejście z pierwszej bety

W pierwszej becie wtyczka nazywała się „VTherm Fine-Grained Demand”. Dla Home Assistanta wtyczka pod
nową nazwą to nowa integracja, więc pierwszej bety nie da się zaktualizować: odinstaluj ją i
zainstaluj wtyczkę od nowa.

1. Zapisz swoje ustawienia. Nie przechodzą same.
2. Sprawdź, czy przynajmniej jeden własny próg VT jest włączony: to progi decydują, dopóki nowa
   wtyczka nie jest skonfigurowana. Potem usuń wpis „VTherm Fine-Grained Demand” w Ustawienia →
   Urządzenia i usługi.
3. Odinstaluj ją w Marketplace. Jeśli folder `custom_components/vtherm_fine_grained_demand/` nadal
   istnieje, usuń go. Uruchom ponownie Home Assistant.
4. Zainstaluj wtyczkę pod nową nazwą jak wyżej, uruchom ponownie i przejdź
   [szybki start](#3-szybki-start).

Potem zmień to, co korzystało ze starej wtyczki:

- **Identyfikatory encji** w automatyzacjach, skryptach, szablonach i na pulpitach:
  `sensor.vtherm_fine_grained_demand_…` to teraz `sensor.zone_boiler_demand_…`. Historia starych
  encji nie przechodzi na nowe.
- **„Brak ciepła z kotła”:** tam, gdzie czyta go regulator, na przykład SmartPI, wybierz nowy czujnik
  ([9.1](#91-brak-ciepła-z-kotła-i-smartpi)).
- **Karty i kafelki:** odśwież stronę w przeglądarce i dodaj je od nowa. Typy
  `custom:vtherm-fine-grained-demand-…` już nie działają.

<a id="quick-start"></a>

## 3. Szybki start

1. **Przygotuj kocioł centralny w VT:** jego dwa polecenia, przynajmniej jeden włączony próg i jego
   zaznaczenie w każdym termostacie, który grzeje z kotła ([Wymagania](#1-wymagania)). Dla stref,
   które mają wołać według mocy, ustaw próg mocy.
2. **Wpisz moc każdej strefy:** „Moc urządzenia” w każdym termostacie.
3. **Ustaw „Opóźnienie załączenia” kotła** na czas, którego Twój najwolniejszy zawór potrzebuje na
   otwarcie; wiele zaworów potrzebuje około 3 minut. Nie zostawiaj tego pola pustego ani na 0, bo pompa
   może tłoczyć wodę na zamknięte zawory.
4. **Wydłuż cykl przekaźników.** Każdy termostat na przekaźniku, który woła kocioł, potrzebuje w
   Versatile Thermostat cyklu 30 minut, przy grzejnikach tak samo jak przy podłogówce.
5. **Dodaj wtyczkę.** Ustawienia → Urządzenia i usługi → Dodaj integrację →
   **Zone Boiler Demand for Versatile Thermostat**. Na górze menu wymienia, co wtyczka znajduje w VT.
   Otwórz „Dom” i zatwierdź. Otwórz „Strefy” i dla każdej strefy wybierz „Mechanizm”
   ([12.3](#123-który-mechanizm-dla-której-strefy)); kilka stref można ustawić naraz
   ([12.2](#122-strefy)). Potem wybierz „Utwórz”. Od tej chwili wtyczka decyduje o kotle.
6. **Spójrz na wezwanie do grzania.** Atrybut „Sterowanie” mówi, czy VT słucha wtyczki, a „Dlaczego”
   podaje powód odpowiedzi ([Encje](#9-encje)). Zajrzyj też do Napraw: wymieniają to, czego brakuje.
7. **Po tygodniu lub dwóch spójrz na liczniki.** Pokazują, jak długo odpowiedź wtyczki i własna
   reguła VT się różniły ([13.2](#132-karta-z-tym-co-wtyczka-zmieniła)).

Po każdym starcie wtyczki albo Home Assistanta nie ma grzania przez czas opóźnienia załączenia.

<a id="how-it-works"></a>

## 4. Jak to działa

Wtyczka obserwuje dom strefa po strefie. Strefa to jeden termostat [Versatile Thermostat][vt]
(VT), który liczy kocioł centralny VT.

Wtyczka nie jest regulatorem. TPI, Auto TPI albo SmartPI wybierasz dalej w Versatile Thermostat;
wtyczka decyduje tylko o kotle.

**Decyduje wtyczka, polecenia wysyła VT.** Odpowiedź to „grzać” albo „nie grzać”. VT o nią pyta i
przełącza kocioł; wtyczka nigdy tego nie robi. Żeby ją zatrzymać, wyłącz ją albo usuń
([Bezpieczeństwo](#6-bezpieczeństwo-kto-kiedy-decyduje)).

Co zostaje po stronie innych:

- **Okna** należą do VT. Gdy wykrywanie okna w VT wyłącza strefę, wtyczka liczy ją jako pominiętą.
  Gdy VT tylko obniża nastawę, strefa nadal bierze udział.
- **Czasy kotła** (minimalny czas pracy, odpoczynek, opóźnienie przed zatrzymaniem) należą do
  kotła albo do tego, co nim steruje. Wtyczka żadnych nie ma.
- **Ciepło między strefami** to praca regulatorów samych stref (TPI i SmartPI z VT i tym
  podobne). Wtyczka nie zmienia tego, jak strefa reguluje; tylko odczytuje, ile strefa prosi.
- **Pomp, obiegów grzewczych i zaworów** wtyczka nie rusza. Dwa termostaty w jednym pokoju to dwie
  strefy. Jeden termostat z dwoma grzejnikami to jedna strefa.

### 4.1 Kiedy wtyczka wzywa kocioł

Dla każdej strefy wybierasz, jak woła kocioł: **według temperatury** albo **według mocy**
([12.3](#123-który-mechanizm-dla-której-strefy)). Kocioł rusza, gdy wystarczą strefy jednego z tych
mechanizmów. Obu nigdy się nie dodaje. Dopóki nie wybierzesz, strefa nie woła kotła, a mówi o tym
naprawa.

**Według temperatury.** Liczy się, ile strefie brakuje do nastawy. Strefa o przeciętnej mocy (medianie
mocy Twoich stref) sama uruchamia kocioł, gdy brakuje jej 0,1 °C, dwa razy mocniejsza przy 0,05 °C, a o
połowę słabsza przy 0,2 °C. Kilku strefom razem wystarczy mniej: dwie przeciętne, którym brakuje po
0,05 °C, uruchomią go wspólnie. Próg wpisany dla strefy zastępuje
automatyczny. Brak mniejszy niż 0,05 °C nie
liczy się wcale (0,1 °C przy końcu ustawionym na 0).

![Według temperatury: salon, któremu brakuje całego progu, uruchamia kocioł; sypialnia i kuchnia po pół progu uruchamiają go razem; sama sypialnia z połową progu czeka. Według mocy z progiem 1500 W: salon 1600 W uruchamia kocioł; sypialnia 800 W i kuchnia 700 W uruchamiają go razem; sypialnia 600 W i gabinet 300 W czekają.](../../../custom_components/vtherm_zone_boiler_demand/frontend/start-pl.svg)

**Według mocy.** Strefa prosi o waty: jej „Moc urządzenia” razy to, o ile prosi jej regulator. Kocioł
rusza, gdy otwarte strefy proszą razem o co najmniej **próg mocy** kotła centralnego VT, ustawiany tylko
w VT. Z progiem 350 W:

| Które strefy proszą | O ile | Kocioł |
|---|---|---|
| Salon | 350 W | rusza |
| Łazienka, o całe swoje 300 W | 300 W | czeka |
| Salon i łazienka | 140 W i 210 W, razem 350 W | rusza |

Dla każdej strefy wybierasz „Kiedy ta strefa uruchamia kocioł”:

- **razem z innymi strefami:** jej waty dodają się do ich watów. Strefa, która sama osiągnie próg,
  uruchomi kocioł.
- **także sama, od podanej mocy:** gdy prosi o co najmniej tyle, ile wpisano w „Sama od”, uruchamia
  kocioł sama. Poniżej jej waty dodają się do innych. Łazienka z tabeli sama nie dojdzie do 350 W:
  wpisz jej na przykład 200 W.
- **nigdy sama, tylko pomaga innym.**

Strefa bez „Mocy urządzenia” w VT prosi o 0 W: według mocy nigdy nie uruchomi kotła, nawet z „Sama od”.
Przy progu 0 uruchomi go tylko strefa z „Sama od”. Gdy progu nie da się odczytać, liczy się ostatni
odczytany. O brakach mówią naprawy ([7](#7-naprawy)). VT ma ten próg także bez wtyczki, ale dolicza też
to, o co strefa prosi przy zamkniętym zaworze.

**Strefa, która nie może sama wołać**, dokłada najwyżej tyle, ile razem mają pozostałe strefy jej
mechanizmu.

**Kiedy strefa się liczy.** Chce ciepła, a VT zgłasza jej zawór lub przekaźnik jako otwarty. Chce ciepła
od otwarcia zaworu na 1 % albo prośby przekaźnika powyżej 0; termostat, który nie podaje ani jednego,
ani drugiego, wtedy, gdy VT zgłasza, że grzeje. Zawór otwarty bez prośby (obejście, ręka) się nie
liczy. Według mocy każda prośba strefy, która się liczy, dodaje swoje waty, choćby bardzo
mała. Nie liczy się strefa wyłączona, z otwartym oknem, chłodząca albo z milczącym termometrem
([4.2](#42-ustawienia-każdej-strefy)).

**Czekanie**, tylko według temperatury. „Jak długo brak musi trwać” to domyślnie 0 minut: wezwanie
zaczyna się od razu. Gdy wpiszesz więcej, strefy muszą wystarczać przez tyle czasu, przy otwartym
zaworze. Przerwa trwająca 2 minuty lub dłużej zaczyna ten czas od nowa, poza przerwą przekaźnika, który
doprowadził do startu, i 2 minutami po niej. Według mocy wezwanie zaczyna się od razu. Start się cofa,
gdy żaden mechanizm nie ma dość, zanim kocioł zaczął pracować. Według mocy cofa się wtedy dopiero poniżej
poziomu, na którym wezwanie by się skończyło. Suma, która waha się przy progu, nie cofa więc wezwania.

**Kto jest w wezwaniu.** Każda otwarta strefa, która potrzebuje ciepła, gdy wezwanie się zaczyna. Inne
dołączają, dopóki otwarty jest zawór strefy, która wołała, albo dopóki jeden mechanizm ma dość. Strefa
„wołała”, gdy miała dość, by uruchomić kocioł sama, i może to robić. Strefa według mocy wpuszcza inne
tylko, dopóki strefy według mocy trzymają wezwanie.

**Kiedy przestaje grzać.** Wezwanie jest jedno dla domu: gdy kocioł ruszy, trwa, dopóki trzyma je
któryś mechanizm.

- **Według temperatury** każda strefa w wezwaniu trzyma je, aż ma dość: 0,1 °C powyżej nastawy albo
  jej regulator zamknął zawór.
- **Według mocy** otwarte strefy trzymają je razem, aż proszą o mniej niż próg mocy minus **histereza**
  ([12.1](#121-dom)). Przy progu 350 W i histerezie 50 W kocioł rusza od 350 W, a wezwanie kończy się
  poniżej 300 W. Aby trzymać wezwanie, suma musi najpierw osiągnąć próg, i znów za każdym razem, gdy spadła
  poniżej końca.
- Strefa „także sama, od podanej mocy”, gdy raz poprosiła o tyle, trzyma wezwanie, aż prosi o mniej
  niż ta moc minus histereza albo jej zawór się zamknie.
- Według mocy liczą się tylko strefy z otwartym zaworem, na końcu tak samo jak na starcie. Przekaźnik w
  przerwie nie dodaje watów i nie trzyma wezwania: zobacz „Przerwa przekaźnika” niżej.
- Strefa według mocy w wezwaniu, którego strefy według mocy nie trzymają, grzeje się razem z innymi. Nie
  trzyma wezwania, nie wpuszcza innych stref i nie podtrzymuje pracy kotła.

- Strefa ma też dość, gdy od 2 minut jej regulator o nic nie prosi albo nie da się jej odczytać, gdy jej
  termometr milczy albo gdy zostanie wyłączona.
- Według temperatury strefa, która dołączyła, też grzeje do swojego końca, nawet gdy strefy już nie
  wystarczają.
- Strefa, która nie może sama wołać kotła, podtrzymuje wezwanie, dopóki otwarty jest zawór innej strefy w
  wezwaniu (poza strefą według mocy, która tylko grzeje się razem z innymi). Potem decyduje jej ustawienie
  ([12.2](#122-strefy)). Według mocy jest tak tylko, dopóki strefy według mocy nadal trzymają wezwanie, a
  w ich sumie strefa ustawiona na „nigdy” liczy się najwyżej tyle, ile pozostałe razem.

**Grzać tylko przez otwarty zawór.** Kocioł rusza tylko przez otwarty zawór strefy, dla której jest
wezwanie, i grzeje, dopóki taki zawór jest otwarty dość długo. Dopóki w wezwaniu jest strefa, która może
wołać sama, pracę podtrzymuje też otwarty zawór każdej innej takiej strefy, także w ciepłym pokoju. Gdy
wszystkie te zawory są zamknięte, kocioł staje od razu.

**Przerwa przekaźnika.** Gdy przekaźnik był włączony dość długo, kocioł grzeje przez przerwę krótszą niż
**Opóźnienie załączenia**: zawór nie zdąży się zamknąć i liczy się jako otwarty. Przy dłuższej przerwie:

- **Według temperatury** wezwanie trwa. Kocioł grzeje, jeśli otwarty jest zawór, który może podtrzymać
  pracę. W innym razie staje i grzeje dalej, gdy przekaźnik znów się włączy i minie opóźnienie; strefy nie
  muszą znów wystarczać.
- **Według mocy** waty strefy nie liczą się, aż jej przekaźnik znów się włączy. Wezwanie trwa, dopóki
  pozostałe otwarte strefy proszą o dość albo trzyma je inna strefa. W innym razie się kończy, a następne
  musi znów osiągnąć start.

### 4.2 Ustawienia każdej strefy

Każda strefa, którą liczy kocioł centralny VT, ma własne ustawienia na stronie „Strefy”: jak woła kocioł,
czy i od czego może sama wołać kocioł i czy kocioł grzeje dla niej dalej, gdy inne już skończyły. Każde
objaśnia [12.2](#122-strefy), a także jak ustawić mechanizm kilku stref naraz. Strefy dodaje się i usuwa
tylko w VT.

- **Strefa, która nie może wołać kotła sama, nie dostanie ciepła, gdy zimno jest tylko w niej, nawet
  w mróz.** Tylko pomaga uruchomić kocioł innym strefom tego samego mechanizmu. Dwie takie strefy
  jednego mechanizmu mogą go razem uruchomić.
- **Ustawienia zostają**, gdy strefa zostanie odznaczona i znów zaznaczona w VT.
- **Nic nie robią, gdy decydują progi VT** (starszy VT, wyłączona wtyczka).

**Stare temperatury.** Strefa, której temperatura jest starsza niż jej zwłoka trybu bezpiecznego w VT,
nie liczy się w żadnym mechanizmie, dopóki nie przyjdzie nowy odczyt. Gdy VT nie ma tej zwłoki, wtyczka
przyjmuje 60 minut i mówi o tym w naprawie. Długa zwłoka znaczy, że zepsutemu czujnikowi ufa się dłużej.
Zwłoka krótsza niż przerwy między odczytami czujnika może zostawić jego strefę bez ciepła; dla większości
czujników dobre jest 60 minut.

### 4.3 Wolne zawory (siłowniki termiczne) i próg otwarcia

Najpierw droga dla wody, potem kocioł. **Opóźnienie załączenia** kotła w Versatile Thermostat ustaw
na czas, którego potrzebuje Twój najwolniejszy zawór; wiele zaworów potrzebuje około 3 minut. Nie
zostawiaj tego pola pustego ani na 0, bo pompa może tłoczyć wodę na zamknięte zawory.

Wtyczka nie ma własnego opóźnienia, polega na tym jednym:

- VT odlicza opóźnienie przed każdym startem kotła.
- W tym czasie wtyczka pilnuje, by jeden zawór był otwarty przez cały czas. Jeśli się zamknie, start
  przepada, a opóźnienie zaczyna się od nowa. Zawór, który dopiero zaczął się otwierać, go nie
  zastąpi.
- To jedna liczba dla całego domu. Musi pasować do najwolniejszego zaworu i czeka na nią każdy start.
- Puste pole liczy się w VT jak 0. Przy 0 nic nie czeka na zawór. Mówi o tym naprawa.
- Tę naprawę zignoruj tylko tam, gdzie zawory otwierają się od razu, a żaden przekaźnik nie woła
  kotła.

**Przekaźniki.** Każdy termostat na przekaźniku, który woła kocioł, potrzebuje w Versatile Thermostat
cyklu 30 minut, przy grzejnikach tak samo jak przy podłogówce. Przy krótkim cyklu:

- **Przekaźnik musi być włączony dłużej niż opóźnienie,** inaczej strefa nigdy nie uruchomi kotła,
  sama ani z innymi. Przy opóźnieniu 180 sekund przekaźnik musi być włączony przez
  3 minuty z cyklu 5 minut, a tylko przez jedną dziesiątą cyklu 30 minut. Strona strefy pokazuje jej liczbę.
- **Dwie podłogówki, których fazy „włączony” nigdy się nie spotykają, się nie dodają.**
- **Faza „wyłączony” tak długa jak opóźnienie albo dłuższa zatrzymuje kocioł w każdym cyklu,** chyba
  że otwarty jest zawór w innym pokoju, a według mocy otwarte strefy nadal proszą o dość. Przy wartościach z VT (opóźnienie 0, cykl 5 minut) to do 12
  startów na godzinę.
- **Przy kilku przekaźnikach w jednym termostacie** VT mówi tylko, że któryś jest włączony, nie który.
  Siłownik może się jeszcze nie otworzyć.

Cena grzania przez przerwę, według temperatury: gdy podłogówka, która wołała, ma przerwę, kocioł grzeje to,
co otwarte, także ciepłe pokoje, przez cały czas, gdy w podłodze brakuje ciepła.

**Jaki cykl ustawić w VT.** Każdy termostat VT ma własny cykl, domyślnie 5 minut:

| Ogrzewanie w strefie | Cykl w VT | Dlaczego |
|---|---|---|
| Podłogówka lub inne wolne ogrzewanie na przekaźniku | 30 minut | Fazy „włączony” są dłuższe niż opóźnienie; wolne ogrzewanie wyrównuje przerwy |
| Grzejniki na przekaźniku lub na siłownikach termicznych z przekaźnikiem | 30 minut | Zawór zdąży się w każdym cyklu otworzyć |
| Grzejniki z głowicą, która sama otwiera się płynnie | 5 minut, domyślnie | Nie ma przekaźnika ani przerw |

Jeśli strefa prosi o ciepło i nigdy nie jest otwarta dość długo, sprawdź też próg otwarcia jej zaworu
w VT. Naprawa wymienia tę strefę.

**Wtyczka widzi to, co zgłasza VT, nigdy samą wodę:** stan przekaźnika, otwarcie, które ustawił VT,
głowicę, która mówi, że grzeje. Zacięty albo powolny zawór wygląda na otwarty, a jeden lekko otwarty
zawór wystarczy do startu. Zawór, który zamknie się w ostatnich 5 sekundach opóźnienia VT, widać
dopiero po starcie. Nie są też objęte: pompa pracująca dla ciepłej wody, ochrony przed mrozem albo na
polecenie z ręki, progi VT, gdy wtyczka nie daje odpowiedzi, i wybieg pompy po zamknięciu ostatniego
zaworu.

Przekaźnik, który nie jest jeszcze załadowany przy starcie Home Assistanta, jest odczytywany jako
zamknięty. Zawór albo sterowany klimatyzator, który nie jest jeszcze załadowany, ma stan nieznany, a
jego strefa nie liczy się, dopóki VT go nie zgłosi. Strefa, której wszystkie głowice są wyłączone,
liczy się jako zamknięta, cokolwiek zgłaszają ich zawory; gdy potrzebuje ciepła, jej kafelek mówi, że
głowica jest wyłączona.
Jeden termostat z dwiema głowicami, z których jedną wyłączono ręcznie, zostawiając jej zawór otwarty,
może liczyć się jako otwarty.

### 4.4 Po restarcie

Nic nie jest pamiętane: liczą się tylko świeże odczyty, a wezwanie zaczyna się od nowa. Każda strefa
liczy się, gdy tylko poda świeże dane, bez czekania na inne. Po każdym starcie wtyczki albo Home
Assistanta pracujący kocioł jest raz zatrzymywany i nie ma grzania przez czas opóźnienia załączenia.
Dopóki VT po raz pierwszy nie zapyta wtyczki, powód może brzmieć „Strefy potrzebują ciepła, ale droga dla
wody nie jest jeszcze gotowa”, choć zawory są otwarte. Czujnik „Brak ciepła z kotła”
([9.1](#91-brak-ciepła-z-kotła-i-smartpi)) liczy swoje minuty od nowa i może być nieznany, dopóki VT
nie zapyta wtyczki.

### 4.5 W VTherm Dashboard

Jeśli używasz VTherm Dashboard (wersja 0.5.2 lub nowsza, poniżej 1.0), wtyczka dodaje do niego swoje
kafelki i własną zakładkę. Dashboard jest opcjonalny: ogrzewanie nigdy od niego nie zależy. Kafelki
i strona „Podgląd” tylko pokazują; strona „Ustawienia” zmienia ustawienia wtyczki.

**Na stronie przeglądu dashboardu**

- **Kafelek domu** mówi, czy ciepło jest potrzebne i dlaczego; czy kocioł jest włączony, wyłączony albo
  niegotowy i jak długo może trwać jego start. Wskaźnik dla każdego używanego mechanizmu pokazuje, jak
  blisko do startu kotła, według mocy w watach, i zawsze to, gdzie kocioł rusza, także gdy pracuje. Według
  mocy mówi też, gdzie staje: „rusza od 350 W, staje poniżej 300 W”. Gdy któraś strefa uruchamia kocioł od
  mniejszej, własnej mocy, mówi „razem rusza od 350 W”. Gdy kocioł już pracował, w wezwaniu, którego
  strefy według mocy razem nie trzymają, mówi tylko o starcie, a gdy wezwanie trzyma też inna strefa:
  „razem trzymają do 300 W”. Linie pod wskaźnikami mówią wtedy, jak długo trwa wezwanie: dla stref według
  mocy razem, dla każdej strefy, która trzyma je własnymi watami, a według temperatury ile zostało każdej
  strefie. Mały wykres pokazuje ostatnie 6 godzin. Niżej stoją strefy po nazwie: te, które się liczą, te,
  które potrzebują ciepła, ale się nie liczą, te, których nie da się odczytać, i te bez mechanizmu.
  Odnośnik „Więcej na stronie „Podgląd”” prowadzi do powodów. Na górze stoją otwarte naprawy wtyczki,
  każda z odnośnikiem do Napraw.
- **Kafelek „Strefy”** zajmuje miejsce kafelka „Termostaty” z dashboardu. Liczy strefy, które
  potrzebują ciepła i się liczą, które się nie liczą, oraz te wyłączone lub niedostępne. Pod nimi
  wymienia alerty: strefę w trybie bezpieczeństwa, awarię grzania, niedostępne urządzenie. Wybranie
  alertu otwiera termostat.

**Na każdym termostacie** jeden kafelek mówi, co robi ta strefa: jej mechanizm, ile brakuje jej do
nastawy albo o ile watów prosi, kiedy ona sama albo strefy razem uruchamiają kocioł i ile zostało, aż
będzie miała dość (według mocy: poniżej ilu watów kończy się wezwanie, dla stref razem albo dla jej
własnych watów).

Gdy „Dlaczego” mówi, że encja wybrana w ustawieniach wstrzymuje ogrzewanie, ani kafelki, ani zakładka nie
mówią, do kiedy trwa wezwanie. Wskaźniki pokazują wtedy tylko, czego strefom trzeba do startu kotła, a
kafelek na każdym termostacie też mówi o wstrzymaniu.

**Zakładka „Zone Boiler Demand”** ma dwie strony. „Podgląd” pokazuje:

- **Teraz**: odpowiedź i jej powód.
- **Jak blisko do startu kotła**: wskaźniki, po jednym dla każdego używanego mechanizmu. Gruba kreska
  na środku pokazuje, gdzie kocioł rusza, a według mocy cienka obok niej, gdzie staje. Łuk sięga do
  dwóch progów startu; powyżej jest pełny, a według mocy ile dokładnie, mówi liczba. Gdy kocioł już
  pracował, nagłówek to „Do kiedy trwa wezwanie”.
- **Ostatnie godziny**: wykres tego, jak blisko było do startu, każdej strefy i wezwania kotła przez
  wtyczkę. Do wyboru są ostatnie 1, 6 lub 24 godziny; na start jest 6. Krótszy zapis zaczyna się tam,
  gdzie zaczynają się dane. Przy każdym wierszu stoi jego ostatni stan z godziną odczytu; wykres
  odczytuje zapis na nowo co 5 minut. Każdy używany mechanizm ma
  swoją linię. Wspólna gruba kreska „kocioł rusza” pokazuje, gdzie jest start, a cienka pod nią, „kocioł
  staje”, gdzie strefy według mocy razem kończą wezwanie, przy progu i histerezie z tamtej chwili. Bez
  histerezy jest jedna kreska z dwoma podpisami, a przy histerezie równej progowi lub większej cienkiej
  kreski nie ma. Wezwanie trwa dłużej, gdy trzyma je też strefa według temperatury albo strefa własnymi
  watami; podpis to wtedy „staje według mocy” albo „razem trzymają dotąd”.
  Wykres pokazuje wezwanie, nie płomień.
- **Strefy**: czy każda potrzebuje ciepła i dlaczego, jej temperatura, nastawa i ile brakuje.
  Temperatury starszej niż zwłoka trybu bezpiecznego VT dla tej strefy strona nie pokazuje, także gdy
  strefa jest wyłączona.

„Ustawienia” to te same ustawienia co w opcjach wtyczki ([12](#12-opcje-i-ryzyko)), tylko dla
administratorów. „Wiele stref naraz” ([12.2](#122-strefy)) jest tylko w opcjach wtyczki. Każda strona ma
własny przycisk „Zapisz” i działa od razu. Gdy jakiejś wartości nie da się użyć, nic się nie zapisuje, a
strona mówi dlaczego. Gdy ustawienia zmieniono w międzyczasie gdzie indziej, też nic się nie zapisuje:
strona odczytuje je jeszcze raz i wymienia to, co było wpisane. Encję, która wstrzymuje ogrzewanie, i
encję pompy kotła strona tylko pokazuje, każdą dopiero, gdy jest wybrana; zmienisz je w opcjach wtyczki.

Kafelki **zastępują** trzy kafelki kotła z VT (kocioł, moc kotła i kafelek kotła na termostacie),
dopóki wtyczka jest skonfigurowana. Gdy decydują progi VT, kafelek domu mówi o tym i je podaje.
Kafelki VT wracają, gdy wtyczka zostanie usunięta, a strona załadowana na nowo.

### 4.6 Karty na własnym dashboardzie

Wtyczka daje też trzy karty na dowolny Twój dashboard w Home Assistant. Nie potrzebują VTherm
Dashboard. Tylko pokazują i widzi je każdy użytkownik.

| Karta | Co pokazuje | Jej ustawienia |
|---|---|---|
| Zone Boiler Demand: kocioł | czy wtyczka wzywa kocioł i dlaczego, jak blisko do startu, nazwy stref, które się liczą, otwarte naprawy wtyczki | tytuł |
| Zone Boiler Demand: wykres | jak blisko było do startu, każda strefa i wezwanie kotła, jak na stronie „Podgląd” | tytuł; „Ile ostatnich godzin pokazać po otwarciu”: 1, 6 (domyślnie) lub 24 |
| Zone Boiler Demand: strefy | czy każda strefa potrzebuje ciepła i dlaczego, jej temperatura i nastawa | tytuł; „Ukryj wyłączone strefy”, domyślnie nie |

**Jak dodać kartę:**

1. Po instalacji lub aktualizacji wtyczki odśwież raz stronę w przeglądarce.
2. Otwórz swój dashboard do edycji i dodaj kartę. Wyszukaj na liście „Zone Boiler Demand”.
3. Ustaw ją w edytorze wizualnym. Pusty tytuł znaczy zwykły tytuł karty. Na wykresie godziny i tak
   możesz zmienić w każdej chwili.

W YAML ustawienia to `title`, `hours` i `hide_off`:

```yaml
type: custom:vtherm-zone-boiler-demand-chart-card
title: Kocioł dzisiaj
hours: 24
```

```yaml
type: custom:vtherm-zone-boiler-demand-zones-card
hide_off: true
```

Karta kotła to `custom:vtherm-zone-boiler-demand-boiler-card`.

- Gdy ukrywasz wyłączone strefy, a wyłączone są wszystkie, karta pisze „Żadna strefa nie jest
  włączona”.
- Na karcie kotła odnośnik do Napraw mają tylko administratorzy.
- Gdy wtyczka jest wyłączona, strona, która była już otwarta, pisze „Wtyczka nie działa”. Po odświeżeniu
  Home Assistant nie zna tych kart i w ich miejscu pokazuje błąd. Wracają, gdy wtyczka działa, a strona
  zostanie odświeżona.

### 4.7 Asystenci AI (MCP)

Wtyczka daje asystentom AI cztery narzędzia. Dzięki nim możesz własnymi słowami zapytać na przykład:
„Dlaczego kocioł pracuje?”, „Która strefa go trzyma?”, „Ile razy dom wzywał go ostatniej nocy?” albo
„Jak jest ustawiona wtyczka?”. Narzędzia są dla:

- własnego asystenta głosowego Home Assistanta, gdy korzysta z modelu językowego, a ustawienia tego
  modelu pozwalają mu używać tego zestawu narzędzi;
- każdej aplikacji AI połączonej z Home Assistantem przez integrację „Model Context Protocol” (serwer
  MCP Home Assistanta).

Home Assistant nazywa ten zestaw narzędzi „Assist”, a w nowszych wersjach „Device control”.

| Narzędzie | Na co odpowiada |
|---|---|
| Boiler demand status | czy wtyczka woła kocioł i dlaczego, jak blisko startu jest każdy mechanizm, próg mocy z VT, gdzie wezwanie według mocy się kończy, dla których stref jeszcze trwa, co robi z tym VT, „Brak ciepła z kotła”, otwarte naprawy |
| Zones and the boiler | mechanizm każdej strefy, ile jej brakuje albo o ile prosi, jej własny próg, co ją wstrzymuje, jej temperatura, nastawa i moc |
| Boiler demand history | kiedy w ostatnich 24 godzinach wtyczka wołała kocioł i które strefy potrzebowały ciepła |
| Boiler demand settings | ustawienia domu i każdej strefy, ich wartości domyślne i to, które ustawienia domu są zmienione |

Narzędzia tylko czytają. Niczego nie można przez nie zmienić i nie odczytują samego kotła.

**Jak je włączyć.** Są wyłączone, dopóki nie udostępnisz asystentowi którejś encji wtyczki:

1. Otwórz Settings → Voice assistants → Expose.
2. Wybierz „Expose entities”, zaznacz jedną z encji wtyczki, na przykład „Wezwanie do grzania”, i
   udostępnij ją dla Assist.

Home Assistant sam nie udostępnia żadnej encji wtyczki. Jeśli któraś jest już udostępniona,
narzędzia działają od razu po aktualizacji. **Żeby je wyłączyć,** przestań udostępniać wszystkie
encje wtyczki.

**Czego asystent się dowie, a czego nie:**

- **Tylko to, co udostępnisz.** Strefa jest wymieniana z nazwy, z liczbami i ustawieniami, tylko gdy
  jej termostat też jest udostępniony. Pozostałe strefy są tylko liczone. Home Assistant udostępnia
  termostaty sam, dopóki włączone jest udostępnianie nowych encji („Expose new entities”);
  wyłączenie tej opcji nie cofa tego, co już udostępnione. Żeby pomieszczenie nie pojawiało się w
  odpowiedziach, przestań udostępniać jego termostat. Dotyczy to narzędzi wtyczki. Inny zestaw
  narzędzi, „Home Assistant”, czyta wszystko bez względu na to, co udostępniono; dostają go tylko
  administratorzy, a serwer MCP też go oferuje, chyba że w jego ustawieniach wybierzesz inaczej.
- **Pompa.** Odpowiedź podaje, która pompa jest wybrana, tylko gdy jej encja jest udostępniona;
  inaczej mówi, że jakaś jest ustawiona. Przełączniki Home Assistant też udostępnia sam, a
  udostępniony przełącznik pompy asystent może włączać i wyłączać. Jeśli tego nie chcesz, przestań go
  udostępniać.
- **Encja, która wstrzymuje ogrzewanie,** jest podawana tylko, gdy też jest udostępniona; inaczej
  odpowiedź mówi, że jakaś jest ustawiona. Udostępniony przełącznik lub pomocnik asystent może włączać i
  wyłączać. Jeśli tego nie chcesz, przestań go udostępniać.
- **Strefa bez mechanizmu** jest opisana jako „Nie wybrano”.
- **Żadnych starych liczb.** Gdy odpowiedź wtyczki jest za stara albo domu nie dało się ocenić,
  narzędzia nie podają żadnej liczby o strefach razem ani o wezwaniu.

**Jedna udostępniona encja otwiera wszystkie cztery narzędzia,** także ustawienia. Dostaje je każdy
użytkownik i każda aplikacja, która może korzystać z asystenta, nie tylko administratorzy.

**Prywatność.** Odpowiedzi narzędzi trafiają do wybranego przez Ciebie dostawcy AI. Może z nich
wynikać, kiedy dom jest ogrzewany, jakie są w nim temperatury i jak nazywają się pomieszczenia.

<a id="link-with-vt"></a>

## 5. Połączenie z Versatile Thermostat

Wtyczka czyta strefy VT i odpowiada na pytanie VT o kocioł. Wszystkie polecenia wysyła VT.

**Co wtyczka czyta.** Dla każdego termostatu, który liczy kocioł centralny VT: jego tryb,
temperaturę, nastawę, zapotrzebowanie, to, czy podaje, o ile prosi, czy jego zawór lub
przekaźnik jest otwarty, cykl przekaźnika i jego moc. Czyta to przez interfejs wtyczek VT, a nie z
encji. O kotle centralnym czyta polecenia, opóźnienie załączenia i oba progi. Próg mocy to coś więcej niż
rezerwa: uruchamia kocioł dla stref według mocy.

**Co wtyczka daje.** Jedną odpowiedź, grzać albo nie grzać, gdy VT pyta. Po każdym sprawdzeniu
prosi VT, by zdecydował jeszcze raz, jeśli ostatnie polecenie VT różni się od odpowiedzi.

**Co wtyczka zapisuje.** Do kotła nic. Do VT tylko jedno: liczbę aktywnych urządzeń, ustawianą na
jeden, gdy potwierdzisz to w naprawie ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).

**Automatyzacje, które zmieniają progi VT.** Ta, która zmienia próg mocy, zmienia też to, kiedy kocioł
uruchamiają strefy według mocy i gdzie kończy się trwające wezwanie. Próg podniesiony tak, że strefy
proszą o mniej niż próg minus histereza, albo ustawiony na 0, zatrzymuje kocioł, chyba że wezwanie trzyma
strefa według temperatury albo własnymi watami. Wtyczka zauważa zmianę przy najbliższym sprawdzeniu, czyli
w ciągu 30 s. Liczba aktywnych urządzeń steruje kotłem tylko wtedy, gdy decydują progi VT.

**Podtrzymanie VT** (keep-alive: opóźnienie w konfiguracji kotła centralnego VT, po którym VT
powtarza polecenie dla kotła) zostaje po stronie VT i działa dalej. Jeśli wezwanie do grzania
mówi „Grzać”, a kocioł zostaje wyłączony, zajrzyj do dziennika VT, do polecenia i do
podtrzymania.

**Opóźnienie załączenia VT** (w konfiguracji centralnej VT) to czas dla zaworów: VT odlicza je, zanim
włączy kocioł, a wtyczka pilnuje, by w tym czasie zawór był otwarty
([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).

**Czego wtyczka nie widzi.** Przełącznika, który zawodzi w trakcie działania, kotła, który nie
reaguje, kotła przełączonego ręcznie, startu wstrzymanego gdzie indziej. Nie ma naprawy dla kotła, który nie poszedł za poleceniem: VT zapisuje w dzienniku, co
robi ze swoimi poleceniami. Jedyny przypadek, o którym wtyczka mówi, to wyłączenie kotła
centralnego VT, gdy kocioł pracował („Kocioł mógł zostać włączony”).

**Pompy ciepła.** W trybie „tylko chłodzenie” wtyczka mówi „nie grzać”, więc pompa ciepła
przełączana jako kocioł centralny VT nie dostaje wezwania do chłodzenia.

<a id="safety"></a>

## 6. Bezpieczeństwo: kto kiedy decyduje

**Wtyczka decyduje**, dopóki działa: oceniła dom w ciągu ostatnich 2 minut. Jej odpowiedź, grzać
albo nie grzać, jest tym, co VT dostaje, gdy pyta. Polecenia wysyła VT. Gdy przez chwilę nie może
ocenić domu, jej ostatnia odpowiedź obowiązuje najwyżej 2 minuty, a „grzać” tylko wtedy, gdy VT mówi,
że kocioł pracuje, a nic nie wstrzymuje ogrzewania.

**Encja może wstrzymać ogrzewanie,** jeśli wybierzesz ją na stronie „Dom” ([12.1](#121-dom)). Zmienia
tylko „grzać” na „nie grzać”, nigdy odwrotnie. Gdy decydują progi VT, decydują bez względu na to, co mówi
ta encja.

**Własne progi VT decydują** (liczba aktywnych urządzeń i moc), gdy wtyczka nie działa:

- jest wyłączona, usunięta albo przeładowywana, albo Home Assistant się zatrzymuje;
- VT nie umie jej zapytać (starszy VT) albo inna wtyczka zajmuje jedyne miejsce VT na decydenta;
- nie może odczytać stref VT albo jej ostatnie sprawdzenia się nie powiodły, a jej ostatnia
  odpowiedź jest starsza niż 2 minuty. Po takiej przerwie odpowiada znów, gdy jej sprawdzenia
  przechodzą bez przerwy przez 3 minuty.

**Milczące termometry.** Strefa bez świeżej temperatury nie liczy się w żadnym mechanizmie. **Gdy
milczą wszystkie termometry, nie ma grzania, od razu, a progi VT nie przejmują decyzji.** Po 15
minutach mówi o tym naprawa. Jeśli żądanie bezpieczeństwa w Versatile Thermostat jest ustawione na
0 %, VT wyłącza takie strefy i mówi o tym tylko własne powiadomienie bezpieczeństwa VT. Gdy zamilknie
czujnik zewnętrzny, VT prosi domyślnie tylko o jedną dziesiątą mocy strefy: według mocy to
często za mało, by uruchomić kocioł. Pamiętaj o tym wszystkim tam, gdzie do domu może dojść mróz.

**Dlaczego progi VT nie powinny być oba wyłączone.** To jedyne ogrzewanie, jakie jest, gdy wtyczka
nie działa, także po jej wyłączeniu lub usunięciu. Oba wyłączone to brak grzania w ogóle. Naprawa
„Oba progi Versatile Thermostat są wyłączone” może to naprawić: po potwierdzeniu wtyczka ustawia liczbę
aktywnych urządzeń na jeden i sprawdza, czy VT to przyjął. To jedyny zapis wtyczki do VT. Nigdy nie
rusza progu, który jest włączony, a gdy nie może odczytać progów, niczego nie zmienia. Próg mocy,
którego potrzebują strefy według mocy, ustawiasz w VT samodzielnie.

**Próg mocy jako rezerwa.** Gdy wtyczka nie działa, VT decyduje według tego progu i liczy też strefy z
zamkniętymi zaworami, więc kocioł może pracować przy wszystkich zaworach zamkniętych. Instrukcja VT nie
zaleca tego progu przy zaworach. Jeśli to dla Ciebie ryzyko, zostaw 0 i wybierz wołanie według
temperatury albo podaj każdej strefie według mocy własne „Sama od”.

<a id="repairs"></a>

## 7. Naprawy

Gdy coś wymaga Twojej uwagi, wtyczka zgłasza naprawę w Naprawach Home Assistanta. Większość napraw
pojawia się dopiero wtedy, gdy ich przyczyna trwa już jakiś czas, więc krótkie zakłócenie niczego nie
zgłosi: po 15 minutach te o VT, mocy stref, opóźnieniu i zaworach, po 5 minutach „Kocioł mógł zostać
włączony”, po godzinie te o strefie, której danych nie da się użyć albo która wciąż jest dużo za
zimna, oraz o encji wstrzymującej ogrzewanie, której nie da się odczytać. Od razu pojawiają się: VT, który nie umie zapytać wtyczki, inna wtyczka na jej miejscu,
„Części ustawień nie dało się użyć”, „Wybierz, jak te strefy mają wołać kocioł” i wyłączony próg mocy.
Naprawa znika sama, gdy przyczyna ustąpi; „Strefa ... ciągle prosi o ciepło” możesz też zamknąć sam
([7.1](#71-strefa-która-ciągle-prosi)). Naprawy strefy czekają, dopóki brakuje VT albo nie pozwala on
wtyczce odczytać swoich stref, a także gdy ostatnie sprawdzenie samej wtyczki się nie powiodło, bo
wtedy każda strefa wyglądałaby na zepsutą z tej samej przyczyny.

**Versatile Thermostat**

- „Nie znaleziono Versatile Thermostat”: VT nie jest załadowany. Zainstaluj go lub włącz
  (13.1.0 lub nowszy).
- „Versatile Thermostat nie słucha wtyczki”: ten VT jest starszy niż 13.1.0 i nie
  umie zapytać wtyczki o kocioł lub nie daje jej odczytać stref, albo ją odrzucił. Decydują progi
  VT. Naprawa podaje Twoją wersję VT. Zaktualizuj VT do 13.1.0 lub nowszego i uruchom ponownie Home
  Assistant: wtyczka od razu zacznie decydować. Jeśli masz wystarczająco nowy, zajrzyj do
  dziennika.
- „O kotle decyduje już inna wtyczka”: VT ma jedno miejsce na decydenta, a zajmuje je inna
  wtyczka. Zostaw jedną, potem uruchom tę wtyczkę ponownie.
- „Kocioł mógł zostać włączony”: kocioł centralny został wyłączony w VT, gdy kocioł pracował. Teraz
  nic go nie wyłączy: wyłącz go ręcznie. Naprawa znika, gdy kocioł centralny jest znów włączony
  albo gdy Home Assistant się zrestartuje.
- „Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką”: VT nie pyta wtyczki albo nie
  może przełączać kotła. Sprawdź, czy kocioł centralny ma obie komendy i czy żadna z jego encji nie
  jest wyłączona, potem przeładuj VT. Dopóki to nie jest w porządku, wtyczka nie zaczyna nowego
  „Grzać”.
- „Versatile Thermostat nie ma zwłoki trybu bezpiecznego”: wtyczka nie wie, kiedy przestać ufać
  temperaturze stref, które wymienia, i przyjmuje 60 minut. Wpisz zwłokę trybu bezpiecznego w
  ustawieniach zaawansowanych VT, centralnych albo strefy.
- „Kocioł może ruszyć, zanim zawory się otworzą”: „Opóźnienie załączenia” w VT wynosi 0 albo go nie
  podano. Ustaw czas, którego najwolniejszy zawór potrzebuje, żeby się otworzyć, a każdemu
  termostatowi z przekaźnikiem cykl 30 minut
  ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)). Zignoruj ją tylko wtedy, gdy nie masz
  przekaźników, a zawory otwierają się od razu.
- „Oba progi Versatile Thermostat są wyłączone”: patrz
  [Bezpieczeństwo](#6-bezpieczeństwo-kto-kiedy-decyduje). Otwórz naprawę i potwierdź „Ustaw liczbę
  aktywnych urządzeń”: liczba będzie wtedy równa jeden.
- „Próg mocy w Versatile Thermostat jest wyłączony”: wymienione strefy wołają według mocy, a bez
  progu nie uruchomią kotła. Ustaw go w kotle centralnym VT, podaj strefie „Sama od” albo wybierz
  według temperatury ([4.1](#41-kiedy-wtyczka-wzywa-kocioł)). Jeśli próg jest ustawiony, sprawdź, czy
  jego encja nie jest wyłączona: gdy w ogóle nie da się go odczytać, naprawa pojawia się po 15 minutach.
- „Próg mocy w Versatile Thermostat jest nieosiągalny”: strefy według mocy, z których żadna nie ma
  „Sama od”, mają razem mniej mocy niż próg. Nigdy nie uruchomią kotła, także w domu ze strefami
  według temperatury. Zmniejsz próg i sprawdź też jego jednostkę: VT może pokazywać tę samą liczbę w kW
  zamiast w W. Możesz też podać którejś strefie „Sama od” albo wybrać dla niej temperaturę.
- „Kocioł centralny Versatile Thermostat nie liczy żadnej strefy”: zaznacz kocioł centralny w
  termostatach, które grzeją z kotła.

**Strefy** (nazwa strefy jest w tytule albo w treści)

- „Wybierz, jak te strefy mają wołać kocioł”: dla wymienionych stref nie wybrano mechanizmu. Dopóki
  go nie wybierzesz, nie wołają kotła i mogą wystygnąć. Wybierz „Mechanizm” na stronie „Strefy”
  ([12.3](#123-który-mechanizm-dla-której-strefy)) albo ustaw kilka w „Wiele stref naraz”
  ([12.2](#122-strefy)).
- „Strefy bez podanej mocy nie uruchomią kotła”: wymienione strefy wołają według mocy, a bez mocy
  proszą o 0 W. Wpisz „Moc urządzenia” w VT; jeden kilowat wpisz w watach ([12.4](#124-moc-strefy)).
- „Nie podano mocy niektórych stref”: według temperatury taka strefa liczy się jak przeciętna. Wpisz jej
  moc w ten sam sposób.
- „Strefa ... nie może wołać kotła według mocy”: strefa jest ustawiona na moc, ale jej termostat nie
  podaje, o ile prosi. Wybierz dla niej temperaturę.
- „Żadna strefa nie mówi, czy jej zawór jest otwarty”: kocioł rusza tylko wtedy, gdy wiadomo, że choć
  jeden zawór jest otwarty, więc teraz nie jest wołany. Sprawdź zawory, przekaźniki i głowice, a potem
  przeładuj VT.
- „Żaden termometr się nie odzywa”: żadna działająca strefa nie ma świeżej temperatury, więc kocioł
  nie jest wołany. Sprawdź termometry, ich baterie i łączność.
- „Strefa ... jest dużo poniżej nastawy i nie dostaje ciepła”: od godziny kocioł ani razu nie pracował
  przy otwartym zaworze tej strefy, a brakuje jej 2 °C lub więcej. Strefa nie może wołać sama, potrzebuje za mało,
  by uruchomić kocioł, jej zawór się nie otwiera lub zamyka się, zanim minie „Opóźnienie
  załączenia”, albo ogrzewanie wstrzymuje encja wybrana w ustawieniach. Naprawa tylko informuje: wtyczka
  nie chroni strefy przed mrozem.
- „Strefa ... jest dużo poniżej nastawy, a ogrzewanie jest wstrzymane”: ta sama strefa, gdy wybrana
  encja od godziny albo dłużej bez przerwy wstrzymuje ogrzewanie. Sprawdź, co wstrzymuje kocioł. Jeśli
  encja jest włączona, gdy kocioł grzeje, albo tylko dlatego, że nic go nie woła, to zły wybór: wyczyść
  pole na stronie „Dom” ([12.1](#121-dom)). Wtyczka nie chroni strefy przed mrozem.
- „Nie można dotrzeć do strefy ...”: przeładuj VT; napraw wpis samego termostatu, jeśli pokazuje
  błąd.
- „Strefa ... nie jest gotowa”: VT od dawna nie zgłosił jej gotowości, często to niedostępne
  urządzenie. Sprawdź jej urządzenia.
- „Strefa ...: jej dane są za stare albo nieznane”: sprawdź jej czujnik temperatury, jej stan w VT i
  to, czy zwłoka trybu bezpiecznego w VT nie jest krótsza niż przerwy między odczytami czujnika.
  Dopóki to trwa, strefa się nie liczy: nie woła kotła ani sama, ani z innymi.
- „Strefa ... jest w trybie bezpieczeństwa Versatile Thermostat”: VT nie ufa danym strefy. Strefa
  wraca, gdy VT wyjdzie z trybu bezpieczeństwa.

Dopóki trwa któraś z czterech ostatnich, wtyczka pomija strefę w wezwaniu kotła.

- „Strefa ... ciągle prosi o ciepło”: patrz [7.1](#71-strefa-która-ciągle-prosi).
- „Strefa ... prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko”: strefa prosi od dawna
  (o jedną dziesiątą pełnej mocy lub więcej), ale jej zawór lub przekaźnik nigdy nie był otwarty na tyle długo, by kocioł ją
  ogrzał. Przy przekaźniku ustaw strefie w VT cykl 30 minut, przy grzejniku tak samo jak przy
  podłogówce: przekaźnik musi być włączony dłużej, niż wynosi „Opóźnienie załączenia”. Przy zaworze
  sprawdź jego próg otwarcia w VT. Przy głowicy sprawdź, czy jest włączona.
- „Strefa ... nigdy nie zawoła kotła”: strefa jest włączona, ale VT nie podaje jej prośby o ciepło.
  Sprawdź termostat i jego urządzenia w VT.

**Wtyczka**

- „Części ustawień nie dało się użyć”: zapisane ustawienia, których nie dało się użyć, wróciły do
  domyślnych. Naprawa je wymienia, strefę po nazwie. Otwórz opcje; „Zapisz i zakończ” zapisuje wartości domyślne i naprawa znika.
- „Nie da się odczytać encji, która wstrzymuje ogrzewanie”: od godziny wybranej encji nie ma albo nie ma
  ona stanu. Nic teraz nie wstrzymuje ogrzewania: wtyczka decyduje jak bez niej. Wybierz encję ponownie na
  stronie „Dom” albo wyczyść pole.

### 7.1 Strefa, która ciągle prosi

Ta naprawa mówi, że strefa ciągle prosi o więcej ciepła, niż dostaje: jej regulator chciał pełnej mocy
przez ponad 70 % czasu pracy strefy, po co najmniej 40 godzinach pracy. Możliwe przyczyny: nastawa za
wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej,
uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. Decyzja wtyczki się nie zmienia.

Gdy usuniesz przyczynę, otwórz naprawę i potwierdź: wtyczka zacznie liczyć czas strefy od zera. Naprawa
znika też sama: godzinę po spadku tego udziału, a od razu, gdy ustawisz, że strefa nie może sama wołać
kotła, bo taka strefa nie jest w ten sposób oceniana.

<a id="state-diagram"></a>

## 8. Diagram stanów sterowania

Diagram pokazuje, kto decyduje o kotle i co przenosi decyzję z jednego na drugie.

```mermaid
stateDiagram-v2
    state "Decydują własne progi VT" as Thresholds
    state "Decyduje wtyczka" as Plugin {
        state "Nie grzać" as Idle
        state "Grzać" as Heat
        [*] --> Idle
        Idle --> Heat: wystarczają otwarte strefy jednego mechanizmu
        Heat --> Idle: nic już nie trzyma wezwania albo żaden otwarty zawór nie może podtrzymać pracy
        Idle --> Heat: w wezwaniu jeden z jego przekaźników znów się włączył
    }

    [*] --> Thresholds
    Thresholds --> Plugin: VT pyta wtyczkę, a ona ma świeżą odpowiedź
    Plugin --> Thresholds: ostatnie udane sprawdzenie jest starsze niż 2 minuty
    Plugin --> Thresholds: wtyczka jest wyłączona, usunięta albo przeładowywana
```

Uwagi do diagramu:

- Gdy jej miejsce zajmuje inna wtyczka albo VT nie umie zapytać, progi decydują cały czas.
- Po przerwie dłuższej niż 2 minuty wtyczka odpowiada znów, gdy jej sprawdzenia przechodzą bez
  przerwy przez 3 minuty. Pierwsze sprawdzenie po starcie odpowiada od razu.
- Dopóki wybrana encja wstrzymuje ogrzewanie, odpowiedź to „Nie grzać”
  ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).
- „Grzać” i „Nie grzać” to odpowiedź wtyczki, a nie płomień: polecenie wysyła VT, a własne
  sterowanie kotła może je wstrzymać.

<a id="entities"></a>

## 9. Encje

Wtyczka tworzy jedno urządzenie, o nazwie wtyczki. Jej czujniki są zapisywane po każdym sprawdzeniu,
więc są niedostępne do pierwszego sprawdzenia i po zatrzymaniu wtyczki. Wezwanie do grzania i
czujniki tylko pokazują; żaden z nich nie jest poleceniem. Wtyczka nie ma przełączników ani encji
liczbowych. Gdy ostatnie sprawdzenie wtyczki się nie powiodło, jej odpowiedź obowiązuje najwyżej 2
minuty. „Dlaczego” przy wezwaniu do grzania pokazuje „Ostatnie sprawdzenie wtyczki nie powiodło się”,
zgodność pokazuje „Nie porównano”, a czujniki próśb stref są nieznane i mają puste wszystkie
atrybuty.

Poniższe identyfikatory to te, które Home Assistant wygenerowałby z polskich nazw dla wpisu
wtyczki i strefy o nazwie „Salon”. Sprawdź identyfikatory w swoim Home Assistancie.

**Wezwanie do grzania** (`binary_sensor.zone_boiler_demand_wezwanie_do_grzania`). Odpowiedź
wtyczki dla VT: „Grzać” albo „Nie grzać”. Pokazuje stan nieznany, gdy wtyczka nie ma odpowiedzi,
której można zaufać, i wtedy decydują progi VT. To jest to, co VT dostaje, gdy pyta; nie sygnał dla
Twoich automatyzacji, by według niego przełączały kocioł. Gdy „Sterowanie” mówi, że VT nie umie
zapytać wtyczki albo że decyduje inna, pokazuje tylko to, co wtyczka by odpowiedziała. Atrybuty mówią,
dlaczego:

- „Odpowiedź wtyczki”: „Grzać”, „Nie grzać” albo „Decydują progi Versatile Thermostat”.
- „Dlaczego”: powód, słowami. Na przykład „Jedna strefa sama woła kocioł”, „Otwarte
  strefy razem wołają kocioł”, „Strefy potrzebują ciepła, ale razem jeszcze za mało, żeby uruchomić
  kocioł”,
  „Wezwanie trwa, ale przekaźniki jego stref są teraz wyłączone: nie grzać, aż któryś się włączy”, „Strefy
  potrzebują ciepła, ale droga dla wody nie jest jeszcze gotowa”, „Strefy potrzebują ciepła, ale encja
  wybrana w ustawieniach wstrzymuje ogrzewanie”, „Żadna strefa, która może wołać, nie potrzebuje ciepła”.
- „Sterowanie”: czy VT idzie za wtyczką: „Versatile Thermostat pyta wtyczkę”, „Czekanie, aż
  Versatile Thermostat zapyta wtyczkę”, „Ten Versatile Thermostat nie umie zapytać wtyczki”, „W
  Versatile Thermostat decyduje inna wtyczka” albo „Kocioł centralny w Versatile Thermostat nie
  jest ustawiony dla wtyczki”.
- „Co mówią progi Versatile Thermostat” („Grzać” albo „Nie grzać”) i „Komenda kotła przed ostatnim
  pytaniem Versatile Thermostat” („Włączony” albo „Wyłączony”), oba takie, jakie były przy ostatnim
  pytaniu VT.
- „O ile mocy proszą strefy (W)”, dla stref według mocy, „Próg mocy z Versatile Thermostat (W)” oraz,
  dopóki strefy według mocy razem trzymają wezwanie, „Koniec, gdy strefy proszą razem o mniej niż (W)”.
- Strefy: „Strefy, które się liczą” z mechanizmem i watami albo niedogrzaniem każdej, „Strefy, dla
  których trwa wezwanie”, „Strefy, które liczą się tylko razem z innymi”, „Strefy, które potrzebują
  ciepła, ale nie są otwarte”, „Strefy, których nie da się odczytać” i „Strefy brane pod uwagę”.

**Zgodność z regułą Versatile Thermostat**
(`sensor.zone_boiler_demand_zgodnosc_z_regula_versatile_thermostat`). Odpowiedź wtyczki
obok tego, co mówią progi VT, porównywana tylko tam, gdzie VT pyta: „Zgodne”, „Reguła Versatile
Thermostat mówi grzać, wtyczka nie”, „Wtyczka mówi grzać, reguła Versatile Thermostat nie” albo
„Nie porównano”. Atrybut „Od” mówi, od kiedy.

**Dwa liczniki minut.**

- „Czas, gdy reguła Versatile Thermostat mówiła grzać, a wtyczka nie”: minuty, przez które progi
  VT mówiły grzać, a wtyczka nie. To minuty, a nie zaoszczędzony gaz: część z nich to ciepło, które
  przychodzi później, w trochę chłodniejszym pokoju.
- „Czas, gdy wtyczka mówiła grzać, a reguła Versatile Thermostat nie”: minuty, przez które wtyczka
  mówiła grzać, a progi VT nie. To ciepło, na które strefa musiałaby inaczej czekać.

Oba zachowują sumę po restartach. Każdy ma atrybuty „Liczba przypadków” i „Liczone od”. Jak je
czytać:

- VT działa na końcach cykli swoich stref. Kilka minut przy każdej
  zmianie to więc kwestia czasu, nie błędna decyzja. Czytaj minuty razem z liczbą przypadków: dużo
  krótkich przypadków po kilka minut to kwestia czasu; kilka długich przypadków to prawdziwe
  różnice.
- Strefa, która nie może sama wołać kotła, powoduje wzrost pierwszego licznika tam, gdzie progi VT
  nadal ją liczą.
- Czasu, gdy encja wstrzymuje ogrzewanie, wtyczka nie porównuje i nie liczy w żadnym liczniku; zgodność
  pokazuje „Nie porównano”. Nie liczy się on też strefie, która ciągle prosi ([7.1](#71-strefa-która-ciągle-prosi)).
- Restart Home Assistanta albo wtyczki zachowuje sumy. Awaria albo zanik prądu może skasować
  ostatnie 10 minut. Opóźnienie załączenia w VT nie jest liczone.

**Jeden czujnik prośby na strefę** (`sensor.zone_boiler_demand_prosba_strefy_salon`), o nazwie
„Prośba strefy Salon”. Jego stan to „Nie potrzebuje ciepła”, „Potrzebuje ciepła” albo „Pominięta
(wyłączona, otwarte okno albo chłodzi)”. Jest nieznany, gdy strefy nie da się odczytać i gdy nie
wybrano jej mechanizmu. Strefa dostaje swój czujnik prośby, gdy kocioł centralny VT zaczyna ją
liczyć. Gdy VT przestaje ją liczyć, jej czujnik znika, a wraca, z tym samym identyfikatorem, gdy
strefa jest znów liczona. Atrybuty mówią, dlaczego:

- „Mechanizm”: „według temperatury”, „według mocy” albo „Nie wybrano”.
- „Udział w wezwaniu kotła”: na przykład „Woła kocioł”, „Liczy się razem z
  innymi strefami”, „Potrzebuje ciepła, ale jej zawór jest zamknięty”, „Potrzebuje ciepła, ale jej
  głowica (lub inne urządzenie grzewcze) jest wyłączona”, „Jej zawór jest otwarty, ale nie na jej prośbę:
  nie liczy się”, „Dość ciepło, nie woła”. „Potrzebuje ciepła, ale w VT brakuje progu
  mocy albo jej mocy: jej waty się nie liczą” dotyczy strefy według mocy.
- Według temperatury: „Własny próg (poniżej nastawy)” (przy takim braku woła sama) i „Ile zostało, aż będzie miała
  dość”.
- Według mocy: „O ile mocy prosi (W)”, „Moc strefy (W)”, „Sama od (W)” (puste, gdy nigdy sama nie woła) i
  „Koniec, gdy prosi o mniej niż (W)” (tylko dopóki wezwanie trzymają jej własne waty; 0: aż o nic nie
  prosi).
- „W trwającym wezwaniu” („wołała kocioł” albo „dołączyła”), „Wezwanie trwa dla niej”, „Może wołać
  kocioł sama”, „Otwarta dość długo”.
- „Zapotrzebowanie (%)”, „Poniżej nastawy (minus: powyżej)” z „Jednostka niedogrzania” (°C albo °F,
  jak w Twoim Home Assistancie).
- „Wstrzymana, bo”, „Problem”, „Udział czasu z pełnym zapotrzebowaniem (%)”, „Prosi o ciepło niemal
  bez przerwy” i „Nigdy nie wezwie kotła”.

Czujniki stref to encje diagnostyczne. Strefa przemianowana w VT zachowuje nazwę swojego czujnika,
dopóki wtyczka się nie przeładuje; encję można też przemianować ręcznie.

**Brak ciepła z kotła** (`binary_sensor.zone_boiler_demand_brak_ciepla_z_kotla`). Czy grzejniki nie
dostają ciepła z kotła. „Brak ciepła” to stan „włączony” tego czujnika, „Ciepło dostępne” to „wyłączony”.
Własna decyzja wtyczki od niego nie zależy.

- Wyłącza się, gdy tylko VT włączy kocioł.
- Gdy encja wstrzymuje ogrzewanie, włącza się tak jak po każdym zatrzymaniu.
- Gdy VT wyłączy kocioł, woda jeszcze przez jakiś czas grzeje. Czujnik włącza się po ustawionych
  minutach, domyślnie 5. Jeśli wybierzesz encję pompy kotła, włącza się, gdy pompa stoi od minuty, a gdy
  pompa nigdy nie staje, po godzinie. Ustawienia są w [12.1](#121-dom).
- Jest nieznany, gdy VT nie pyta wtyczki albo stan kotła nie jest znany.
- „Dlaczego” podaje powód, na przykład „Kocioł wyłączony, woda jeszcze grzeje” albo „Kocioł wyłączony,
  ustawione minuty minęły”. „Pompa kotła” mówi „Pracuje”, „Stoi”, „Nie da się odczytać” albo „Nie
  wybrano”. Gdy pompy nie da się odczytać, liczą się minuty.

Karta ze zmianą na dobę jest wśród [przykładów](#13-przykłady-automatyzacji).

### 9.1 „Brak ciepła z kotła” i SmartPI

SmartPI, regulator dla termostatów VT, uczy się, jak nagrzewa się każdy pokój. Gdy kocioł odpoczywa,
zawór może być otwarty, a pokój i tak nie dostaje ciepła. Czujnik mówi o tym SmartPI. W SmartPI wybierz
go w polu **Heating unavailable entity**.

**Co robi SmartPI, gdy czujnik jest włączony.** Liczy moc grzania jako zero, więc nie uczy się na
grzejniku bez ciepła. Przestaje też sumować to, ile pokojowi brakuje (wstrzymuje całkowanie), i trzyma to
jeszcze przez chwilę po powrocie ciepła. Zapotrzebowanie stygnącej strefy rośnie wtedy wolniej, więc
strefa według mocy może zawołać kocioł trochę później. Strefa, która woła według
temperatury, woła, gdy tylko zrobi się za zimna.

**Kalibracja może nie znaleźć terminu.** SmartPI odkłada kalibrację, jeśli o tych samych godzinach w jednym
z dwóch poprzednich dni czujnik był włączony dłużej niż pół godziny bez przerwy albo przez ponad jedną
czwartą czasu. W łagodną pogodę kocioł odpoczywa tyle w większości godzin. Zamawiaj więc kalibrację w
godzinach, w których kocioł zwykle pracuje. Usunięcie czujnika z SmartPI pomaga tylko wtedy, gdy czujnik
jest w tej chwili wyłączony, i dopiero po trzech dniach.

**Nie podawaj czujnika w SmartPI, jeśli kocioł włącza coś jeszcze poza VT.** Wtyczka zna tylko polecenia
VT: czujnik mówiłby „brak ciepła” przy ciepłych grzejnikach, a SmartPI źle by się uczył.

<a id="data-updates"></a>

## 10. Jak często odświeżają się dane

- Wtyczka sprawdza każdą strefę co **30 s** i około **5 s** po zmianie termostatu, po zmianie stanu
  encji, która wstrzymuje ogrzewanie, albo po końcu cyklu VT. Gdy ta encja się włącza, sprawdzenie jest od
  razu. Zmiana progu mocy w VT nie wywołuje sprawdzenia: liczy się od najbliższego.

- Każda encja jest zapisywana po każdym sprawdzeniu. To, co wtyczka pokazuje w VTherm
  Dashboard i na jej kartach, odświeża się co **30 s**, a wykres co **5 minut**.
- „Brak ciepła z kotła” nie czeka na sprawdzenie: od razu idzie za poleceniem VT i za pompą. SmartPI
  czyta go raz w każdym swoim cyklu.
- Odpowiedź jest ważna **2 minuty**. Bez nowszej decydują progi VT ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).
- Temperatura strefy jest za stara, gdy przekroczy jej zwłokę trybu bezpiecznego w VT
  ([4.2](#42-ustawienia-każdej-strefy)).

<a id="what-stays-local"></a>

## 11. Co zostaje lokalnie

Wszystko, z jednym wyjątkiem, który włączasz samodzielnie: to, co odpowiadają narzędzia dla
[asystentów AI](#47-asystenci-ai-mcp), trafia do wybranego przez Ciebie dostawcy AI. Sama wtyczka nie
łączy się z żadną usługą w chmurze i niczego nie wysyła poza Home Assistanta. Przechowuje tylko swoje
ustawienia, sumy liczników minut i kontroli oraz ostatnie 24 godziny dla wykresu w dashboardzie, we
własnym magazynie Home Assistanta, a jej encje trafiają do rejestratora Home Assistanta jak każde
inne. Pobrana diagnostyka nie zawiera nazw stref ani identyfikatorów encji
([14](#14-rozwiązywanie-problemów)).

<a id="options-and-risks"></a>

## 12. Opcje i ryzyko

Każda opcja ma ostrożną wartość domyślną. Jej formularz mówi w jednym lub dwóch zdaniach, co robi i
czym grozi; szczegóły są niżej.

Wtyczka ma jeden wpis dla całego domu. Ma dwie strony, „Dom” i „Strefy”, te same przy dodawaniu i w
opcjach. Na górze menu wymienia, co wtyczka znajduje w VT: że VT jest, jego kocioł centralny, czy VT
pyta wtyczkę, jego progi i liczone strefy.

- **Przy dodawaniu** zatwierdź „Dom” i na stronie „Strefy” wybierz mechanizm dla każdej strefy. Dopóki
  tego nie zrobisz, ostatni wiersz to „Konfiguracja niekompletna”; potem jest „Utwórz”. Gdy nie widać żadnej strefy, możesz skończyć, a mechanizmy wybrać później w „Strefy”; zapyta o nie
  naprawa. W opcjach ostatni wiersz to
  zawsze „Zapisz i zakończ”.
- Pole pojawia się tylko przy wyborze, do którego należy.
- Nic się nie zapisuje, dopóki nie wybierzesz tego ostatniego wiersza. Zamknięcie okna porzuca zmiany.
- Te same ustawienia są w VTherm Dashboard, w zakładce wtyczki ([4.5](#45-w-vtherm-dashboard)), bez
  „Wiele stref naraz”.
- Zapisane ustawienia działają od razu. Nic się nie restartuje, a zapis nie wyłącza kotła.
- Zapisywane są tylko wartości, które zmienisz; mechanizm strefy zapisuje się zawsze.
- Temperatury są w jednostce Twojego Home Assistanta, °C albo °F.
- Wiersze, które wtyczka pisze sama (co znalazła, co jeszcze zrobić, lista stref, uwagi z Twoimi
  wartościami), są w języku systemowym Home Assistanta. W zakładce wtyczki w VTherm Dashboard są w
  języku Twojego użytkownika.

### 12.1 Dom

| Ustawienie | Domyślnie (zakres) | Co robi | Za nisko albo za wysoko |
|---|---|---|---|
| „Próg” (strefy według temperatury) | 0,1 °C (0 do 2) | Gdy brakuje tyle, strefa o przeciętnej mocy sama uruchamia kocioł | Niżej: kocioł rusza wcześniej i częściej. Wyżej: w pokojach robi się chłodniej, zanim ruszy. Przy 0 uruchamia go każda strefa, której brakuje 0,05 °C lub więcej |
| „Koniec powyżej nastawy o” (strefy według temperatury) | 0,1 °C (0 do 0,5) | Strefa woła, aż będzie o tyle powyżej nastawy | Wyżej: dłuższa praca, mniej startów, trochę cieplej w pokoju. Dopóki regulator trzyma pokój między startem a tym końcem, kocioł jest wołany |
| „Jak długo brak musi trwać” (strefy według temperatury) | 0 minut (0 do 60) | Przez tyle czasu strefy muszą wystarczać, przy otwartym zaworze | Wyżej: krótki spadek niczego nie uruchomi, ale każda strefa czeka dłużej. Dochodzi do tego „Opóźnienie załączenia” z VT |
| „Histereza” (strefy według mocy) | 50 W (0 do 5000) | Wezwanie według mocy kończy się o tyle watów niżej, niż się zaczyna: poniżej progu mocy VT, a dla strefy „także sama, od podanej mocy” poniżej jej własnych watów | Większa: kocioł rzadziej rusza i staje, a grzeje dłużej. Mniejsza: staje wcześniej i może częściej ruszać. Przy 0 staje, gdy tylko waty spadną poniżej startu, jak przy progu samego VT. Tak duża jak próg albo większa: strefy trzymają wezwanie, aż żadna otwarta nie prosi |
| „Encja, która wstrzymuje ogrzewanie” | puste: `binary_sensor`, `input_boolean` albo `switch` | Dopóki jest włączona, wtyczka nie woła kotła | Encja włączona, gdy kocioł grzeje, albo tylko dlatego, że nic go nie woła: kocioł mógłby nigdy nie ruszyć |
| „Skąd wiadomo, że woda jeszcze grzeje” | „Podaję minuty”: 5 (0 do 60) albo „Encja mówi, że pompa pracuje” | Tylko dla czujnika „Brak ciepła z kotła” ([9.1](#91-brak-ciepła-z-kotła-i-smartpi)), nigdy dla kotła | Za mało minut: SmartPI słyszy „brak ciepła”, gdy woda jeszcze grzeje. Encja, która nie jest włączona zawsze, gdy pompa pracuje: czujnik zmienia się w złej chwili |

Im więcej stref według temperatury, tym prędzej uruchomią kocioł razem. Przy końcu 0 °C taka strefa
woła, gdy brakuje jej 0,1 °C.

„Jak długo brak musi trwać” nie pasuje do termostatu, który tylko sam się włącza i wyłącza:
każda jego przerwa trwająca 2 minuty lub dłużej zaczyna czas od nowa.

**Strefy według mocy** uruchamiają kocioł od progu mocy w kotle centralnym VT; strona pokazuje jego
wartość ([4.1](#41-kiedy-wtyczka-wzywa-kocioł)). Jedyne ich ustawienie tutaj to „Histereza”, pod
nagłówkiem „Strefy, które wołają według mocy”. Przy progu 350 W i histerezie 50 W kocioł rusza od
350 W, a staje poniżej 300 W. 50 W to tylko wartość na początek: zwiększ ją, gdy kocioł przy progu
rusza i staje raz po raz. W przerwie przekaźnika pomaga tylko tam, gdzie inne otwarte strefy nadal
proszą ([12.3](#123-który-mechanizm-dla-której-strefy)).

**Gdy coś innego wstrzymuje ogrzewanie.** Pole jest opcjonalne. Jest dla kotła, którego sterownik czasem
nie pozwala mu grzać: wybierz encję, która jest wtedy włączona, na przykład czujnik tego sterownika.
Nigdy nie wybieraj takiej, która jest włączona, gdy kocioł grzeje, albo tylko dlatego, że nic go nie
woła: kocioł mógłby nigdy nie ruszyć. Ani takiej, która reaguje na ciepłą wodę albo na własne krótkie
przerwy kotła: każde „nie grzać” cofa wezwanie kotła, a VT odlicza „Opóźnienie załączenia” od nowa. Jeśli
encja nigdy nie jest wyłączona tak długo, jak trwa to opóźnienie, kocioł nie ruszy. Własnych encji wtyczki
nie da się wybrać.

- **Wstrzymuje tylko „włączona”.** Wyłączona albo ze stanem, którego nie da się odczytać, niczego nie
  wstrzymuje. Jeden wyjątek: gdy encji nie da się odczytać w czasie wstrzymania, trwa ono jeszcze około
  dwóch minut, a potem wtyczka decyduje jak bez niej. Po restarcie albo przeładowaniu zaczyna od
  tego, co encja mówi wtedy.
- **Wezwanie trwa przez wstrzymanie.** Gdy się skończy, a strefy nadal potrzebują ciepła, kocioł
  rusza, gdy któryś zawór jest otwarty i minie „Opóźnienie załączenia” z VT. Jeśli kocioł już pracował w tym wezwaniu, grzeje też strefy, które
  są trochę za swoim startem, ale jeszcze nie u swojego końca.

### 12.2 Strefy

Strona wymienia strefy, które liczy kocioł centralny VT, z kilkoma słowami o każdej. Strefa bez
mechanizmu stoi na początku. Wybierz strefę, by ją ustawić, albo ustaw kilka naraz (pod tabelą).

| Ustawienie | Co robi | O czym pamiętać |
|---|---|---|
| „Mechanizm” | Według temperatury albo według mocy ([12.3](#123-który-mechanizm-dla-której-strefy)) | Trzeba go wybrać. Termostat, który nie podaje, o ile prosi, daje tylko temperaturę |
| „Może wołać kocioł sama” (według temperatury) | Wyłączone: strefa tylko pomaga innym strefom według temperatury | Gdy zimno jest tylko w tej strefie, nie dostanie ciepła, nawet w mróz |
| „Własny próg” (według temperatury) | „automatyczny, z mocy strefy” albo „podana wartość” od 0 do 2 °C: przy niej strefa woła sama | Wyższy próg: strefa woła później i mniej pomaga innym |
| „Kiedy ta strefa uruchamia kocioł” (według mocy) | „razem z innymi strefami”, „także sama, od podanej mocy” albo „nigdy sama, tylko pomaga innym” ([4.1](#41-kiedy-wtyczka-wzywa-kocioł)) | Trzeba wybrać. Strefa, która nigdy nie woła sama, nie dostanie ciepła, gdy zimno jest tylko w niej, nawet w mróz |
| „Sama od” (według mocy) | Waty, od których strefa woła sama: najwyżej tyle, ile ma mocy, i mniej niż próg VT. Jej wezwanie kończy się poniżej tych watów minus histereza | Wartość spoza tego zakresu nie zostanie zapisana, a komunikat poda granicę. Gdy VT ogranicza każdą prośbę (`max_on_percent`), wpisz mniej, bo inaczej strefa tam nie dojdzie |
| „Dogrzewanie, gdy inne strefy już skończyły” | Tylko gdy strefa nie może wołać sama | „gdy nadal zimno”: kocioł grzeje dalej, dopóki sama strefa wystarczałaby, by go uruchomić (według mocy: dopóki ma otwarty zawór i prosi co najmniej o próg minus histereza); przy grzejniku za słabym na mróz cały dzień. „nigdy”: strefa czeka, aż inne strefy znów uruchomią kocioł |

Strefa według mocy, która nie może wołać sama, nigdy nie jest dogrzewana sama, gdy ma mniej mocy niż próg
minus histereza, cokolwiek tu ustawisz. Dopóki grzeją się inne strefy, strefa, która nie może wołać sama,
grzeje się razem z nimi. Zawory innych pokoi nie podtrzymują pracy kotła przez jej przerwy.

**Wiele stref naraz.** Przy dwóch strefach lub większej ich liczbie lista na stronie „Strefy” ma
pozycję „Wiele stref naraz”. Ustawia, jak cała grupa woła kocioł:

1. Zaznacz strefy jednej grupy. Przy każdej widać jej moc i to, co ma ustawione.
2. W polu „Jak każda z nich ma wołać kocioł” wybierz „według mocy (TPI, Auto TPI, SmartPI), razem z innymi
   strefami”, „według mocy (TPI, Auto TPI, SmartPI), także sama, od podanej mocy” (wtedy podaj waty w polu
   „Sama od”) albo „według temperatury”.
3. Wybierz „Zastosuj”. Strona wraca bez zaznaczeń i bez wyboru, dla następnej grupy.
4. Gdy skończysz, wybierz „Zastosuj” bez zaznaczonych stref: wrócisz do menu. Nic się nie zapisuje,
   dopóki nie wybierzesz ostatniego wiersza menu.

Na przykład przy sześciu strefach:

- Zaznacz strefy 1, 2 i 3, wybierz według mocy, razem z innymi strefami, i „Zastosuj”.
- Zaznacz strefy 4 i 5, wybierz według temperatury i „Zastosuj”.
- Zaznacz strefę 6, wybierz według mocy, także sama, od podanej mocy, wpisz 800 W i „Zastosuj”.

Wtyczka niczego nie podpowiada: wybierasz dla każdej grupy. Strona wymienia strefy za małe, by same
osiągnąć próg VT: według mocy, razem z innymi strefami, taka strefa nie dostanie ciepła, gdy zimno jest
tylko w niej, nawet w mróz.

Waty muszą być mniejsze niż próg VT i pasować do każdej zaznaczonej strefy. Gdy do którejś nie pasują, nie
zostaną ustawione dla żadnej, a komunikat poda strefę i jej granicę; zmień liczbę albo odznacz tę strefę.
Wybór według mocy jest też odrzucany w całości, gdy zaznaczona strefa nie podaje, o ile mocy prosi.

Pozostałe ustawienia strefy („nigdy sama”, „Może wołać kocioł sama”, własny próg, dogrzewanie) są na
jej własnej stronie. Inny wybór niż dotąd je usuwa; „według temperatury” dla strefy, która już tak woła, je
zachowuje.

### 12.3 Który mechanizm dla której strefy

Nic nie jest wybrane za Ciebie, a w jednym domu można używać obu mechanizmów. Strefy jednego nie pomagają
strefom drugiego uruchomić kotła. Uważaj więc na małą strefę według mocy obok dużej, która woła według
temperatury i ma wysoki własny próg: podaj małej „Sama od”, bo inaczej może czekać godzinami
([wyniki](../technical/simulator-results.md#310-oba-mechanizmy-w-jednym-domu)).

**Według temperatury** pasuje do każdego termostatu. W symulatorze kocioł zwykle ruszał rzadziej niż przy
własnym progu mocy VT i grzał dłużej.

- Pokój najpierw trochę spada poniżej nastawy. Regulator, który grzeje z wyprzedzeniem (SmartPI,
  TPI), robi to na próżno, aż w strefie zrobi się za zimno.
- Wezwanie może trwać długo. Gdy regulator trzyma pokój między startem a końcem, koniec nie przychodzi,
  a kocioł sam ustala rytm przy otwartym zaworze.
- Termometr, który pokazuje kroki po 0,1 °C, działa krokami: strefa, która powinna zadziałać przy
  0,13 °C, działa przy 0,2 °C.
- Termostat, który nie podaje, o ile prosi, może używać tylko tego mechanizmu.

**Według mocy** działa jak próg mocy w VT, ale tylko dla otwartych stref. Pasuje, gdy kocioł ma iść
za regulatorami. Potrzebuje progu mocy w VT i mocy stref, a regulatorowi wierzy na słowo:

- Najwięcej zależy od wysokości progu. Przy wysokim kocioł rusza późno, a pokoje najpierw stygną
  ([12.5](#125-jak-dobrać-próg)).
- Regulator, który prosi o ciepło powyżej nastawy, też woła kocioł: TPI robi tak w mróz, a SmartPI, gdy
  się uczy.
- Strefa, której regulator stale prosi o mało, sama nigdy nie osiągnie progu. Regulator prosi o więcej,
  gdy pokój stygnie.
- Mała strefa może nigdy nie osiągnąć progu, nawet z całą swoją mocą
  ([4.1](#41-kiedy-wtyczka-wzywa-kocioł)).
- Strefy, których regulatory wciąż proszą o próg minus histereza, trzymają kocioł włączony cały
  dzień.
- Liczą się tylko otwarte zawory. Strefa na przekaźniku, która grzeje sama, kończy więc wezwanie przy każdej
  dłuższej przerwie przekaźnika, przy każdej histerezie. Gdy to za często, ustaw jej „według temperatury”:
  tam wezwanie trwa przez przerwę, a kocioł grzeje dalej, dopóki otwarty jest inny zawór, który może
  podtrzymać pracę.

### 12.4 Moc strefy

Wpisuje się ją w VT, w polu „Moc urządzenia” każdego termostatu. Dla grzejnika weź ją z karty
producenta, przy swojej temperaturze wody; strefa z dwoma grzejnikami ma sumę obu. Dla podłogówki
pomnóż powierzchnię podłogi przez waty na metr kwadratowy z projektu.

- **Według temperatury** liczy się tylko stosunek mocy stref: strefa liczy się najmniej jak połowa i
  najwyżej jak dwie strefy o medianie mocy. Bez mocy liczy się jak przeciętna. Nowa strefa w VT albo moc
  tam zmieniona przesuwa automatyczny próg każdej strefy.
- **Według mocy** liczą się same waty, wobec progu mocy w VT. Bez mocy strefa prosi o 0 W.

Brak mocy to: poniżej 20 W albo wartość 1, którą VT wpisuje sam. Dla 1 kW wpisz 1000 W. Takie strefy
wymienia naprawa.

### 12.5 Jak dobrać próg

Przez dwa tygodnie zostaw wartości domyślne. Potem, jeśli trzeba, zmieniaj jedną rzecz naraz:

| Co widzisz | Strefy według temperatury | Strefy według mocy |
|---|---|---|
| Kocioł rusza zbyt często | Wyższy próg albo wyższy koniec | Większa histereza albo wyższy próg mocy w VT |
| W pokojach jest za zimno | Niższy próg | Niższy próg mocy w VT |
| Mała strefa pozostaje zimna | Jej własny, niższy próg | „Sama od” albo niższe „Sama od” |
| Jedna strefa woła za chętnie | Jej własny, wyższy próg albo wyłącz jej wołanie sama | „nigdy sama, tylko pomaga innym” |

**Jaki próg mocy ustawić.** Nie ma wartości domyślnej. Pomyśl o najmniejszej strefie, która ma sama
uruchamiać kocioł, i o tym, o ile watów ma wtedy prosić, na przykład 350 W. Jeśli masz tam już jakiś
próg, sprawdź go: teraz decyduje także wtedy, gdy wtyczka działa. Zostaje też rezerwą VT i liczy wtedy
również zamknięte zawory ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).

W symulatorze przy progu około jednej trzydziestej mocy wszystkich stref razem w pokojach było ciepło
([wyniki](../technical/simulator-results.md#39-według-mocy-wobec-progu-mocy-vt)). W najmniejszym domu 350 W
było jedną piątą tej mocy: przy łagodnej pogodzie w najzimniejszym pokoju przez dużą część dnia było
trochę za zimno. Te przebiegi zrobiono z wcześniejszym końcem wezwania; obecnego nie symulowano. Jeśli
zimna zostaje tylko jedna mała strefa, daj jej „Sama od”, zamiast obniżać próg wszystkim. Histereza niech
będzie mniejsza niż próg.

Gdy brakuje czujnika mocy domu, VT 13.1.0 pokazuje próg w W bez przeliczenia: 1,5 kW zamienia się w 1,5 W.
Wtyczka trzyma się wtedy progu, który znała, aż zmieni się sama liczba. Jeśli uruchomi się w tym czasie, nie
zna innego i do powrotu czujnika kieruje się 1,5 W.

Nigdy nie zmieniaj dwóch rzeczy naraz, bo nie będzie wiadomo, która pomogła.

<a id="automation-examples"></a>

## 13. Przykłady automatyzacji

### 13.1 Pokój gościnny, który wzywa tylko przy gościach

Wtyczka nie ma przełącznika. Żeby pokój gościnny nie wołał kotła, gdy nikogo tam nie ma, niech
automatyzacja obniży mu nastawę w VT. Mówi o tym pomocnik „goście” (przełącznik logiczny, input
boolean). Zamień identyfikatory na te z Twojego Home Assistanta.

```yaml
automation:
  - alias: Gościnny ciepły, gdy są goście
    triggers:
      - trigger: state
        entity_id: input_boolean.goscie
        to: "on"
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.goscinny
        data:
          temperature: 20
  - alias: Gościnny obniżony, gdy gości nie ma
    triggers:
      - trigger: state
        entity_id: input_boolean.goscie
        to: "off"
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.goscinny
        data:
          temperature: 16
```

Przy niższej nastawie strefa woła rzadziej. Liczy się znów, gdy zabraknie jej ciepła jak na 16 °C.

### 13.2 Karta z tym, co wtyczka zmieniła

Liczniki minut zasilają długoterminowe statystyki Home Assistanta. Ta karta
pokazuje zmianę na dobę. Zamień identyfikatory na te z Twojego Home Assistanta.

```yaml
type: statistics-graph
title: Co wtyczka zmieniła
chart_type: bar
period: day
days_to_show: 14
stat_types:
  - change
entities:
  - sensor.zone_boiler_demand_czas_gdy_regula_versatile_thermostat_mowila_grzac_a_wtyczka_nie
  - sensor.zone_boiler_demand_czas_gdy_wtyczka_mowila_grzac_a_regula_versatile_thermostat_nie
```

<a id="troubleshooting"></a>

## 14. Rozwiązywanie problemów

- **Kocioł nie idzie za wtyczką.** Spójrz na atrybut „Sterowanie” wezwania do grzania
  ([9](#9-encje)). „Ten Versatile Thermostat nie umie zapytać wtyczki” znaczy, że decydują własne
  progi VT, dokładnie tak jak bez wtyczki. Zaktualizuj VT do 13.1.0 lub nowszego
  i uruchom ponownie Home Assistant: wtyczka od razu zacznie decydować. Jeśli masz
  wystarczająco nowy, odrzucił on wtyczkę: zajrzyj do dziennika. „W Versatile Thermostat decyduje inna wtyczka”:
  zostaw jedną z nich.
- **Wezwanie mówi „Grzać”, a kocioł stoi.** VT wysyła polecenie po swoim opóźnieniu załączenia. Potem
  zajrzyj do dziennika VT, do polecenia i do podtrzymania
  ([5](#5-połączenie-z-versatile-thermostat)).
- **Zimna strefa nie uruchamia kotła.** Powód podaje jej czujnik „Prośba strefy …”: „Mechanizm”,
  „Udział w wezwaniu kotła”, jej własny próg albo waty. Sprawdź, czy jej głowica jest włączona, czy jej
  zawór jest otwarty dość długo, czy może wołać sama i czy „Opóźnienie załączenia” nie wynosi 0 albo nie jest za długie. Przekaźnik
  włączony za krótko nigdy go nie uruchomi: ustaw cykl 30 minut
  ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).
- **Strefa według mocy nie uruchamia kotła.** Sprawdź, czy próg mocy w VT nie wynosi 0 i czy strefa ma
  wpisaną moc. Gdy jej moc jest mniejsza niż próg, podaj jej „Sama od” ([12.2](#122-strefy)).
- **Kocioł nie jest wołany, a „Dlaczego” mówi, że encja wybrana w ustawieniach wstrzymuje
  ogrzewanie.** To encja ze strony „Dom”. Sprawdź, co wstrzymuje kocioł. Jeśli encja jest włączona, gdy kocioł grzeje, albo tylko
  dlatego, że nic go nie woła, wyczyść pole ([12.1](#121-dom)).
- **Kocioł rusza zbyt często.** Każdemu przekaźnikowi daj cykl 30 minut, potem obejrzyj progi, próg mocy w
  VT, a przy strefach według mocy także histerezę ([12.1](#121-dom), [12.5](#125-jak-dobrać-próg)).
- **Kocioł rusza w ciepłym domu.** Strefa według mocy prosi o ciepło powyżej nastawy:
  przyjrzyj się jej regulatorowi ([12.3](#123-który-mechanizm-dla-której-strefy)).
- **Wezwanie trwa całą dobę.** Często jakaś strefa nigdy nie ma dość: jej grzejnik jest za słaby na taką
  pogodę albo jej regulator nie przestaje prosić (według mocy: strefy wciąż proszą o próg minus
  histereza). Która to, pokazuje „Wezwanie trwa dla niej” w czujnikach stref. Sprawdź jej nastawę i
  regulator. Albo ustaw, żeby nigdy nie wołała sama, a „Dogrzewanie, gdy inne strefy już skończyły” ustaw
  na „nigdy” ([12.2](#122-strefy)).
- **Wtyczka nie wymienia strefy.** Zaznacz kocioł centralny w tym termostacie, w VT.
- **Własne progi stref wyglądają dziwnie.** Wpisz w VT moc każdej strefy
  ([12.4](#124-moc-strefy)).
- **Karty nie ma na liście albo pokazuje błąd.** Odśwież stronę w przeglądarce. Gdy to nie pomoże, sprawdź,
  czy wtyczka jest włączona ([4.6](#46-karty-na-własnym-dashboardzie)).
- **Jest otwarta naprawa.** Co znaczy każda i co zrobić, mówi rozdział [Naprawy](#7-naprawy).
- **Dziennik.** Szczegółowe zapisy:

  ```yaml
  logger:
    logs:
      custom_components.vtherm_zone_boiler_demand: debug
  ```

### 14.1 Diagnostyka

Na stronie integracji „Pobierz diagnostykę” daje plik do zgłoszenia błędu. Zawiera wersje wtyczki,
Home Assistanta i VT, ustawienia wtyczki, jej ostatnie sprawdzenie w całości, to, co VT dostaje od
wtyczki i czy idzie za nią, zapisane sumy minut i stan jej napraw. Usuwa nazwy stref (mogą wskazywać
osoby) i każdy identyfikator encji. Identyfikatory wpisów VT zostają: są losowe i pozwalają osobie,
która utrzymuje wtyczkę, dopasować je do diagnostyki samego VT.

<a id="known-limitations"></a>

## 15. Znane ograniczenia

- Gdy każdy czujnik temperatury milczy dłużej niż zwłoka trybu bezpiecznego VT, nie ma grzania;
  pamiętaj o mrozie.
- Zwłoka trybu bezpiecznego w VT krótsza niż przerwy między odczytami czujnika może sprawić, że jego
  strefa nie będzie się liczyć.
- Obu mechanizmów się nie dodaje: dwie strefy, którym brakuje po trochu, jedna według temperatury, a
  druga według mocy, nie uruchomią kotła razem.
- „Opóźnienie załączenia” w VT to jedna liczba dla całego domu. Gdy ostatni otwarty zawór zamknie
  się, a inny dopiero zaczął się otwierać, kocioł staje i opóźnienie zaczyna się od nowa.
- Pompy pracującej dla ciepłej wody albo na polecenie z ręki wtyczka nie widzi.
- Po restarcie nic nie zostaje w pamięci: wezwanie zaczyna się od nowa.
- Chłodzenie nie jest sterowane: w trybie „tylko chłodzenie” wtyczka mówi „nie grzać”.
- Wtyczka nie widzi kotła, który nie poszedł za poleceniem VT.
- Wtyczka nie pozna, że encja, która wstrzymuje ogrzewanie, to zły wybór.
- Gdy zmienisz identyfikator tej encji, wybierz ją w opcjach jeszcze raz. Do tego czasu nic nie
  wstrzymuje ogrzewania; po godzinie mówi o tym naprawa.
- Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje.
  Encję można przemianować ręcznie.
- Na stronach ustawień wtyczki wiersze, które pisze sama (lista sprawdzeń, lista stref, uwagi z Twoimi
  wartościami), są w języku systemowym Home Assistanta, a nie Twojego użytkownika.
- Wykres zaczyna się pusty, a awaria albo zanik prądu zostawia w nim przerwę.
- Każde przeładowanie wtyczki zaczyna od nowa czas oczekiwania napraw.
- „Brak ciepła z kotła” idzie za ostatnim poleceniem VT, nie za kotłem. Nie widzi kotła zablokowanego przez
  awarię, kotła, który nie słucha, ani kotła, który grzeje wodę użytkową. Polecenie, którego VT nie zdołał
  wysłać, wychodzi na jaw dopiero przy następnym pytaniu VT, około dwóch minut później, a przy starcie
  jeszcze po opóźnieniu załączenia w VT.
- To jeden czujnik na cały dom: nie widzi strefy, której własny zawór jest zamknięty.
- Jego liczenie może zacząć się od nowa po restarcie, przeładowaniu wtyczki albo zapisie konfiguracji
  centralnej VT.
- Pompa, która pracuje dla wody użytkowej w chwili, gdy kończy się grzanie, wygląda jak pompa ogrzewania,
  najwyżej przez godzinę.
- Gdy zmienisz identyfikator encji pompy, wybierz ją w opcjach jeszcze raz. Do tego czasu liczą się minuty,
  a czujnik mówi, że pompy nie da się odczytać. Nie ma o tym naprawy.

<a id="removal"></a>

## 16. Usuwanie

**Wyłączenie wtyczki to wyłącznik.** W tej chwili decydują progi VT, więc najpierw je sprawdź
([6](#6-bezpieczeństwo-kto-kiedy-decyduje)). Usuń integrację na jej stronie w Home Assistancie. Jej
urządzenie i encje znikają razem z nią. VT dalej działa na własnych progach, tak jak przed
instalacją wtyczki.

[vt]: https://github.com/jmcollin78/versatile_thermostat

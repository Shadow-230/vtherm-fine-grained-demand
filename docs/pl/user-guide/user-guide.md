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
  wtyczkę o kocioł. Dopóki 13.1.0 jest wersją przedpremierową, zobaczysz ją dopiero, gdy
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
- **Strefy** to termostaty, które grzeją z kotła. Zaznacz w każdym z nich kocioł centralny, w VT.
  Te termostaty to strefy wtyczki.
- **Strefę, która nigdy nie powinna uruchamiać kotła**, także gdy wtyczka nie działa, odznacza się
  w kotle centralnym w VT. Przełącznik „Strefa … może wzywać kocioł” to coś innego: można go
  w każdej chwili włączyć z powrotem ([4.2](#42-przełącznik-każdej-strefy)).
- **Moc stref**, tylko jeśli chcesz, by moc była jeszcze jednym powodem grzania: wpisz w VT moc
  urządzenia każdego termostatu. Strefa bez niej nic nie dodaje, więc bez wpisanych mocy ten powód
  nigdy nie uruchomi kotła i nic o tym nie powie.
- **Zwłoka trybu bezpiecznego** w ustawieniach zaawansowanych VT jest wpisana. Mówi, jak stara może
  być temperatura strefy, zanim przestanie się jej ufać, a wtyczka używa tej samej granicy. Zobacz
  [stare temperatury](#41-kiedy-wtyczka-wzywa-kocioł).
- **Czujnik temperatury, który powtarza tę samą wartość**, po tej zwłoce wygląda na stary, a jego
  strefa przestaje prosić. Podaj termostatowi w VT encję „ostatnio widziany” tego czujnika.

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
   w menu na stronie wtyczki. Dopóki wydana jest tylko beta, zrób to najpierw: bez tego instalacja
   kończy się błędem.
3. Uruchom ponownie Home Assistant.

**Ręcznie:** pobierz z wydania plik `vtherm_zone_boiler_demand.zip`. Rozpakuj go do
`custom_components/vtherm_zone_boiler_demand/` w folderze konfiguracji Home Assistanta, potem
uruchom Home Assistant ponownie. Aktualizacje są wtedy po Twojej stronie.

Może istnieć tylko jeden wpis wtyczki: obsługuje cały dom. Po ponownym uruchomieniu przejdź przez
[szybki start](#3-szybki-start). **Gdy wybierzesz „Utwórz”, wtyczka od razu zacznie decydować o
kotle**, więc najpierw sprawdź progi VT: to one są rezerwą.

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

1. **Przygotuj VT.** Ustaw kocioł centralny z jego dwoma poleceniami, zaznacz go w każdym
   termostacie, który grzeje z kotła, i zostaw włączony przynajmniej jeden z progów
   ([Wymagania](#1-wymagania)).
2. **Dodaj wtyczkę.** Ustawienia → Urządzenia i usługi → Dodaj integrację →
   **Zone Boiler Demand for Versatile Thermostat**. Pierwszy formularz to „Ogólne”: poziom
   szczegółowości. Na początek wystarczy „Prosty”.
3. **Przejdź przez menu.** Na górze menu wymienia, co wtyczka znajduje w VT. Potwierdź „Kiedy
   grzać”; każda wartość jest domyślnie ostrożna. Dopóki nie potwierdzisz wszystkich części, ostatni
   wiersz to „Konfiguracja niekompletna”; potem zmienia się w „Utwórz”.
4. **Wybierz „Utwórz”.** Od tej chwili wtyczka decyduje o kotle.
5. **Spójrz na wezwanie do grzania.** Atrybut „Sterowanie” mówi, czy VT słucha wtyczki, a „Dlaczego”
   podaje powód odpowiedzi ([Encje](#9-encje)). Zajrzyj też do Napraw: wymieniają to, czego brakuje.
6. **Po tygodniu lub dwóch spójrz na liczniki.** Pokazują, jak długo odpowiedź wtyczki i własna reguła
   VT się różniły ([13.2](#132-karta-z-tym-co-wtyczka-zmieniła)).

<a id="how-it-works"></a>

## 4. Jak to działa

Wtyczka obserwuje dom strefa po strefie. Strefa to jeden termostat [Versatile Thermostat][vt]
(VT), który liczy kocioł centralny VT. Regulator strefy decyduje, ile ciepła jej trzeba. Wtyczka
decyduje, kiedy uruchomić dla niej kocioł, i mówi o tym VT.

**Decyduje wtyczka, polecenia wysyła VT.** Odpowiedź to „grzać” albo „nie grzać”. VT o nią pyta i
przełącza kocioł; wtyczka nigdy tego nie robi. Żeby ją zatrzymać, wyłącz ją albo usuń
([Bezpieczeństwo](#6-bezpieczeństwo-kto-kiedy-decyduje)).

Co zostaje po stronie innych:

- **Okna** należą do VT. Wykrywanie otwartego okna w VT wyłącza strefę; wtyczka to odczytuje i
  liczy strefę jako pominiętą.
- **Czasy kotła** (minimalny czas pracy, odpoczynek, opóźnienie przed zatrzymaniem) należą do
  kotła albo do tego, co nim steruje. Wtyczka żadnych nie ma.
- **Ciepło między strefami** to praca regulatorów samych stref (TPI i SmartPI z VT i tym
  podobne). Wtyczka nie zmienia tego, jak strefa reguluje; tylko odczytuje, ile strefa prosi.
- **Pomp, obiegów grzewczych i zaworów** wtyczka nie rusza. Dwa termostaty w jednym pokoju to dwie
  strefy i dwa głosy. Jeden termostat z dwoma grzejnikami to jedna strefa i jeden głos.

### 4.1 Kiedy wtyczka wzywa kocioł

Każda strefa, której brakuje ciepła, ma **głos**. Zimna strefa ma jeden głos, trochę zimna pół głosu.
Wtyczka dodaje głosy stref, które są naprawdę otwarte, i uruchamia kocioł od jednego głosu. Jedna
zimna strefa uruchamia więc kocioł, dwie trochę zimne też, a jedna trochę zimna sama nie. Wszystko to
można zmienić w ustawieniach; wartości domyślne są w [12](#12-opcje-i-ryzyko).

**Co daje strefie cały głos**

- **Zbyt długo jest poniżej nastawy.** Strefie od 5 minut brakuje do nastawy 0,2 °C lub więcej, chyba że w
  „Kiedy grzać” ustawisz inne wartości. Nie ma znaczenia, co mówi jej regulator.
- **Jest bardzo zimna.** Strefa, której przez 2 minuty brakuje 2 °C lub więcej, dłużej nie czeka.
- **Jej regulator chce prawie pełnej mocy.** Regulator to część VT, która ustala, jak mocno strefa
  grzeje, od 0 do 100 %. Od 95 % strefa prosi od razu. Ten powód można wyłączyć. Potrzebuje on
  regulatora, który pracuje w procentach; każda inna strefa prosi tylko z powodu temperatury.

**Co daje strefie pół głosu**

- **Jest trochę zimna.** Strefie przez 2 minuty brakuje, domyślnie, 0,15 °C lub więcej. Ten powód można wyłączyć.
- **Grzeje słabo, ale stale.** Ten powód jest wyłączony, dopóki go nie włączysz.

**Kiedy strefa przestaje prosić.** Strefa, która już prosi, prosi aż do nastawy, bez względu na powód.
Jeśli prosi z powodu regulatora, regulator musi też chcieć mniej niż 30 %. Domyślnie nastawa jest
osiągnięta, gdy brakuje mniej niż 0,05 °C. Gdy zawór strefy się zamknie, jej
głos przestaje się liczyć; nie przerywa go tylko krótka przerwa przekaźnika ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).

**Liczą się tylko otwarte strefy.** Strefa liczy się dopiero wtedy, gdy VT zgłasza jej zawór lub
przekaźnik jako otwarty przez czas potrzebny zaworowi, domyślnie 3 minuty. Dzięki temu kocioł nie
rusza w domu, w którym wszystkie zawory są zamknięte. Strefa, która się liczy, liczy się dalej przez
przerwę przekaźnika krótszą niż ten czas. Krótka przerwa w odczycie zaworu, poniżej 2 minut, nie
zaczyna tego czasu od nowa.

**Kocioł staje**, gdy żadna otwarta strefa już nie prosi.

**Moc** to jeszcze jeden powód, by ruszyć, wyłączony, dopóki nie podasz wartości startu. Wtyczka sumuje
otwarte strefy, którym brakuje ciepła, każdą jako jej moc wpisaną w VT razy to, jak mocno grzeje:
strefa o mocy 1000 W przy 20 % dodaje 200 W. Suma musi się utrzymać, domyślnie przez 3 minuty, i przy
starcie, i przy zatrzymaniu. Moc nigdy nie blokuje startu: zimna strefa i tak uruchamia kocioł swoim
głosem. Jak dobrać wartość: [12.4](#124-jak-dobrać-moc).

**Tryby.** Strefa w trybie „heat”, „auto” albo „heat_cool” może prosić. Strefa wyłączona albo z
otwartym oknem o nic nie prosi.

**Stare temperatury.** Strefa, której temperatura jest starsza niż jej zwłoka trybu bezpiecznego w VT, o
nic nie prosi, dopóki nie przyjdzie nowy odczyt. Gdy VT nie ma tej zwłoki, wtyczka przyjmuje 60 minut
i mówi o tym w naprawie. Długa zwłoka znaczy, że zepsutemu czujnikowi ufa się dłużej. Zwłoka krótsza
niż przerwy między odczytami czujnika może zostawić jego strefę bez ciepła; dla większości czujników
dobre jest 60 minut.

**Strefa, o której nic nie wiadomo, nie prosi.** Gdy żadnej strefy nie da się odczytać, odpowiedź
brzmi „nie grzać”.

### 4.2 Przełącznik każdej strefy

Każda strefa, którą liczy kocioł centralny VT, ma przełącznik „Strefa … może wzywać kocioł” (dla strefy
o nazwie „Salon”: „Strefa Salon może wzywać kocioł”). Jest dla Twoich automatyzacji ([przykłady](#13-przykłady-automatyzacji)): pokój
gościnny, z którego nikt nie korzysta, gabinet używany o stałych porach.

- **Włączony** (domyślnie): strefa jest oceniana tak, jak mówią ustawienia.
- **Wyłączony:** strefa nie może sama uruchomić kotła. Jej głos liczy się tylko wtedy, gdy
  prosi też otwarta strefa, która może wzywać kocioł, a jej moc tylko wtedy, gdy taka strefa
  dodaje moc. Sama albo obok innych wyłączonych nie uruchamia kotła ani go nie podtrzymuje.
  Wyłączona strefa i tak grzeje przy okazji, gdy kocioł pracuje dla innych.
- **Nawet gdy strefa mocno się wychłodzi, sama nie uruchomi kotła.** Żaden wyjątek nie istnieje.
  Przełącznik zostawiony przez pomyłkę w pozycji wyłączonej może zostawić pokój zimnym, a sam z
  siebie nie daje żadnej ochrony przed mrozem. Włącz go z powrotem, gdy pokój jest potrzebny.
- **Wyłączony wygrywa z podwójnym głosem** z „Małe strefy”. Kontrola „Prosi o ciepło niemal bez
  przerwy” nie jest prowadzona, gdy przełącznik jest wyłączony.
- **Kilka przełączników przestawionych w ciągu sekundy od pierwszego** jest ocenianych razem,
  sekundę po pierwszym. Przekazanie z jednej strefy do drugiej w tej sekundzie nie zatrzymuje
  kotła pomiędzy.
- **Nic się nie przeładowuje.** Przełącznik zachowuje ustawienie po restartach i po tym, jak
  strefa zostanie odznaczona i znów zaznaczona w VT. Ustawienie jest zapisane w opcjach wtyczki.
- **Nie robi nic, gdy decydują progi VT** (starszy VT, wyłączona wtyczka). Progi VT go nie znają i
  liczą strefę tak, jak mówi zaznaczenie w VT. Rosną wtedy minuty licznika „Czas, gdy reguła Versatile
  Thermostat mówiła grzać, a wtyczka nie”.
- **To encja konfiguracyjna.** „Wyłącz wszystko w tym obszarze”, skierowane na obszar, piętro albo
  urządzenie, jej nie rusza, więc ogrzewanie pokoju nie zatrzyma się przypadkiem. Usługa, która
  wymienia encję, ją obejmuje, podobnie jak `entity_id: all`, więc uważaj z tym ostatnim.

**Grupy pokoi.** Wtyczka nie ma własnych grup. Żeby przełączać kilka pokoi razem, na przykład dwa
pokoje gościnne, zrób w Home Assistancie pomocnika „Grupa” typu „Przełącznik” (Ustawienia,
Urządzenia i usługi, Pomocnicy) i dodaj do niego przełączniki stref. Jeden przełącznik przestawia
wtedy wszystkie. Grupa należy do Home Assistanta; wtyczka widzi tylko pojedyncze przełączniki.

### 4.3 Wolne zawory (siłowniki termiczne) i próg otwarcia

Strefa zaczyna się liczyć dla kotła dopiero wtedy, gdy jej zawór lub przekaźnik jest naprawdę otwarty
dość długo. Dzięki temu kocioł nie jest wzywany do domu, w którym wszystkie zawory są zamknięte.

Siłowniki termiczne (małe główki na rozdzielaczu) otwierają się minutami. Dla takich stref „Czas na
otwarcie zaworu” (Zaawansowane, „Inne powody grzania”) może wymagać dłuższej wartości niż domyślne 3
minuty. Za krótki: kocioł może ruszyć, zanim zawór się otworzy. Za długi: strefa, której przekaźnik
włącza się tylko na krótko, nigdy się nie liczy. Przy siłownikach termicznych pomaga dłuższy cykl
strefy w VT, bo każda faza „włączony” trwa wtedy dłużej. Dla szybkiego zaworu z napędem lepszy jest
krótszy czas. Przy zerze strefa liczy się od razu, gdy jej zawór się otworzy albo przekaźnik włączy,
i przestaje od razu, gdy się zamknie.

**Jaki cykl ustawić w VT.** Każdy termostat VT ma własny cykl, domyślnie 5 minut:

| Ogrzewanie w strefie | Cykl w VT | Dlaczego |
|---|---|---|
| Podłogówka lub inne wolne ogrzewanie na przekaźniku | 30 minut | Tak VT radzi przy kotle. Przerwy są długie, ale wolne ogrzewanie je wyrównuje |
| Grzejniki na przekaźniku lub siłownikach termicznych | 30 minut | Zawór zdąży się w każdym cyklu otworzyć |
| Grzejniki z głowicą, która otwiera się płynnie | 5 minut, domyślnie | Nie ma przekaźnika ani przerw |

Przy przekaźniku unikaj cyklu około 10 minut: w symulatorze kocioł ruszał wtedy najczęściej.

Ta rada pochodzi z dokumentacji VT i z symulatora, a nie z pomiarów w prawdziwym domu. W symulatorze, w
mróz, z Auto TPI:

- **Grzejnikom na przekaźniku** brakowało 0,3 °C lub więcej przez 3 % dnia przy 30 minutach i przez 9 %
  przy 5.
- **Podłogówka na przekaźniku** była przy 30 minutach chłodniejsza: za zimno przez około 15 % dnia, a przy 5
  minutach przez około 8 %. W łagodną pogodę nie było różnicy. Jeśli podłogówka jest w mróz za chłodna,
  spróbuj krótszego cyklu.
- **Przy 60 minutach** w obu przypadkach było za zimno przez około 20 % dnia. Dokumentacja VT podaje dla
  kotła od 30 do 60 minut; zacznij od 30.

**Dlaczego 5 minut to krótko dla przekaźnika.** Przekaźnik włącza się i wyłącza w każdym cyklu:

- **Żeby strefa zaczęła się liczyć,** przekaźnik musi być włączony przez cały „Czas na otwarcie zaworu”.
  Przy 3 minutach z 5-minutowego cyklu potrzeba do tego zapotrzebowania około 60 % lub więcej. Strefa,
  która nigdy tyle nie osiąga, nie uruchamia kotła i może pozostać chłodna. Zgłasza to naprawa.
- **Gdy już się liczy,** liczy się dalej, jeśli przekaźnik jest wyłączony krócej niż ten czas, bo siłownik
  zamyka się mniej więcej tak wolno, jak otwiera (to założenie, nie pomiar). Kocioł pracuje więc przez
  te przerwy dalej, zamiast po około 2 minuty w każdym cyklu. Przy cyklu 5 minut działa to, dopóki
  zapotrzebowanie jest powyżej 40 %. Przy 40 % i mniej kocioł staje, choć strefa może jeszcze prosić:
  „Przestań poniżej” 30 % nic wtedy nie zmienia ([12.5](#125-jak-dobrać-przestań-poniżej)).
- **Gdy zanosi się na dłuższą przerwę,** strefa przestaje się liczyć od razu po wyłączeniu przekaźnika.
  Wtyczka wylicza to z zapotrzebowania i cyklu; cykl krótszy niż 5 minut traktuje jak 5-minutowy.
- **Przy cyklu 10 minut pomaga to niewiele:** większość przerw trwa dłużej niż 3 minuty, więc kocioł może
  nadal pracować tylko po kilka minut.

Ceną jest to, że kocioł może chwilę grzać, gdy zawory się zamykają. Przekaźnik, z którym VT stracił
łączność, jest odczytywany jako wyłączony, więc jego strefa też może liczyć się jeszcze do 3 minut.

Przy dłuższym cyklu strefa reaguje wolniej.
Żeby naprawa zniknęła, strefa musi się liczyć przez tyle, ile wynosi czas na otwarcie zaworu, czyli
mniej więcej do dwukrotności tego czasu od włączenia przekaźnika. Strefa, która potrzebuje mało ciepła,
może wymagać cyklu dłuższego niż 30 minut.

**Dwa opóźnienia się sumują.** VT ma własne opóźnienie przed startem kotła (opóźnienie aktywacji w
konfiguracji centralnej). Dochodzi ono do czasu wtyczki, a faza „włączony” musi przetrwać oba razem.
Wtyczka sama czeka na zawory, więc gdy VT już pyta wtyczkę, opóźnienie w VT możesz ustawić na 0. Wtedy,
gdy wtyczka nie działa, VT uruchamia kocioł bez opóźnienia. Naprawa podaje obie wartości; pojawia się
tylko wtedy, gdy VT słucha wtyczki. Tam, gdzie decydują własne progi VT, zostaw opóźnienie VT bez zmian:
to wtedy jedyne czekanie na zawory.

Jeśli strefa prosi o ciepło, ale nie jest otwarta dość długo, sprawdź też próg otwarcia jej zaworu
w VT. Naprawa „Strefa ... prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko” wskazuje
oba.

Jeszcze kilka rzeczy do wiedzy: przekaźnik, który nie jest jeszcze załadowany przy starcie Home
Assistanta, jest odczytywany jako zamknięty, więc jego strefa czeka swoje 3 minuty od jego
włączenia. Zawór albo sterowany klimatyzator, który nie jest jeszcze załadowany, ma stan nieznany, a
jego strefa nie liczy się, dopóki VT go nie zgłosi. Jeden
termostat z dwiema głowicami, z których jedną wyłączono ręcznie, zostawiając jej zawór
otwarty, może liczyć się jako otwarty.

### 4.4 Po restarcie

Nic nie jest pamiętane: liczą się tylko świeże odczyty. Na starcie nikt nie
prosi. Każda strefa liczy się, gdy tylko poda świeże dane, bez czekania na inne. Przy pierwszym
odczycie strefy zawór, który jest już otwarty, liczy się jako otwarty od razu. Zawór, który
otworzy się dopiero potem, liczy się jak zawsze po swoich 3 minutach. Ceną jest od czasu do czasu jeden dodatkowy start kotła, z około 3 minutami pracy, zanim
woda zdąży popłynąć. Po przeładowaniu VT kocioł staje na około 3 minuty, aż zawory znów będą się
liczyć jako otwarte. Po restarcie strefa, której tylko trochę brakuje, może poczekać z prośbą
dłużej niż zwykle. Czujnik „Brak ciepła z kotła” ([9.1](#91-brak-ciepła-z-kotła-i-smartpi)) liczy swoje minuty od
nowa i może być nieznany, dopóki VT nie zapyta wtyczki.

### 4.5 W VTherm Dashboard

Jeśli używasz VTherm Dashboard (wersja 0.5.2 lub nowsza, poniżej 1.0), wtyczka dodaje do niego swoje
kafelki i własną zakładkę. Dashboard jest opcjonalny: ogrzewanie nigdy od niego nie zależy. Kafelki
i strona „Podgląd” tylko pokazują; strona „Ustawienia” zmienia ustawienia wtyczki.

**Na stronie przeglądu dashboardu**

- **Kafelek domu** mówi, czy ciepło jest potrzebne i dlaczego; czy kocioł jest włączony, wyłączony albo
  niegotowy i jak długo może trwać jego start. Wskaźnik pokazuje głosy i zaznacza, od ilu kocioł rusza,
  a mały wykres głosy i wezwanie kotła przez wtyczkę z ostatnich 6 godzin. Niżej są nazwy stref, które
  się liczą, które proszą, ale jeszcze się nie liczą, i których nie da się odczytać; gdy wszystkie
  strefy są wyłączone, kafelek to mówi. Odnośnik „Więcej na stronie „Podgląd”” prowadzi do powodów. Na
  górze stoją otwarte naprawy wtyczki, każda z odnośnikiem do Napraw.
- **Kafelek „Strefy”** zajmuje miejsce kafelka „Termostaty” z dashboardu. Liczy strefy z całym głosem,
  z połową głosu i bez głosu oraz te wyłączone lub niedostępne. Pod nimi wymienia alerty: strefę w
  trybie bezpieczeństwa, awarię grzania, niedostępne urządzenie. Wybranie alertu otwiera termostat.

**Na każdym termostacie** jeden kafelek mówi, czy ta strefa prosi o ciepło i dlaczego: jak mocno grzeje,
ile brakuje jej do nastawy i od jakiej wartości prosi.

**Zakładka „Zone Boiler Demand”** ma dwie strony. „Podgląd” pokazuje:

- **Teraz**: odpowiedź i jej powód.
- **Głosy stref**: wskaźnik z miejscem, od którego rusza kocioł.
- **Ostatnie godziny**: wykres głosów, każdej strefy, wezwania kotła przez wtyczkę i mocy, gdy jest
  używana. Do wyboru są ostatnie 1, 6 lub 24 godziny; na start jest 6. Krótszy zapis zaczyna się tam, gdzie
  zaczynają się dane. Przy każdym wierszu stoi jego ostatni stan z godziną odczytu; wykres odczytuje
  zapis na nowo co 5 minut. Próg startu jest narysowany tylko tam, gdzie o kotle decydowała wtyczka.
  Wykres pokazuje wezwanie, nie płomień.
- **Strefy**: czy każda prosi o ciepło i dlaczego, jej temperatura, nastawa i ile brakuje. Temperatury
  starszej niż opóźnienie bezpieczeństwa VT dla tej strefy strona nie pokazuje, także gdy strefa jest
  wyłączona.

„Ustawienia” to te same ustawienia co w opcjach wtyczki ([12](#12-opcje-i-ryzyko)), tylko dla
administratorów. Każdą stronę zapisuje jej własny przycisk „Zapisz” i działa ona od razu. Gdy jakiejś
wartości nie da się użyć, nic się nie zapisuje, a strona mówi, której i dlaczego. Gdy ustawienia
zmieniono w międzyczasie gdzie indziej, też nic się nie zapisuje: strona odczytuje je jeszcze raz i
wymienia to, co było wpisane.
Encję pompy kotła strona tylko pokazuje; zmienisz ją w opcjach wtyczki.

Kafelki **zastępują** trzy kafelki kotła z VT (kocioł, moc kotła i kafelek kotła na termostacie),
dopóki wtyczka jest skonfigurowana. Gdy decydują progi VT, kafelek domu mówi o tym i je podaje.
Kafelki VT wracają, gdy wtyczka zostanie usunięta, a strona załadowana na nowo.

### 4.6 Karty na własnym dashboardzie

Wtyczka daje też trzy karty na dowolny Twój dashboard w Home Assistant. Nie potrzebują VTherm
Dashboard. Tylko pokazują i widzi je każdy użytkownik.

| Karta | Co pokazuje | Jej ustawienia |
|---|---|---|
| Zone Boiler Demand: kocioł | czy wtyczka prosi o ciepło i dlaczego, wskaźnik głosów, nazwy stref, które się liczą, otwarte naprawy wtyczki | tytuł |
| Zone Boiler Demand: wykres | głosy, każda strefa i wezwanie kotła przez wtyczkę, jak na stronie „Podgląd” | tytuł; „Ile ostatnich godzin pokazać po otwarciu”: 1, 6 (domyślnie) lub 24 |
| Zone Boiler Demand: strefy | czy każda strefa prosi i dlaczego, jej temperatura i nastawa | tytuł; „Ukryj wyłączone strefy”, domyślnie nie |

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

<a id="link-with-vt"></a>

## 5. Połączenie z Versatile Thermostat

Wtyczka czyta strefy VT i odpowiada na pytanie VT o kocioł. Wszystkie polecenia wysyła VT.

**Co wtyczka czyta.** Dla każdego termostatu, który liczy kocioł centralny VT: jego tryb,
temperaturę, nastawę, zapotrzebowanie, to, czy jego zawór lub przekaźnik jest otwarty, i jego moc.
Czyta to przez interfejs wtyczek VT, a nie z encji.

**Co wtyczka daje.** Jedną odpowiedź, grzać albo nie grzać, gdy VT pyta. Po każdym sprawdzeniu
prosi VT, by zdecydował jeszcze raz, jeśli ostatnie polecenie VT różni się od odpowiedzi.

**Co wtyczka zapisuje.** Do kotła nic. Do VT tylko jedno: liczbę aktywnych urządzeń, ustawianą na
jeden, gdy potwierdzisz to w naprawie ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).

**Automatyzacje, które zmieniają próg VT**, nie sterują już kotłem, dopóki wtyczka działa.
Sterują nim znów, gdy decydują progi VT.

**Podtrzymanie VT** (keep-alive: opóźnienie w konfiguracji kotła centralnego VT, po którym VT
powtarza polecenie dla kotła) zostaje po stronie VT i działa dalej. Jeśli wezwanie do grzania
mówi „Grzać”, a kocioł zostaje wyłączony, zajrzyj do dziennika VT, do polecenia i do
podtrzymania.

**Opóźnienie aktywacji VT** (w konfiguracji centralnej VT) dochodzi do własnego czasu wtyczki na
otwarcie zaworu ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).

**Czego wtyczka nie widzi.** Przełącznika, który zawodzi w trakcie działania, kotła, który nie
reaguje, kotła przełączonego ręcznie, startu wstrzymanego gdzie indziej. Nie ma naprawy dla kotła, który nie poszedł za poleceniem: VT zapisuje w dzienniku, co
robi ze swoimi poleceniami. Jedyny przypadek, o którym wtyczka mówi, to wyłączenie kotła
centralnego VT, gdy kocioł pracował („Kocioł mógł zostać włączony”).

**Pompy ciepła.** W trybie „tylko chłodzenie” wtyczka mówi „nie grzać”, więc pompa ciepła
przełączana jako kocioł centralny VT nie dostaje wezwania do chłodzenia.

<a id="safety"></a>

## 6. Bezpieczeństwo: kto kiedy decyduje

**Wtyczka decyduje**, dopóki działa: oceniła dom w ciągu ostatnich 2 minut. Jej odpowiedź, grzać
albo nie grzać, jest tym, co VT dostaje, gdy pyta. Polecenia wysyła VT.

**Własne progi VT decydują** (liczba aktywnych urządzeń i moc), gdy wtyczka nie działa:

- jest wyłączona, usunięta albo przeładowywana, albo Home Assistant się zatrzymuje;
- VT nie umie jej zapytać (starszy VT) albo inna wtyczka zajmuje jedyne miejsce VT na decydenta;
- nie może odczytać stref VT albo jej ostatnie sprawdzenia się nie powiodły, a jej ostatnia
  odpowiedź jest starsza niż 2 minuty. Po takiej przerwie odpowiada znów, gdy jej sprawdzenia
  przechodzą bez przerwy przez 3 minuty.

Milczące czujniki to nie awaria: strefa bez świeżych danych nie prosi, a gdy żadnej strefy nie da
się odczytać, odpowiedź brzmi „nie grzać”. Jeśli każdy czujnik milczy dłużej niż zwłoka trybu
bezpiecznego VT, kocioł nie jest wzywany tak długo, jak to trwa. VT lekko otwiera wtedy
zawory, ale bez kotła to niczego nie ogrzeje. Pamiętaj o tym tam, gdzie do domu może dojść mróz.

**Dlaczego progi VT nie powinny być oba wyłączone.** To jedyne ogrzewanie, jakie jest, gdy wtyczka
nie działa, także po jej wyłączeniu lub usunięciu. Oba wyłączone to brak grzania w ogóle. Naprawa
„Oba progi Versatile Thermostat są wyłączone” może to naprawić: po potwierdzeniu wtyczka ustawia liczbę
aktywnych urządzeń na jeden i sprawdza, czy VT to przyjął. Nigdy nie rusza progu, który jest już
włączony, a gdy nie może odczytać progów, niczego nie zmienia i mówi o tym. To jedyny zapis
wtyczki do VT. Możesz też sam ustawić próg w VT.

<a id="repairs"></a>

## 7. Naprawy

Gdy coś wymaga Twojej uwagi, wtyczka zgłasza naprawę w Naprawach Home Assistanta. Większość
napraw pojawia się dopiero wtedy, gdy ich przyczyna trwa już jakiś czas, więc krótkie zakłócenie
niczego nie zgłosi: po 15 minutach te o VT, po 5 minutach „Kocioł mógł zostać włączony”, po
godzinie te o strefie, której danych nie da się użyć. Od razu pojawiają się: VT, który nie umie
zapytać wtyczki, inna wtyczka na jej miejscu i „Części ustawień nie dało się użyć”. Naprawa znika
sama, gdy przyczyna ustąpi; „Strefa ... ciągle prosi o ciepło” możesz też zamknąć sam
([7.1](#71-strefa-która-ciągle-prosi)). Naprawy strefy
czekają, dopóki brakuje VT albo nie pozwala on wtyczce odczytać swoich stref, a także gdy ostatnie
sprawdzenie samej wtyczki się nie powiodło, bo wtedy każda strefa wyglądałaby na zepsutą z tej
samej przyczyny.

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
  jest wyłączona, potem przeładuj VT.
- „Versatile Thermostat nie ma zwłoki trybu bezpiecznego”: wtyczka nie wie, kiedy przestać ufać
  temperaturze stref, które wymienia, i przyjmuje 60 minut. Wpisz zwłokę trybu bezpiecznego w
  ustawieniach zaawansowanych VT, centralnych albo strefy.
- „Opóźnienia startu kotła się sumują”: opóźnienie aktywacji w VT i czas wtyczki na otwarcie zaworu są
  oba większe od zera, a VT słucha wtyczki ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)). Ustaw opóźnienie w
  VT na 0 albo zignoruj naprawę, jeśli chcesz obu.
- „Oba progi Versatile Thermostat są wyłączone”: patrz [Bezpieczeństwo](#6-bezpieczeństwo-kto-kiedy-decyduje). Otwórz
  naprawę i potwierdź „Ustaw liczbę aktywnych urządzeń”: liczba będzie wtedy równa jeden.
- „Kocioł centralny Versatile Thermostat nie liczy żadnej strefy”: zaznacz kocioł centralny w
  termostatach, które grzeją z kotła.

**Strefy** (nazwa strefy jest w tytule)

- „Nie można dotrzeć do strefy ...”: przeładuj VT; napraw wpis samego termostatu, jeśli pokazuje
  błąd.
- „Strefa ... nie jest gotowa”: VT od dawna nie zgłosił jej gotowości, często to niedostępne
  urządzenie. Sprawdź jej urządzenia.
- „Strefa ...: jej dane są za stare albo nieznane”: sprawdź jej czujnik temperatury, jej stan w VT i to,
  czy zwłoka trybu bezpiecznego w VT nie jest krótsza niż przerwy między odczytami czujnika.
- „Strefa ... jest w trybie bezpieczeństwa Versatile Thermostat”: VT nie ufa danym strefy. Strefa
  wraca, gdy VT wyjdzie z trybu bezpieczeństwa.

Dopóki trwa któraś z tych czterech, wtyczka pomija strefę w wezwaniu kotła.

- „Strefa ... ciągle prosi o ciepło”: patrz [7.1](#71-strefa-która-ciągle-prosi).
- „Strefa ... prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko”: strefa prosi od dawna, ale
  jej zawór lub przekaźnik nigdy nie był otwarty na tyle długo, by kocioł ją ogrzał. Przy przekaźniku
  wydłuż cykl strefy w VT albo sprawdź „Czas na otwarcie zaworu”
  ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)). Przy zaworze sprawdź jego próg
  otwarcia w VT. Naprawa znika, gdy strefa pozostanie otwarta dość długo bez przerwy (około dwa razy
  tyle, ile ten czas) albo znów będzie blisko nastawy.
- „Strefa ... nigdy nie może poprosić o ciepło”: jej temperatura lub nastawa jest nieznana, a
  żadna włączona reguła nie sprawi, że poprosi. Sprawdź jej czujnik i nastawę w VT.

**Wtyczka**

- „Części ustawień nie dało się użyć”: zapisane ustawienia, których nie dało się użyć, wróciły do
  domyślnych. Otwórz opcje; „Zapisz i zakończ” zapisuje wartości domyślne i naprawa znika.

### 7.1 Strefa, która ciągle prosi

Ta naprawa mówi, że strefa ciągle prosi o więcej ciepła, niż dostaje: jej regulator chciał pełnej mocy
przez ponad 70 % czasu pracy strefy, po co najmniej 40 godzinach pracy. Możliwe przyczyny: nastawa za
wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej,
uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. Decyzja wtyczki się nie zmienia.

Gdy usuniesz przyczynę, otwórz naprawę i potwierdź: wtyczka zacznie liczyć czas strefy od zera. Naprawa
znika też sama: godzinę po spadku tego udziału, a od razu, gdy wyłączysz przełącznik strefy, bo taka
strefa nie jest w ten sposób oceniana.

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
        Idle --> Heat: głosy otwartych stref sięgają progu startu albo sięga go ich moc
        Heat --> Idle: żadna otwarta strefa nie prosi albo żadnej nie da się odczytać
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
- „Grzać” i „Nie grzać” to odpowiedź wtyczki, a nie płomień: polecenie wysyła VT, a własne
  sterowanie kotła może je wstrzymać.

<a id="entities"></a>

## 9. Encje

Wtyczka tworzy jedno urządzenie, o nazwie wtyczki. Jej czujniki są zapisywane po każdym
sprawdzeniu, więc są niedostępne do pierwszego sprawdzenia i po zatrzymaniu wtyczki. Wezwanie do
grzania i czujniki tylko pokazują; żaden z nich nie jest poleceniem. Jedyne encje, które możesz
zmieniać, to przełączniki. Gdy ostatnie sprawdzenie wtyczki się nie powiodło, jej odpowiedź
obowiązuje najwyżej 2 minuty. „Dlaczego” przy wezwaniu do grzania pokazuje „Ostatnie sprawdzenie
wtyczki nie powiodło się”, zgodność pokazuje „Nie porównano”, a czujniki próśb stref są nieznane i
mają puste wszystkie atrybuty. Przełączniki pozostają dostępne.

Poniższe identyfikatory to te, które Home Assistant wygenerowałby z polskich nazw dla wpisu
wtyczki i strefy o nazwie „Salon”. Sprawdź identyfikatory w swoim Home Assistancie.

**Wezwanie do grzania** (`binary_sensor.zone_boiler_demand_wezwanie_do_grzania`). Odpowiedź
wtyczki dla VT: „Grzać” albo „Nie grzać”. Pokazuje stan nieznany, gdy wtyczka nie ma odpowiedzi,
której można zaufać, i wtedy decydują progi VT. To jest to, co VT dostaje, gdy pyta; nie sygnał dla
Twoich automatyzacji, by według niego przełączały kocioł. Gdy „Sterowanie” mówi, że VT nie umie
zapytać wtyczki albo że decyduje inna, pokazuje tylko to, co wtyczka by odpowiedziała. Atrybuty mówią,
dlaczego:

- „Odpowiedź wtyczki”: „Grzać”, „Nie grzać” albo „Decydują progi Versatile Thermostat”.
- „Dlaczego”: powód, słowami. Na przykład „Strefy proszą o ciepło”, „Strefy proszą o ciepło, ale za
  słabo, by wezwać kocioł”, „Strefy proszą o ciepło, ale żadna, która może wzywać kocioł, nie jest
  otwarta albo jest otwarta zbyt krótko”, „Proszą tylko strefy, które teraz nie mogą same wzywać
  kotła”, „Żadna strefa nie prosi o ciepło”.
- „Sterowanie”: czy VT idzie za wtyczką: „Versatile Thermostat pyta wtyczkę”, „Czekanie, aż
  Versatile Thermostat zapyta wtyczkę”, „Ten Versatile Thermostat nie umie zapytać wtyczki”, „W
  Versatile Thermostat decyduje inna wtyczka” albo „Kocioł centralny w Versatile Thermostat nie
  jest ustawiony dla wtyczki”.
- „Co mówią progi Versatile Thermostat” („Grzać” albo „Nie grzać”) i „Komenda kotła przed ostatnim
  pytaniem Versatile Thermostat” („Włączony” albo „Wyłączony”), oba takie, jakie były przy ostatnim
  pytaniu VT.
- „Suma głosów stref” i „Kryterium mocy” („Włączone”, „Wyłączone”, „Nieużywane”).
- Strefy: „Strefy proszące o ciepło (otwarte)” z regułą i głosem każdej, „Strefy proszące o
  ciepło, ale nieotwarte”, „Strefy proszące o ciepło, które teraz nie mogą same wzywać kotła”,
  „Strefy, których nie da się odczytać” i „Strefy brane pod uwagę”.

**Zgodność z regułą Versatile Thermostat**
(`sensor.zone_boiler_demand_zgodnosc_z_regula_versatile_thermostat`). Odpowiedź wtyczki
obok tego, co mówią progi VT, porównywana tylko tam, gdzie VT pyta: „Zgodne”, „Reguła Versatile
Thermostat mówi grzać, wtyczka nie”, „Wtyczka mówi grzać, reguła Versatile Thermostat nie” albo
„Nie porównano”. Atrybut „Od” mówi, od kiedy.

**Dwa liczniki minut.**

- „Czas, gdy reguła Versatile Thermostat mówiła grzać, a wtyczka nie”: minuty, przez które progi
  VT mówiły grzać, a wtyczka nie. To oszczędność, jaką wtyczka przynosi.
- „Czas, gdy wtyczka mówiła grzać, a reguła Versatile Thermostat nie”: minuty, przez które wtyczka
  mówiła grzać, a progi VT nie. To ciepło, na które strefa musiałaby inaczej czekać.

Oba zachowują sumę po restartach. Każdy ma atrybuty „Liczba przypadków” i „Liczone od”. Jak je
czytać:

- VT działa na końcach cykli swoich stref. Kilka minut przy każdej
  zmianie to więc kwestia czasu, nie błędna decyzja. Czytaj minuty razem z liczbą przypadków: dużo
  krótkich przypadków po kilka minut to kwestia czasu; kilka długich przypadków to prawdziwe
  różnice.
- Strefa wyłączona swoim przełącznikiem powoduje wzrost pierwszego licznika tam, gdzie progi VT
  nadal ją liczą.
- Restart Home Assistanta albo wtyczki zachowuje sumy. Awaria albo zanik prądu może skasować
  ostatnie 10 minut. Opóźnienie aktywacji VT nie jest liczone.

**Jeden czujnik prośby na strefę** (`sensor.zone_boiler_demand_prosba_strefy_salon`), o
nazwie „Prośba strefy Salon”. Jego stan to „Brak”, „Częściowa” (pół głosu), „Pełna” (cały głos) albo „Pominięta (strefa
wyłączona lub otwarte okno)”. Jest nieznany, gdy strefy nie da się odczytać. Strefa dostaje swój
czujnik prośby, gdy kocioł centralny VT zaczyna ją liczyć. Gdy VT przestaje ją liczyć, jej
czujnik znika, a wraca, z tym samym identyfikatorem, gdy strefa jest znów liczona. Atrybuty mówią,
dlaczego: „Reguła” (która reguła kazała jej prosić, także „Bardzo zimna: prosi, aż się
dogrzeje”), „Udział w wezwaniu kotła” (na przykład „Liczona”, „Prosi o ciepło, zawór dopiero się
otworzył: policzy się po krótkiej chwili”, „Prosi o ciepło, ale jest zamknięta” albo „Prosi o
ciepło, ale teraz nie może sama wzywać kotła…”), „Wstrzymana, bo”, „Problem”, „Może sama
uruchomić kocioł”, „Może wzywać kocioł (jej przełącznik)”, „Naprawdę otwarta”, „Zapotrzebowanie
(%)”, „Niedogrzanie” z „Jednostka niedogrzania” (°C albo °F, jak w Twoim Home Assistancie), „Czeka od”, „Udział czasu z pełnym zapotrzebowaniem (%)”, „Prosi o
ciepło niemal bez przerwy” i „Nigdy nie wezwie kotła”. Czujniki stref to encje diagnostyczne.
Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje;
encję można też przemianować ręcznie.

**Jeden przełącznik na strefę** (`switch.zone_boiler_demand_strefa_salon_moze_wzywac_kociol`),
o nazwie „Strefa Salon może wzywać kocioł”. Opisuje go [4.2](#42-przełącznik-każdej-strefy). To encja
konfiguracyjna, domyślnie włączona.

**Brak ciepła z kotła** (`binary_sensor.zone_boiler_demand_brak_ciepla_z_kotla`). Czy grzejniki nie
dostają ciepła z kotła. „Brak ciepła” to stan „włączony” tego czujnika, „Ciepło dostępne” to „wyłączony”.
Własna decyzja wtyczki od niego nie zależy.

- Wyłącza się, gdy tylko VT włączy kocioł.
- Gdy VT wyłączy kocioł, woda jeszcze przez jakiś czas grzeje. Czujnik włącza się po ustawionych
  minutach, domyślnie 5. Jeśli wybierzesz encję pompy kotła, włącza się, gdy pompa stoi od minuty, a gdy
  pompa nigdy nie staje, po godzinie. Ustawienia są w [12.3](#123-zaawansowane).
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
strefa może poprosić o kocioł trochę później. Gdy zrobi się za zimna, poprosi jak zawsze z powodu
temperatury.

**Kalibracja może nie znaleźć terminu.** SmartPI odkłada kalibrację, jeśli o tych samych godzinach w jednym
z dwóch poprzednich dni czujnik był włączony dłużej niż pół godziny bez przerwy albo przez ponad jedną
czwartą czasu. W łagodną pogodę kocioł odpoczywa tyle w większości godzin. Zamawiaj więc kalibrację w
godzinach, w których kocioł zwykle pracuje. Usunięcie czujnika z SmartPI pomaga tylko wtedy, gdy czujnik
jest w tej chwili wyłączony, i dopiero po trzech dniach.

**Nie podawaj czujnika w SmartPI, jeśli kocioł włącza coś jeszcze poza VT.** Wtyczka zna tylko polecenia
VT: czujnik mówiłby „brak ciepła” przy ciepłych grzejnikach, a SmartPI źle by się uczył.

<a id="data-updates"></a>

## 10. Jak często odświeżają się dane

- Wtyczka sprawdza każdą strefę co **30 s** i około **5 s** po zmianie termostatu albo po końcu cyklu
  VT.
- Przełącznik strefy jest oceniany **1 s** po przestawieniu, razem z innymi przestawionymi w tym
  czasie.
- Każda encja jest zapisywana po każdym sprawdzeniu. To, co wtyczka pokazuje w VTherm
  Dashboard i na jej kartach, odświeża się co **30 s**, a wykres co **5 minut**.
- „Brak ciepła z kotła” nie czeka na sprawdzenie: od razu idzie za poleceniem VT i za pompą. SmartPI
  czyta go raz w każdym swoim cyklu.
- Odpowiedź jest ważna **2 minuty**. Bez nowszej decydują progi VT ([6](#6-bezpieczeństwo-kto-kiedy-decyduje)).
- Temperatura strefy jest za stara, gdy przekroczy jej zwłokę trybu bezpiecznego w VT
  ([4.1](#41-kiedy-wtyczka-wzywa-kocioł)).

<a id="what-stays-local"></a>

## 11. Co zostaje lokalnie

Wszystko. Wtyczka nie łączy się z żadną usługą w chmurze i niczego nie wysyła poza Home Assistanta.
Przechowuje tylko swoje ustawienia, sumy liczników minut i kontroli oraz ostatnie 24 godziny dla wykresu
w dashboardzie, we własnym magazynie Home Assistanta, a jej encje trafiają do rejestratora Home Assistanta jak każde inne. Pobrana diagnostyka
nie zawiera nazw stref ani identyfikatorów encji ([14](#14-rozwiązywanie-problemów)).

<a id="options-and-risks"></a>

## 12. Opcje i ryzyko

Każda opcja ma ostrożną wartość domyślną. Formularz mówi, co ona robi i czym grozi zła wartość.

Wtyczka ma jeden wpis dla całego domu. Dodawanie zaczyna się od „Ogólne”, a potem pokazuje menu; jej
opcje pokazują to samo menu. Na górze menu wymienia, co wtyczka znajduje w VT: że VT jest znaleziony,
jego kocioł centralny, czy VT pyta wtyczkę, jego progi i liczone strefy.

- **Przy dodawaniu** przejdź przez każdą część; po potwierdzeniu wraca ona do menu. Ostatni wiersz to
  „Konfiguracja niekompletna”, dopóki nie potwierdzisz wszystkich części, potem „Utwórz”. W opcjach
  ostatni wiersz to zawsze „Zapisz i zakończ”.
- Nic nie jest zapisywane, dopóki nie wybierzesz tego ostatniego wiersza. Zamknięcie okna porzuca
  zmiany.
- Te same ustawienia są w VTherm Dashboard, w zakładce wtyczki ([4.5](#45-w-vtherm-dashboard)).
- Zapisane ustawienia działają od razu. Nic się nie restartuje, a zapis nie wyłącza kotła.
- Zapisywane są tylko wartości, które zmienisz. Pozostałe idą za domyślnymi wtyczki.
- Temperatury są w jednostce Twojego Home Assistanta, °C albo °F.
- Wiersze, które wtyczka sama pisze w menu (co znalazła, co zostało do potwierdzenia), są w języku
  systemowym Home Assistanta.

### 12.1 Ogólne

**„Poziom szczegółowości”**: „Prosty” pokazuje najważniejsze ustawienia, „Zaawansowany” wszystkie.
Zmienia tylko to, co widzisz, nigdy sposób, w jaki wtyczka decyduje. Jeśli zmienisz ustawienia
zaawansowane i wrócisz do poziomu „Prosty”, działają dalej, choć ukryte; menu pokazuje wtedy „Ogólne
(działają ukryte ustawienia zaawansowane)”. **„Przywróć ustawienia zaawansowane do domyślnych”** cofa je
wszystkie, także wartości mocy i strefy zaznaczone w „Małe strefy”. Encja pompy kotła zostaje. Ryzyko:
Twoje zmiany w nich przepadają.

### 12.2 Kiedy grzać

| Ustawienie | Domyślnie | Co robi | Czym grozi zła wartość |
|---|---|---|---|
| „O ile strefa może być poniżej nastawy” | 0,2 °C | Od takiej różnicy wtyczka zaczyna liczyć czas | Za mała: kocioł często rusza. Za duża: strefa pozostaje chłodna |
| „Jak długo czekać, zanim wezwie kocioł” | 5 minut | Tyle minut strefa może być poniżej tego progu, potem kocioł rusza | Za krótko: więcej startów. Za długo: strefa czeka w chłodzie |
| „Zakończ prośbę strefy, gdy do nastawy brakuje mniej niż” (poziom zaawansowany) | 0,05 °C | Kiedy strefa, która prosi, przestaje; 0 znaczy dokładnie na nastawie | Za mała: kocioł może pracować dłużej. Za duża: strefy kończą trochę chłodne |

Pierwsze dwa działają razem. Strefa, której brakuje 2 °C lub więcej, czeka tylko 2 minuty. Jeśli
wykrywanie okna w VT przeoczy otwarte okno, spadająca temperatura sprawi, że strefa poprosi jak każda
zimna strefa, więc zostaw wykrywanie okna w VT włączone.

**Jeśli kocioł rusza za często,** możesz podnieść pierwszą wartość z 0,2 do 0,3 °C, a „Trochę zimna od”
w [Zaawansowanych](#123-zaawansowane) z 0,15 do 0,25 °C. W pokojach będzie wtedy chłodniej, najbardziej
w mróz. W symulatorze, z Auto TPI i ze SmartPI, zużycie gazu średnio nie różniło się mierzalnie; przy
niższych, domyślnych wartościach jeden mały dom zużył w łagodną pogodę o kilka procent więcej.

**Krok termometru ma znaczenie.** Domyślne wartości pasują do termometrów, które pokazują kroki co 0,1
albo 0,2 °C. Przy kroku 0,5 °C, w mróz, według symulatora:

- **Z Auto TPI wybieraj nastawy, które termometr może pokazać,** na przykład 21 albo 21,5 °C. Przy 21,2 °C
  palnik ruszał około 57 razy na dobę, a przy takich nastawach 38. W pokojach może być wtedy trochę chłodniej.
- **Ze SmartPI lepszy jest dokładniejszy termometr.** Przy kroku 0,5 °C strefy były wyraźnie za zimne,
  bez względu na nastawę.
- **Podniesienie obu progów do 0,3 i 0,25 °C, jak wyżej, nie pomogło** z Auto TPI przy 21,2 °C: startów było
  mniej, ale w pokojach było dużo chłodniej.

### 12.3 Zaawansowane

Zwykle nie trzeba tu nic zmieniać. Ta część jest widoczna na poziomie „Zaawansowany” i ma cztery strony.
„Wstecz” wraca do menu głównego.

**„Inne powody grzania”**

| Ustawienie | Domyślnie | Co robi | Czym grozi zła wartość |
|---|---|---|---|
| „Reaguj na prośbę regulatora” oraz „Proś od” i „Przestań poniżej” | włączone; 95 %; 30 % | Strefa, której regulator chce prawie pełnej mocy, prosi od razu. Przestaje, gdy osiągnie nastawę, a regulator chce mniej niż „Przestań poniżej” | Wyłączone: kocioł rusza dla strefy dopiero po czasie z „Kiedy grzać”, więc strefa może być chłodniejsza. Niskie „Proś od”: kocioł rusza też dla prawie ciepłych stref. Niskie „Przestań poniżej”: kocioł dłużej grzeje dla stref, które są już ciepłe. Wysokie: wolna podłogówka może być w mróz chłodniejsza. Jeśli tak jest, obniż tę wartość w stronę 10 % ([12.5](#125-jak-dobrać-przestań-poniżej)) |
| „Licz też słabe, stałe grzanie” i jego dwie granice | wyłączone; 30 %; 20 % | Strefa, która grzeje słabo, ale stale, ma pół głosu | Włączone: kocioł rusza częściej |
| „Licz trochę zimne strefy” i „Trochę zimna od” | włączone; 0,15 °C | Strefa, której brakuje niewiele, ma pół głosu | Wyłączone: taka strefa nie ma głosu, dopóki nie stanie się zimna według „Kiedy grzać” |
| „Moc”: „Uruchom od” i „Moc: przestań poniżej” | puste (wyłączone) | Kocioł rusza też, gdy otwarte, zimne strefy razem potrzebują tyle mocy; puste znaczy wyłączone | Za nisko: kocioł rusza dla małych obciążeń. Puste zatrzymanie to 70 % startu ([12.4](#124-jak-dobrać-moc)) |
| „Moc”: dwie granice, kiedy moc strefy się liczy | 0,1 °C; 0 °C | Pomijają moc stref, które są ciepłe | Pierwsza równa 0: strefa dokładnie na nastawie też się liczy. Druga poniżej 0: strefa liczy się jeszcze trochę powyżej nastawy |
| „Jak długo zmiana mocy musi trwać” | 3 minuty | Krótsze zmiany mocy są pomijane | Za krótko: szybkie starty i zatrzymania. Za długo: wolna reakcja |
| „Czas na otwarcie zaworu” | 3 minuty | Strefa liczy się dopiero, gdy jej zawór jest otwarty albo przekaźnik włączony przez tyle czasu. Krótsze przerwy przekaźnika już tego nie kończą; 0 to wyłącza | Za krótko: kocioł rusza, zanim woda może płynąć. Za długo: strefa z przekaźnikiem może nigdy nie uruchomić kotła ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)) |
| „Jak długo zmiana temperatury musi trwać” | 2 minuty | Krótsze zmiany temperatury są pomijane | Za krótko: więcej startów. Za długo: wolna reakcja |

**„Ile głosów uruchamia kocioł”**

| Ustawienie | Domyślnie | Co robi | Czym grozi zła wartość |
|---|---|---|---|
| „Uruchom kocioł od” | 1 głos | Od tylu głosów kocioł rusza; 1 znaczy, że wystarczy jedna zimna strefa | **Więcej niż 1: jedna zimna strefa może w ogóle nie dostać ciepła, nawet bardzo zimna.** Powyżej 2 nawet strefa z „Małe strefy” |
| „Grzej dalej powyżej” | 0 głosów | Kocioł grzeje, dopóki głosów jest więcej; 0 znaczy, że dopóki prosi choć jedna strefa, która się liczy | Więcej niż 0: kocioł staje, gdy jakaś strefa jeszcze prosi |

**„Małe strefy”**

„Strefy z podwójnym głosem” to te, które zaznaczysz. Gdy kocioł rusza dopiero od 2 głosów, zaznaczona
zimna strefa uruchamia go sama. Gdy rusza od 1 głosu, zmienia się niewiele: zaznaczona strefa uruchamia
go trochę wcześniej, już gdy jest trochę zimna. Zaznaczenie nie działa, gdy przełącznik strefy jest
wyłączony ([4.2](#42-przełącznik-każdej-strefy)). Zaznaczaj oszczędnie. Ryzyko: więcej krótkich startów
kotła.

**„Czujnik braku ciepła”**

Te dwa ustawienia zmieniają tylko czujnik „Brak ciepła z kotła” ([9.1](#91-brak-ciepła-z-kotła-i-smartpi)), nigdy
to, kiedy kocioł grzeje.

| Ustawienie | Domyślnie | Co robi | Czym grozi zła wartość |
|---|---|---|---|
| „Ile minut po zatrzymaniu kotła woda jeszcze grzeje” | 5 minut | Ile czujnik czeka od wyłączenia kotła przez VT, zanim powie „brak ciepła”; od 0 do 60 | Za mało: SmartPI słyszy „brak ciepła”, gdy woda jeszcze grzeje, i źle się uczy. Za dużo: SmartPI uczy się na grzejnikach, które już straciły ciepło, tak jak bez czujnika |
| „Encja pompy kotła (opcjonalnie)” | puste | Zamiast minut decyduje pompa: ciepło kończy się, gdy pompa stanie. Czujnik binarny, pomocnik typu przełącznik albo encja przełącznika, włączone zawsze, gdy pompa pracuje | Encja, która nie zawsze jest włączona, gdy pompa pracuje: czujnik zmienia się w złej chwili |

### 12.4 Jak dobrać moc

**Zalecenie: zostaw „Uruchom od” puste.** Zimna strefa i tak uruchamia kocioł swoim głosem. W symulatorze
żadna wartość nie dała powtarzalnej poprawy: ani liczby startów kotła, ani zużycia gazu, ani temperatury
stref. Sprawdzone były 500, 1000 i 2000 W oraz 50, 65 i 100 % mocy największej strefy, prawie zawsze przy
granicach zimnej i trochę zimnej strefy równych 0,2 i 0,15 °C.

Z podaną wartością kocioł może ruszyć trochę wcześniej, gdy kilku strefom brakuje tylko trochę ciepła,
ale razem mogą go odebrać dość dużo. Jeśli chcesz spróbować:

1. **Wpisz w VT moc każdej strefy,** w polu termostatu „Moc urządzenia”. Dla grzejnika weź ją z karty
   katalogowej producenta; strefa z dwoma grzejnikami ma sumę obu. Dla podłogówki pomnóż powierzchnię
   podłogi przez waty na metr kwadratowy z projektu. Strefa bez mocy albo z regulatorem, który nie
   pracuje w procentach, nic nie dodaje.
2. **Dla wszystkich stref przyjmij tę samą temperaturę wody.** Karta podaje zwykle moc przy wodzie
   75/65 °C i 20 °C w pokoju. Przy wodzie 55/45 °C grzejnik daje mniej więcej połowę.
3. **Jako „Uruchom od” wpisz około 65 % mocy największej strefy.** Gdy największa ma 1500 W, to około
   1000 W. Taki udział pasuje do każdego domu lepiej niż stała liczba watów. Pole „Moc: przestań
   poniżej” zostaw puste: to wtedy 70 % startu.
4. **Obserwuj przez kilka zimnych dni.** Gdy wartość jest podana, wykres „Ostatnie godziny” w dashboardzie
   ([4.5](#45-w-vtherm-dashboard)) pokazuje moc stref z zaznaczonym startem i zatrzymaniem.
   Bez dashboardu patrz na atrybuty wezwania do grzania „Dlaczego” i „Kryterium mocy” ([9](#9-encje)).

| Co widzisz | Co to znaczy | Co zrobić |
|---|---|---|
| Kocioł często rusza dla jednej małej strefy, z powodem „Kryterium mocy”, i szybko staje | Wartość jest za niska: może dodawać startów | Podnieś ją albo zostaw pole puste |
| Moc nigdy nie dochodzi do startu, a „Kryterium mocy” pozostaje „Wyłączone” | Wartość jest za wysoka. To nie szkodzi: zimne strefy uruchamiają kocioł swoimi głosami | Obniż ją albo zostaw pole puste |
| Moc pozostaje równa zero, choć strefy są zimne i otwarte | Strefy nie mają mocy wpisanej w VT albo ich regulatory nie pracują w procentach | Wpisz moc w VT |

**Przykład.** Największa strefa ma 1500 W, więc „Uruchom od” to 1000 W, a zatrzymanie 700 W. Wszystkie
trzy strefy są otwarte:

| Strefa | Moc w VT | Jak mocno grzeje | Ile brakuje do nastawy | Dodaje |
|---|---|---|---|---|
| Salon | 1500 W | 40 % | 0,2 °C | 600 W |
| Kuchnia | 1200 W | 40 % | 0,2 °C | 480 W |
| Sypialnia | 1000 W | 25 % | 0 °C | nic: nie była za zimna |

Razem to 1080 W. Jeśli przez 3 minuty będzie to 1000 W lub więcej, kocioł ruszy, choć domyślnie żadna z
tych stref nie jest jeszcze na tyle zimna, by prosić. Sam salon dodałby 600 W i kocioł czekałby na głos
strefy.

### 12.5 Jak dobrać „Przestań poniżej”

Strefa, która prosi z powodu regulatora, przestaje, gdy osiągnie nastawę, a regulator chce mniej niż
ta wartość, domyślnie 30 %. Przy niskiej wartości kocioł grzeje dłużej, a z Auto TPI także częściej
rusza. Przy wysokiej prośba kończy się wcześniej i w mróz w pokojach jest trochę chłodniej. Wartość
domyślna leży pośrodku.

**Strefa na przekaźniku z cyklem 5 minut:** gdy prosi sama, kocioł staje wcześniej, przy zapotrzebowaniu
około 40 % (przy 3 minutach na otwarcie zaworu). Jej przerwy są wtedy za długie, żeby liczyła się jako
otwarta. Strefa prosi dalej, a wezwanie do grzania mówi, że żadna strefa nie jest otwarta dość długo.
Wartość poniżej 40 % nic tam nie zmienia; pomaga dłuższy cykl w VT ([4.3](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).

To wyniki z symulatora, a nie pomiary z prawdziwego domu.

**Starty palnika na dobę i godziny, przez które kocioł jest wzywany:**

| Regulator i pogoda | 10 % | **30 % (domyślnie)** | 50 % |
|---|---|---|---|
| Auto TPI, mróz | 57; 13,9 h | **37; 10,8 h** | 35; 10,6 h |
| Auto TPI, łagodnie | 24; 5,8 h | **22; 5,1 h** | 20; 4,8 h |
| SmartPI, mróz | 40; 11,4 h | **39; 11,3 h** | 38; 10,7 h |
| SmartPI, łagodnie | 30; 7,0 h | **28; 6,5 h** | 30; 7,1 h |

**Przez jaką część dnia (od 10:00 do 22:00) strefie brakuje 0,3 °C lub więcej:**

| Regulator i pogoda | 10 % | **30 % (domyślnie)** | 50 % |
|---|---|---|---|
| Auto TPI, mróz | 1,0 % | **1,3 %** | 1,4 % |
| Auto TPI, łagodnie | 0,1 % | **0,1 %** | 0,1 % |
| SmartPI, mróz | 0,7 % | **1,0 %** | 1,2 % |
| SmartPI, łagodnie | 0,1 % | **0,1 %** | 0,2 % |
| Sama podłogówka na przekaźniku, Auto TPI, mróz | 4,2 % | **10,1 %** | 15,2 % |
| Sama podłogówka na przekaźniku, SmartPI, mróz | 7,9 % | **11,6 %** | 13,2 % |

**Kiedy zmienić:**

- **W stronę 10 %,** gdy wolna podłogówka jest w mróz za chłodna. Palnik będzie wtedy ruszał
  częściej, przede wszystkim z Auto TPI.
- **W stronę 50 %,** gdy z Auto TPI kocioł rusza za często: to około 2 starty na dobę mniej. Ze
  SmartPI ta zmiana nic istotnego nie daje.

Liczby dotyczą domyślnych progów: strefa prosi od 0,2 °C poniżej nastawy, trochę zimna od 0,15 °C, a
regulator od 95 %. Przy innych progach mogą być inne. Przy progach 0,3 i 0,25 °C Auto TPI w mróz dał
2,7, 5,0 i 5,8 % dnia zamiast 1,0, 1,3 i 1,4 %, a startów było tyle samo. Jeśli więc podniesiesz te
progi, wybierz wartość bliższą 10 %.

Poza dwoma wierszami o podłogówce liczby to średnie ze wszystkich stref pięciu wymyślonych domów dla
Auto TPI i czterech dla SmartPI, po pięć dni każdy: mróz to średnio -8 °C, a łagodna pogoda 7 °C.
Te dwa wiersze to jedna mała
podłogówka w jednym z tych domów. Termometry pokazywały kroki co 0,1 °C. Dla każdej wartości każdy
dom był liczony raz, więc małe różnice mogą być przypadkowe. Zużycie gazu różni się o mniej niż 1 %.

**Dwa inne ustawienia, sprawdzone tak samo** (przy „Przestań poniżej” 50 %):

- **„Jak długo czekać, zanim wezwie kocioł”:** przy 10 minutach zamiast 5 strefom
  w mróz brakowało 0,3 °C lub więcej przez 2,4 % dnia zamiast 1,4 % (Auto TPI) i przez 2,2 %
  zamiast 1,2 % (SmartPI). Kocioł ruszał mniej więcej tak samo często.
- **„Proś od”:** 70, 80 i 95 % dały z Auto TPI prawie ten sam wynik.

<a id="automation-examples"></a>

## 13. Przykłady automatyzacji

### 13.1 Pokój gościnny, który wzywa tylko przy gościach

Strefa „Gościnny” to pokój gościnny, który ma wzywać kocioł tylko wtedy, gdy są goście. Pomocnik
„goście” (przełącznik logiczny, input boolean) mówi o tym wtyczce. Zamień identyfikatory na te z
Twojego Home Assistanta.

```yaml
automation:
  - alias: Gościnny może wzywać kocioł, gdy są goście
    triggers:
      - trigger: state
        entity_id: input_boolean.goscie
        to: "on"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.zone_boiler_demand_strefa_goscinny_moze_wzywac_kociol
  - alias: Gościnny nie może wzywać kotła, gdy gości nie ma
    triggers:
      - trigger: state
        entity_id: input_boolean.goscie
        to: "off"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.zone_boiler_demand_strefa_goscinny_moze_wzywac_kociol
```

Żeby przekazać ze strefy Gościnny do strefy Salon, wywołaj obie usługi jedną zaraz po drugiej w
jednym skrypcie (Gościnny wyłączony, Salon włączony): wtyczka ocenia obie zmiany razem, sekundę po
pierwszej.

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
- **Wezwanie mówi „Grzać”, a kocioł stoi.** VT wysyła polecenie po swoim opóźnieniu aktywacji. Potem
  zajrzyj do dziennika VT, do polecenia i do podtrzymania
  ([5](#5-połączenie-z-versatile-thermostat)).
- **Zimna strefa nie uruchamia kotła.** Powód podaje jej czujnik „Prośba strefy …”: „Reguła” mówi, na
  co czeka, a „Udział w wezwaniu kotła”, czy się liczy. „Prosi o ciepło, ale jest zamknięta”: patrz
  [wolne zawory](#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia). Sprawdź też jej
  przełącznik ([4.2](#42-przełącznik-każdej-strefy)).
- **Kocioł rusza dla jednej małej strefy.** Każda strefa może to zrobić po swoim czekaniu. Wyłącz jej
  przełącznik „Strefa … może wzywać kocioł” albo odznacz ją w kotle centralnym VT, jeśli nigdy nie ma
  go uruchamiać.
- **Wtyczka nie wymienia strefy.** Zaznacz kocioł centralny w tym termostacie, w VT.
- **Moc nigdy nie uruchamia kotła.** Wpisz moc stref w VT albo obniż wartość startu
  ([12.4](#124-jak-dobrać-moc)).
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
  strefa nie poprosi.
- Chłodzenie nie jest sterowane: w trybie „tylko chłodzenie” wtyczka mówi „nie grzać”.
- Wtyczka nie widzi kotła, który nie poszedł za poleceniem VT.
- Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje.
  Encję można przemianować ręcznie.
- Wiersze menu, które wtyczka sama generuje (lista sprawdzeń i to, co jeszcze do zatwierdzenia),
  idą za językiem systemowym Home Assistanta, nie Twoim.
- Wykres zaczyna się pusty, a awaria albo zanik prądu zostawia w nim przerwę.
- Każde przeładowanie wtyczki zaczyna od nowa czas oczekiwania napraw.
- „Brak ciepła z kotła” idzie za ostatnim poleceniem VT, nie za kotłem. Nie widzi kotła zablokowanego przez
  awarię, kotła, który nie słucha, ani kotła, który grzeje wodę użytkową. Polecenie, którego VT nie zdołał
  wysłać, wychodzi na jaw dopiero przy następnym pytaniu VT, około dwóch minut później, a przy starcie
  jeszcze po opóźnieniu aktywacji VT.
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

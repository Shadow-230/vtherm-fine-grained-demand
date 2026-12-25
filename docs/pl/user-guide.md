# VTherm Fine-Grained Demand: podręcznik użytkownika

[English](../en/user-guide.md) · [Wróć do README](../../README.pl.md)

Ten podręcznik opisuje, co wtyczka robi, jak ją ustawić, co pokazuje i co zrobić, gdy zgłosi
naprawę. Nazwy w cudzysłowie to dokładnie to, co Home Assistant pokazuje na ekranie.

## Co robi, a czego nie robi

Wtyczka obserwuje dom strefa po strefie. Strefa to jeden termostat [Versatile Thermostat][vt]
(VT), który liczy kocioł centralny VT. Dla każdej strefy wtyczka wylicza, czy naprawdę potrzebuje
ona kotła. Z tego decyduje, czy kocioł powinien teraz grzać, i mówi o tym VT.

**Po skonfigurowaniu wtyczka decyduje o kotle.** Nie ma trybu samej obserwacji ani ustawienia,
które by ją włączało. Polecenia dla kotła nadal wysyła VT; wtyczka nigdy tego nie robi. Jej
odpowiedź to „grzać” albo „nie grzać”. Żeby ją zatrzymać, wyłącz ją albo usuń (patrz „Sterowanie:
kto kiedy decyduje”).

**Potrzebuje wydania VT, które umie zapytać wtyczkę o kocioł.** Żadne wydanie VT do 13.0.2 tego
nie ma. Przy starszym VT wtyczka wylicza odpowiedź i ją pokazuje, ale nie sięga do kotła. Mówi o
tym w Naprawach („Versatile Thermostat nie słucha wtyczki”), a własne progi VT decydują dalej
dokładnie tak, jak bez wtyczki. Które wydanie VT to będzie, powie autor VT.

Co zostaje po stronie innych:

- **Okna** należą do VT. Wykrywanie otwartego okna w VT wyłącza strefę; wtyczka to odczytuje i
  liczy strefę jako pominiętą.
- **Czasy kotła** (minimalny czas pracy, odpoczynek, opóźnienie przed zatrzymaniem) należą do
  Smart Boilera albo do samego kotła. Wtyczka żadnych nie ma.
- **Ciepło między strefami** to praca regulatorów samych stref (TPI i SmartPI z VT i tym
  podobne). Wtyczka nie zmienia tego, jak strefa reguluje; tylko odczytuje, ile strefa prosi.
- **Pomp, obiegów grzewczych i zaworów** wtyczka nie rusza. Dwa termostaty w jednym pokoju to dwie
  strefy i dwie prośby. Jeden termostat z dwoma grzejnikami to jedna strefa i jedna prośba.

## Kiedy wtyczka wzywa kocioł

Każda strefa zgłasza prośbę: brak, częściową (liczy się za pół) albo pełną (liczy się za jeden).
Wtyczka dodaje prośby stref, które są naprawdę otwarte. Poniżej wartości standardowe; ustawienia
mogą je zmienić.

- **Pełna prośba.** Strefa prosi w pełni, gdy zapotrzebowanie jej regulatora sięga 95 %, aż spadnie
  poniżej 10 %. Prosi też w pełni, gdy przez 10 minut brakuje jej 0,3 K lub więcej do nastawy,
  niezależnie od zapotrzebowania, aż brakować będzie mniej niż 0,15 K.
- **Bardzo zimna strefa.** Strefa, której przez 2 minuty brakuje 2 K lub więcej do nastawy, prosi w
  pełni od razu, bez 10 minut czekania. Przestaje prosić tak jak po czekaniu: gdy brakuje jej mniej
  niż 0,15 K.
- **Prośba częściowa.** Strefa, której przez 2 minuty brakuje 0,25 K lub więcej do nastawy, prosi o
  połowę, aż brakować będzie mniej niż 0,2 K. Długotrwałe zapotrzebowanie może zrobić to samo, ale
  ta reguła jest wyłączona.
- **Strefa, która może sama uruchomić kocioł** (zaznaczona w „Strefy”) liczy się podwójnie.
- **Wezwanie.** Kocioł jest wzywany, gdy prośby sumują się do jednego, i zostaje wezwany, dopóki są
  powyżej zera. Jedna pełna prośba wzywa więc kocioł. Dwie częściowe też. Jedna częściowa sama nie,
  chyba że jej strefa jest zaznaczona.
- **Liczą się tylko otwarte strefy.** Strefa liczy się dopiero wtedy, gdy VT zgłasza jej zawór lub
  przekaźnik jako otwarty od 3 minut. Dzięki temu kocioł nie jest wzywany do domu, w którym
  wszystkie zawory są zamknięte. Opóźnienie aktywacji kotła w VT (w konfiguracji centralnej VT)
  dochodzi do tych 3 minut. Krótka przerwa w odczycie zaworu, poniżej 2 minut, nie zaczyna tych 3
  minut od nowa.
- **Wezwanie kończy się**, gdy żadna otwarta strefa już nie prosi.
- **Moc.** Kryterium mocy VT zostaje, wyłączone, dopóki nie podasz wartości startu. Liczy tylko
  otwarte strefy, którym brakuje ciepła do nastawy.
- **Tryby.** Strefa w trybie „heat”, „auto” albo „heat_cool” może prosić. Strefa wyłączona albo z
  otwartym oknem o nic nie prosi.
- **Strefa, o której nic nie wiadomo, nie prosi.** Gdy żadnej strefy nie da się odczytać, nie ma
  grzania.

Minimalny czas pracy, odpoczynek i opóźnienie przed zatrzymaniem zostają przy Smart Boilerze albo
przy kotle.

## Sterowanie: kto kiedy decyduje

**Wtyczka decyduje**, dopóki działa: oceniła dom w ciągu ostatnich 2 minut. Jej odpowiedź, grzać
albo nie grzać, jest tym, co VT dostaje, gdy pyta. Polecenia wysyła VT.

**Własne progi VT decydują** (liczba aktywnych urządzeń i moc), gdy wtyczka nie działa:

- jest wyłączona, usunięta albo przeładowywana, albo Home Assistant się zatrzymuje;
- VT nie umie jej zapytać (starszy VT) albo inna wtyczka zajmuje jedyne miejsce VT na decydenta;
- nie może odczytać stref VT albo jej ostatnie sprawdzenie się nie powiodło, a jej ostatnia
  odpowiedź jest starsza niż 2 minuty. Po takiej przerwie odpowiada znów, gdy jej sprawdzenia
  przechodzą bez przerwy przez 3 minuty.

Milczące czujniki to nie awaria: strefa bez świeżych danych nie prosi, a gdy żadnej strefy nie da
się odczytać, odpowiedź brzmi „nie grzać”. Jeśli każdy czujnik milczy dłużej niż jego limit (patrz
„Nieaktualne dane”), kocioł nie jest wzywany tak długo, jak to trwa. VT lekko otwiera wtedy
zawory, ale bez kotła to niczego nie ogrzeje. Pamiętaj o tym tam, gdzie do domu może dojść mróz.

**Dlaczego progi VT nie powinny być oba wyłączone.** To jedyne ogrzewanie, jakie jest, gdy wtyczka
nie działa, także po jej wyłączeniu lub usunięciu. Oba wyłączone to brak grzania w ogóle. Naprawa
„Oba progi Versatile Thermostat są wyłączone” ma przycisk: po potwierdzeniu wtyczka ustawia liczbę
aktywnych urządzeń na jeden i sprawdza, czy VT to przyjął. Nigdy nie rusza progu, który jest już
włączony, a gdy nie może odczytać progów, niczego nie zmienia i mówi o tym. To jedyny zapis
wtyczki do VT. Możesz też sam ustawić próg w VT.

**Automatyzacje, które zmieniają próg VT**, nie sterują już kotłem, dopóki wtyczka działa.
Sterują nim znów, gdy decydują progi VT.

**Podtrzymanie VT** (keep-alive: opóźnienie w konfiguracji kotła centralnego VT, po którym VT
powtarza polecenie dla kotła) zostaje po stronie VT i działa dalej. Jeśli wezwanie do grzania
mówi „Grzać”, a kocioł zostaje wyłączony, zajrzyj do dziennika VT, do polecenia i do
podtrzymania.

**Po restarcie.** Nic nie jest pamiętane: liczą się tylko świeże odczyty. Na starcie nikt nie
prosi. Każda strefa liczy się, gdy tylko poda świeże dane, bez czekania na inne. Przy pierwszym
odczycie strefy zawór, który jest już otwarty, liczy się jako otwarty od razu. Zawór, który
otworzy się dopiero potem, liczy się jak zawsze po swoich 3 minutach. Ceną jest od czasu do czasu jeden dodatkowy start kotła, z około 3 minutami pracy, zanim
woda zdąży popłynąć. Po przeładowaniu VT kocioł staje na około 3 minuty, aż zawory znów będą się
liczyć jako otwarte. Po restarcie strefa, której tylko trochę brakuje, może poczekać z prośbą
dłużej niż zwykle.

**Czego wtyczka nie widzi.** Przełącznika, który zawodzi w trakcie działania, kotła, który nie
reaguje, kotła przełączonego ręcznie, startu wstrzymanego gdzie indziej (na przykład przez Smart
Boilera). Nie ma naprawy dla kotła, który nie poszedł za poleceniem: VT zapisuje w dzienniku, co
robi ze swoimi poleceniami. Jedyny przypadek, o którym wtyczka mówi, to wyłączenie kotła
centralnego VT, gdy kocioł pracował („Kocioł mógł zostać włączony”).

**Pompy ciepła.** W trybie „tylko chłodzenie” wtyczka mówi „nie grzać”, więc pompa ciepła
przełączana jako kocioł centralny VT nie dostaje wezwania do chłodzenia.

## Czego potrzebuje Versatile Thermostat

Wtyczka działa przez VT, więc VT musi być ustawiony wcześniej:

- **Kocioł centralny** jest skonfigurowany w konfiguracji centralnej VT, razem z jego poleceniami
  (poleceniami, które włączają i wyłączają kocioł). Bez poleceń VT nie przełączy kotła.
- **Progi** kotła centralnego (liczba aktywnych urządzeń i moc) są ustawione na jeden lub więcej.
  To rezerwa VT: VT z niej korzysta, gdy wtyczka nie działa. Mniej niż jedno aktywne urządzenie
  albo moc równą zero VT traktuje jak wyłączenie. Zostaw przynajmniej jeden włączony; patrz
  „Sterowanie: kto kiedy decyduje”.
- **Strefy** to termostaty, które grzeją z kotła. Zaznacz w każdym z nich kocioł centralny, w VT.
  Te termostaty to strefy wtyczki.
- **Strefę, która nigdy nie powinna uruchamiać kotła**, także gdy wtyczka nie działa, odznacza się
  w kotle centralnym w VT. Przełącznik „… może wzywać kocioł” (patrz niżej) to coś innego: można go
  w każdej chwili włączyć z powrotem.
- **Czujnik temperatury, który powtarza tę samą wartość**, wygląda na stary po opóźnieniu
  bezpieczeństwa VT, a jego strefa przestaje prosić. Podaj termostatowi w VT encję „ostatnio
  widziany” tego czujnika.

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

Po ponownym uruchomieniu wejdź na stronę integracji i wybierz „Dodaj integrację”. **Gdy wybierzesz
„Utwórz”, wtyczka od razu zacznie decydować o kotle**, wszędzie tam, gdzie VT potrafi ją zapytać.
Najpierw sprawdź progi VT.

## Ustawienia

Wtyczka ma jeden wpis dla całego domu. Dodawanie jej, a potem jej opcje pokazują to samo menu. Na
górze menu wymienia, co wtyczka znajduje w VT: że VT jest znaleziony, jego kocioł centralny, czy
VT pyta wtyczkę, jego progi i liczone strefy. Przejdź przez każdą część. Każda część po
zatwierdzeniu wraca do menu.

- Nic nie jest zapisywane przed wyborem „Utwórz” (przy dodawaniu) albo „Zapisz i zakończ” (w
  opcjach). Zamknięcie okna porzuca zmiany.
- Zapisane ustawienia działają od razu. Nic się nie restartuje, a zapis nie wyłącza kotła.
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
dogrzeje, na przykład małą strefę, której jeden próg VT nigdy nie obsługuje. Ryzyko: krótkie
cykle pracy kotła przy małym obciążeniu. Każda inna strefa liczy się raz, a mimo to może sama
uruchomić kocioł, gdy jej zawór jest prawie w pełni otwarty, po 10 minutach z brakiem 0,3 K do
nastawy albo po 2 minutach, gdy brakuje jej 2 K. Lista pokazuje tylko strefy, które liczy kocioł
centralny VT. Każda z tych stref ma też przełącznik (patrz „Przełącznik każdej strefy”).

**Kiedy grzać.** Kiedy strefa, która pozostaje zimna, prosi o ciepło niezależnie od tego, co mówi
jej własny regulator:

- „Zimna strefa: niedogrzanie (K)” mówi, jak daleko poniżej nastawy musi być strefa, by zaczęło
  się ograniczone czekanie. „Zimna strefa: czekanie (min)” mówi, jak długo czeka ona na własny
  regulator. Gdy czekanie się skończy, strefa prosi w pełni, cokolwiek mówi jej zawór; kocioł
  jest nadal wzywany tylko wtedy, gdy jakaś strefa jest naprawdę otwarta (patrz [Wolne zawory
  (siłowniki termiczne) i próg otwarcia](#wolne-zawory-siłowniki-termiczne-i-próg-otwarcia)).
  Strefa chłodniejsza od nastawy o 2 °C lub więcej nie czeka: prosi w pełni po 2 minutach.
  Niżej i krócej: zimne strefy obsłużone szybciej, więcej startów kotła. Wyżej i dłużej: strefa
  może dłużej zostać chłodna. Jeśli wykrywanie okna w VT przeoczy otwarte okno, spadająca
  temperatura może sprawić, że strefa poprosi po około 3 minutach; zostaw wykrywanie okna w VT
  włączone.
- „Kryterium mocy: start od (W)” i „Kryterium mocy: stop poniżej (W)” włączają kryterium mocy VT:
  kocioł jest też wzywany, gdy otwarte strefy poniżej nastawy osiągną razem tę moc. Wartość
  stopu musi być niższa niż start; puste to 70 % startu. Zostaw start pusty, a kryterium jest wyłączone. Za niski start
  wzywa kocioł przy małych obciążeniach.

**Zaawansowane.** Ma trzy części.

- *Żądania i histereza.* Kiedy strefa prosi w pełni lub częściowo i kiedy przestaje. Każdy próg
  to para: zaczyna się przy swojej wartości i kończy poniżej niższej, więc żądanie nie przełącza
  się w kółko. Bliskie wartości powodują to przełączanie; bardzo niska wartość końca trzyma
  żądanie, gdy potrzeby już nie ma. Ta część ma też „Utrzymanie strefy (s)” (jak długo zmiana musi
  trwać, zanim reguła za nią pójdzie) i „Opóźnienie otwarcia (s)” (patrz następny podrozdział).
- *Wezwanie kotła.* Kiedy żądania stref razem wzywają kocioł: pełne żądanie liczy się jak jeden,
  częściowe jak pół, a podwójnie dla strefy, która może sama uruchomić kocioł. „Wezwij kocioł
  od (żądań)” to poziom, który zaczyna wezwanie, a „Wzywaj dalej powyżej (żądań)” to
  poziom, poniżej którego się kończy. Powyżej jednego pojedyncza zimna strefa sama może nigdy nie
  dostać ciepła; powyżej dwóch nawet ta, która może sama uruchomić kocioł. „Utrzymanie domu (s)”
  tylko wygładza kryterium mocy.
- *Nieaktualne dane.* Kiedy temperatura strefy jest zbyt stara, by jej ufać. Wtyczka pomija
  nieaktualną strefę w wezwaniu kotła: nie prosi ona o nic. Za krótko: strefy, których czujniki
  rzadko raportują, są pomijane. Za długo: decyzje na starych danych.

„Wstecz” wraca z części zaawansowanej do menu głównego. Wiersze menu, które wtyczka sama
generuje (lista sprawdzeń i to, co jeszcze do zatwierdzenia), idą za językiem systemowym Home
Assistanta.

### Przełącznik każdej strefy

Każda strefa, którą liczy kocioł centralny VT, ma przełącznik „… może wzywać kocioł” (dla strefy
o nazwie „Salon”: „Strefa Salon może wzywać kocioł”). Jest dla Twoich automatyzacji: pokój
gościnny, z którego nikt nie korzysta, gabinet używany o stałych porach.

- **Włączony** (domyślnie): strefa jest oceniana tak, jak mówią ustawienia.
- **Wyłączony:** strefa nie może sama uruchomić kotła. Jej żądanie liczy się tylko wtedy, gdy
  prosi też otwarta strefa, która może wzywać kocioł, a jej moc tylko wtedy, gdy taka strefa
  dodaje moc. Sama albo obok innych wyłączonych nie uruchamia kotła ani go nie podtrzymuje.
  Wyłączona strefa i tak grzeje przy okazji, gdy kocioł pracuje dla innych.
- **Nawet gdy strefa mocno się wychłodzi, sama nie uruchomi kotła.** Żaden wyjątek nie istnieje.
  Przełącznik zostawiony przez pomyłkę w pozycji wyłączonej może zostawić pokój zimnym, a sam z
  siebie nie daje żadnej ochrony przed mrozem. Włącz go z powrotem, gdy pokój jest potrzebny.
- **Wyłączony wygrywa z zaznaczeniem „sama”** w ustawieniach. Kontrola „Prosi o ciepło niemal bez
  przerwy” nie jest prowadzona, gdy przełącznik jest wyłączony.
- **Kilka przełączników przestawionych w ciągu sekundy od pierwszego** jest ocenianych razem,
  sekundę po pierwszym. Przekazanie z jednej strefy do drugiej w tej sekundzie nie zatrzymuje
  kotła pomiędzy.
- **Nic się nie przeładowuje.** Przełącznik zachowuje ustawienie po restartach i po tym, jak
  strefa zostanie odznaczona i znów zaznaczona w VT. Ustawienie jest zapisane w opcjach wtyczki.
- **Nie robi nic, gdy decydują progi VT** (starszy VT, wyłączona wtyczka). Progi VT go nie znają i
  liczą strefę tak, jak mówi zaznaczenie w VT. Rosną wtedy minuty „Reguła VT mówiła grzać, a
  wtyczka nie”.
- **To encja konfiguracyjna.** „Wyłącz wszystko w tym obszarze”, skierowane na obszar, piętro albo
  urządzenie, jej nie rusza, więc ogrzewanie pokoju nie zatrzyma się przypadkiem. Usługa, która
  wymienia encję, ją obejmuje, podobnie jak `entity_id: all`, więc uważaj z tym ostatnim.

Przykład: strefa „Gościnny” to pokój gościnny, który ma wzywać kocioł tylko wtedy, gdy są goście. Pomocnik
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
          entity_id: switch.vtherm_fine_grained_demand_strefa_goscinny_moze_wzywac_kociol
  - alias: Gościnny nie może wzywać kotła, gdy gości nie ma
    triggers:
      - trigger: state
        entity_id: input_boolean.goscie
        to: "off"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.vtherm_fine_grained_demand_strefa_goscinny_moze_wzywac_kociol
```

Żeby przekazać ze strefy Gościnny do strefy Salon, wywołaj obie usługi jedną zaraz po drugiej w
jednym skrypcie (Gościnny wyłączony, Salon włączony): wtyczka ocenia obie zmiany razem, sekundę po
pierwszej.

**Grupy pokoi.** Wtyczka nie ma własnych grup. Żeby przełączać kilka pokoi razem, na przykład dwa
pokoje gościnne, zrób w Home Assistancie pomocnika „Grupa” typu „Przełącznik” (Ustawienia,
Urządzenia i usługi, Pomocnicy) i dodaj do niego przełączniki stref. Jeden przełącznik przestawia
wtedy wszystkie. Grupa należy do Home Assistanta; wtyczka widzi tylko pojedyncze przełączniki.

### Wolne zawory (siłowniki termiczne) i próg otwarcia

Strefa liczy się dla kotła tylko wtedy, gdy jej zawór lub przekaźnik jest naprawdę otwarty. Dzięki
temu kocioł nie jest wzywany do domu, w którym wszystkie zawory są zamknięte.

Siłowniki termiczne (małe główki na rozdzielaczu) otwierają się minutami. Dla takich stref
„Opóźnienie otwarcia (s)” w części „Zaawansowane”, „Żądania i histereza”, może wymagać dłuższej
wartości niż standardowe 3 minuty. Za krótkie: kocioł może zostać wezwany, zanim zawór się
otworzy. Za długie: strefa z krótkimi fazami „włączony” przekaźnika nigdy się nie liczy. Przy
siłownikach termicznych pomaga dłuższy cykl strefy w VT, bo każda faza „włączony” trwa wtedy
znacznie dłużej niż opóźnienie otwarcia. Dla szybkiego zaworu strefowego z napędem silnikowym
lepsze jest krótsze opóźnienie. Tekst samego pola mówi to samo: przy zerze wtyczka idzie za fazą
włączenia przekaźnika.

Strefa z przekaźnikiem na krótkim cyklu VT wymaga uwagi. Domyślny cykl VT jest krótki. Przy
domyślnym opóźnieniu otwarcia taka strefa liczy się jako otwarta dopiero wtedy, gdy przekaźnik
pozostaje włączony przez całe opóźnienie, więc w każdym cyklu jest otwarta tylko krótko albo
wcale. Opóźnienie aktywacji kotła w VT dochodzi do tego: faza „włączony” musi przetrwać oba
opóźnienia razem. Kocioł jest więc wzywany rzadko, a strefa może pozostać chłodna. Tak ma to
działać: strefa, której brakuje ciepła, a zawór jest zamknięty, jest zgłaszana, ale kocioł dla
niej nie grzeje. Rozwiązanie jest w VT: dla ogrzewania gazowego lub olejowego poradnik VT zaleca
cykl 30–60 minut i minimalne opóźnienie aktywacji 300 sekund. Każda faza „włączony” trwa wtedy
dłużej niż opóźnienie otwarcia. Żeby naprawa zniknęła, jedna faza „włączony” musi trwać około
dwóch opóźnień, więc strefa o małym zapotrzebowaniu może potrzebować dłuższego z tych cykli.

Jeśli strefa prosi o ciepło, ale nie jest otwarta dość długo, sprawdź też próg otwarcia jej zaworu
w VT. Naprawa „Strefa ... prosi o ciepło, ale nie jest otwarta dość długo”
wskazuje oba.

Jeszcze kilka rzeczy do wiedzy: urządzenie, które nie jest jeszcze załadowane przy starcie Home
Assistanta, jest odczytywane jako zamknięte, więc jego strefa czeka swoje 3 minuty. Jeden
termostat z dwiema głowicami, z których jedną wyłączono ręcznie, zostawiając jej zawór
otwarty, może liczyć się jako otwarty.

## Encje

Wtyczka tworzy jedno urządzenie, o nazwie wtyczki. Jej czujniki są zapisywane po każdym
sprawdzeniu, więc są niedostępne do pierwszego sprawdzenia i po zatrzymaniu wtyczki. Wezwanie do
grzania i czujniki tylko pokazują; żaden z nich nie jest poleceniem. Jedyne encje, które możesz
zmieniać, to przełączniki. Gdy ostatnie sprawdzenie wtyczki się nie powiodło, jej odpowiedź
obowiązuje najwyżej 2 minuty. „Dlaczego” przy wezwaniu do grzania pokazuje „Ostatnie sprawdzenie
wtyczki nie powiodło się”, zgodność pokazuje „Nie porównano”, a czujniki próśb stref są nieznane i
mają puste wszystkie atrybuty. Przełączniki pozostają dostępne.

Poniższe identyfikatory to te, które Home Assistant wygenerowałby z polskich nazw dla wpisu
wtyczki i strefy o nazwie „Salon”. Sprawdź identyfikatory w swoim Home Assistancie.

**Wezwanie do grzania** (`binary_sensor.vtherm_fine_grained_demand_wezwanie_do_grzania`). Odpowiedź
wtyczki dla VT: „Grzać” albo „Nie grzać”. Pokazuje stan nieznany, gdy wtyczka nie ma odpowiedzi,
której można zaufać, i wtedy decydują progi VT. Przy VT, który nie umie zapytać wtyczki, nadal
pokazuje jej odpowiedź, ale VT jej nie słucha. To jest to, co VT dostaje, gdy pyta; nie sygnał
sterujący, według którego trzeba działać. Atrybuty mówią, dlaczego:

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
- „Prośby (suma)” i „Kryterium mocy” („Włączone”, „Wyłączone”, „Nieużywane”).
- Strefy: „Strefy proszące o ciepło (otwarte)” z regułą i prośbą dla każdej, „Strefy proszące o
  ciepło, ale nieotwarte”, „Strefy proszące o ciepło, które teraz nie mogą same wzywać kotła”,
  „Strefy, których nie da się odczytać” i „Strefy brane pod uwagę”.

**Zgodność z regułą Versatile Thermostat**
(`sensor.vtherm_fine_grained_demand_zgodnosc_z_regula_versatile_thermostat`). Odpowiedź wtyczki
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

- VT działa na końcach cykli swoich stref i po swoim opóźnieniu aktywacji. Kilka minut przy każdej
  zmianie to więc kwestia czasu, nie błędna decyzja. Czytaj minuty razem z liczbą przypadków: dużo
  krótkich przypadków po kilka minut to kwestia czasu; kilka długich przypadków to prawdziwe
  różnice.
- Strefa wyłączona swoim przełącznikiem powoduje wzrost pierwszego licznika tam, gdzie progi VT
  nadal ją liczą.
- Restart Home Assistanta albo wtyczki zachowuje sumy.

**Jeden czujnik prośby na strefę** (`sensor.vtherm_fine_grained_demand_prosba_strefy_salon`), o
nazwie „Prośba strefy Salon”. Jego stan to „Brak”, „Częściowa”, „Pełna” albo „Pominięta (strefa
wyłączona lub otwarte okno)”. Jest nieznany, gdy strefy nie da się odczytać. Strefa dostaje swój
czujnik prośby, gdy kocioł centralny VT zaczyna ją liczyć. Gdy VT przestaje ją liczyć, jej
czujnik znika, a wraca, z tym samym identyfikatorem, gdy strefa jest znów liczona. Atrybuty mówią,
dlaczego: „Reguła” (która reguła kazała jej prosić, także „Bardzo zimna: prosi, aż się
dogrzeje”), „Udział w wezwaniu kotła” (na przykład „Liczona”, „Prosi o ciepło, zawór dopiero się
otworzył: policzy się po krótkiej chwili”, „Prosi o ciepło, ale jest zamknięta” albo „Prosi o
ciepło, ale teraz nie może sama wzywać kotła…”), „Wstrzymana, bo”, „Problem”, „Może sama
uruchomić kocioł”, „Może wzywać kocioł (jej przełącznik)”, „Naprawdę otwarta”, „Zapotrzebowanie
(%)”, „Niedogrzanie (K)”, „Czeka od”, „Udział czasu z pełnym zapotrzebowaniem (%)”, „Prosi o
ciepło niemal bez przerwy” i „Nigdy nie wezwie kotła”. Czujniki stref to encje diagnostyczne.
Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje;
encję można też przemianować ręcznie.

**Jeden przełącznik na strefę** (`switch.vtherm_fine_grained_demand_strefa_salon_moze_wzywac_kociol`),
o nazwie „Strefa Salon może wzywać kocioł”. Opisuje go „Przełącznik każdej strefy”. To encja
konfiguracyjna, domyślnie włączona.

**Karta statystyk.** Liczniki minut zasilają długoterminowe statystyki Home Assistanta. Ta karta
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
  - sensor.vtherm_fine_grained_demand_czas_gdy_regula_versatile_thermostat_mowila_grzac_a_wtyczka_nie
  - sensor.vtherm_fine_grained_demand_czas_gdy_wtyczka_mowila_grzac_a_regula_versatile_thermostat_nie
```

## W VTherm Dashboard

Jeśli używasz VTherm Dashboard (wersja 0.5.2 lub nowsza, poniżej 1.0; wtyczkę sprawdzono z 0.5.2), wtyczka
dodaje do niego dwa kafelki. Dashboard jest opcjonalny: bez niego niczego nie tracisz, a
ogrzewanie nigdy od niego nie zależy.

- **Na Przeglądzie** jeden kafelek dla domu. Pokazuje, czy potrzeba ciepła, i dlaczego, słowami;
  czy kocioł jest włączony, wyłączony albo niegotowy i jak długo może trwać jego start; własne
  progi wtyczki (prośby, od kiedy kocioł rusza i staje, kryterium mocy, gdy jest włączone); oraz
  strefy: które się liczą, które proszą, ale jeszcze się nie liczą (zawór dopiero się otworzył,
  zamknięta, nie wiadomo, czy otwarta, teraz nie może sama wzywać kotła) i których nie da się
  odczytać.
- **Na każdym termostacie** jeden kafelek, który mówi, czy ta strefa prosi o ciepło, i dlaczego:
  jej zapotrzebowanie, ile brakuje jej do nastawy i od jakiej wartości prosi.
- **Gdy decydują progi VT** (wtyczka nie działa), kafelek domu mówi o tym, podaje progi VT i
  termostaty, które teraz grzeją.

Te kafelki **zastępują** trzy kafelki kotła z VT (kocioł, moc kotła i kafelek kotła na
termostacie), dopóki wtyczka jest skonfigurowana. Progi VT zostają w konfiguracji VT, jako
rezerwa. Kafelki VT wracają, gdy wtyczka zostanie usunięta, a strona załadowana na nowo. Kafelki
tylko pokazują to, co pokazują encje: niczego nie zmieniają.

## Naprawy

Gdy coś wymaga Twojej uwagi, wtyczka zgłasza naprawę w Naprawach Home Assistanta. Większość
napraw pojawia się dopiero wtedy, gdy ich przyczyna trwa już jakiś czas, więc krótkie zakłócenie
niczego nie zgłosi; naprawy o tym, że VT nie idzie za wtyczką, i „Części ustawień nie dało się
użyć” pojawiają się od razu. Naprawa znika sama, gdy przyczyna ustąpi, z wyjątkiem „Strefa ...
ciągle prosi o ciepło”, którą zamykasz sam (patrz „Strefa, która ciągle prosi”). Naprawy strefy
czekają, dopóki brakuje VT albo nie pozwala on wtyczce odczytać swoich stref, a także gdy ostatnie
sprawdzenie samej wtyczki się nie powiodło, bo wtedy każda strefa wyglądałaby na zepsutą z tej
samej przyczyny.

**Versatile Thermostat**

- „Nie znaleziono Versatile Thermostat”: VT nie jest załadowany. Zainstaluj go lub włącz.
- „Versatile Thermostat nie pozwala wtyczce odczytać swoich stref”: ta wersja VT nie przyjmuje
  połączenia wtyczki. Zaktualizuj VT i przeładuj go.
- „Versatile Thermostat nie słucha wtyczki”: ten VT nie umie zapytać wtyczki o kocioł (żadne
  wydanie do 13.0.2 nie umie) albo ją odrzucił. Decydują progi VT. Zaktualizuj VT; wtyczka od razu
  zacznie decydować, gdy będzie mogła.
- „O kotle decyduje już inna wtyczka”: VT ma jedno miejsce na decydenta, a zajmuje je inna
  wtyczka. Zostaw jedną, potem uruchom tę wtyczkę ponownie.
- „Kocioł mógł zostać włączony”: kocioł centralny został wyłączony w VT, gdy kocioł pracował. Teraz
  nic go nie wyłączy: wyłącz go ręcznie. Naprawa znika, gdy kocioł centralny jest znów włączony
  albo gdy Home Assistant się zrestartuje.
- „Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką”: VT nie pyta wtyczki albo nie
  może przełączać kotła. Sprawdź, czy kocioł centralny ma obie komendy i czy żadna z jego encji nie
  jest wyłączona, potem przeładuj VT.
- „Oba progi Versatile Thermostat są wyłączone”: patrz „Sterowanie: kto kiedy decyduje”. Jej
  przycisk „Ustaw liczbę aktywnych urządzeń” ustawia ją na jeden po potwierdzeniu.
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

- „Części ustawień nie dało się użyć”: zapisane ustawienia, których nie dało się użyć, wróciły do
  domyślnych. Otwórz opcje; „Zapisz i zakończ” zapisuje wartości domyślne i naprawa znika.

### Strefa, która ciągle prosi

Ta naprawa mówi, że strefa miała pełne zapotrzebowanie (jej regulator chciał w pełni otwartego
zaworu lub włączonego przekaźnika) przez niemal cały swój czas pracy w ciągu wielu godzin: ciągle
prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały
grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik),
czujnik w zimnym lub przewiewnym miejscu. Decyzja wtyczki się nie zmienia. Gdy usuniesz przyczynę,
otwórz naprawę i potwierdź, że to naprawiono: wtyczka zacznie liczyć czas strefy od zera. Strefa
z wyłączonym przełącznikiem nie jest w ten sposób oceniana.

## Diagnostyka

Na stronie integracji „Pobierz diagnostykę” daje plik do zgłoszenia błędu. Zawiera wersje wtyczki,
Home Assistanta i VT, ustawienia wtyczki, jej ostatnie sprawdzenie w całości, to, co VT dostaje od
wtyczki i czy idzie za nią, zapisane sumy minut i stan jej napraw. Usuwa nazwy stref (mogą wskazywać
osoby) i każdy identyfikator encji. Identyfikatory wpisów VT zostają: są losowe i pozwalają osobie,
która utrzymuje wtyczkę, dopasować je do diagnostyki samego VT.

## Ze Smart Boilerem i bez niego

Wtyczka działa ze [Smart Boilerem][sb] i bez niego. Smart Boiler dalej podąża za kotłem
centralnym VT, więc nie ma w nim nic do zmiany. Czasy kotła (minimalny czas pracy, odpoczynek,
opóźnienie przed zatrzymaniem) zostają przy Smart Boilerze. Bez Smart Boilera zostają przy
własnych układach sterowania kotła. Start, który wstrzymuje Smart Boiler, to sprawa samego Smart
Boilera; wtyczka go nie widzi.

## Znane ograniczenia

- Wtyczka nie sięga do kotła, dopóki VT nie wyda swojego punktu rozszerzenia. Do tego czasu
  decydują progi VT, a wtyczka mówi o tym w Naprawach.
- Gdy każdy czujnik temperatury milczy dłużej niż jego limit, nie ma grzania; pamiętaj o mrozie.
- Chłodzenie nie jest sterowane: w trybie „tylko chłodzenie” wtyczka mówi „nie grzać”.
- Wtyczka nie widzi kotła, który nie poszedł za poleceniem VT.
- Strefa przemianowana w VT zachowuje nazwę swojego czujnika, dopóki wtyczka się nie przeładuje.
  Encję można przemianować ręcznie.
- Wiersze menu, które wtyczka sama generuje (lista sprawdzeń i to, co jeszcze do zatwierdzenia),
  idą za językiem systemowym Home Assistanta, nie Twoim.
- Różnice temperatur są w kelwinach i nigdy nie są przeliczane na stopnie Fahrenheita.
- Każde przeładowanie wtyczki zaczyna od nowa czas oczekiwania napraw.

## Usuwanie

**Wyłączenie wtyczki to wyłącznik.** W tej chwili decydują progi VT, więc najpierw je sprawdź
(patrz „Sterowanie: kto kiedy decyduje”). Usuń integrację na jej stronie w Home Assistancie. Jej
urządzenie i encje znikają razem z nią. VT dalej działa na własnych progach, tak jak przed
instalacją wtyczki.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler

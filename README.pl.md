[English version](README.md)

[![Commit activity on qas][commits-shield]][commits]
[![License][license-shield]][license]
[![HACS][hacs-shield]](#instalacja)
[![Buy me a coffee][bmc-shield]][bmc]

# Zone Boiler Demand for Versatile Thermostat

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
    <img src="docs/images/banner-light.png" alt="Zone Boiler Demand for Versatile Thermostat" width="600">
  </picture>
</p>

<p align="center"><b>
Decyduje, kiedy kocioł grzeje, strefa po strefie, według temperatur albo próśb regulatorów
oraz otwartych zaworów.
</b></p>

> **Po skonfigurowaniu wtyczka decyduje o kotle, a polecenia wysyła Versatile Thermostat.**
> Potrzebuje Versatile Thermostat 13.1.0 lub nowszego: [Wymagania](#wymagania).
> Zgłaszaj, co widzisz: [zgłoszenia][issues].
> Gdzie jesteśmy: [Stan](#stan) · co dalej: [Plan rozwoju](#plan-rozwoju).

**Zone Boiler Demand for Versatile Thermostat** współpracuje z [Versatile Thermostat][vt] (VT). To
wtyczka, nie jest częścią VT ani dziełem jego autorów. Decyduje, strefa po strefie, czy dom
potrzebuje teraz kotła. Strefa to jeden termostat VT, który liczy kocioł centralny VT. Cel: każda
strefa, której brakuje ciepła, je dostaje, a kocioł jest wzywany tylko wtedy, gdy jakaś strefa
naprawdę może to ciepło odebrać — bez małej strefy marznącej za wysokim progiem i bez palenia przy
zamkniętych zaworach. Kocioł centralny VT zostaje: pyta wtyczkę i to on wysyła kotłowi polecenia.

To **nie** jest regulator pomieszczeń (pomieszczenia zostają przy VT i jego algorytmach). Nie
ustawia temperatury wody w kotle, nie steruje zaworami, pompami ani pompami ciepła i nie wysyła
żadnych danych poza Twój Home Assistant, chyba że pozwolisz je czytać asystentowi AI.

**Jeden próg pasuje do niewielu domów.** Kocioł centralny VT włącza kocioł według jednego progu dla
całego domu: liczby aktywnych urządzeń (zaworów, przełączników) albo ich łącznej mocy. Gdy próg jest
wysoki, sama mała strefa nigdy nie uruchomi kotła. Gdy jest niski, uruchamia go każde krótkie
wezwanie i każdy lekko uchylony zawór. Wtyczka bierze pod uwagę każdą strefę osobno: wybierasz, jak każda
woła kocioł, a liczą się tylko otwarte strefy.

<img src="docs/images/problem-pl.svg" alt="Jeden wysoki próg, jeden niski próg i strefa po strefie" width="100%">

# Wymagania

| Wymaganie | Wersja |
|---|---|
| Home Assistant | 2026.11.0 lub nowszy |
| Versatile Thermostat | 13.1.0 lub nowszy: pierwsze wydanie, które umie zapytać wtyczkę o kocioł. Dopóki 13.1 jest tylko wersją przedpremierową, także dla niego wybierz **Include pre-releases**. Kocioł centralny musi być w nim ustawiony |
| `vtherm_api` | 0.15.0 lub nowsza; Home Assistant instaluje ją z wtyczką |
| SmartPI, Auto-TPI | opcjonalne; działa każdy algorytm stref VT. Strefa, której algorytm nie podaje, o ile prosi, woła tylko według temperatury |
| VTherm Dashboard | opcjonalny; 0.5.2 lub nowszy, przed 1.0 |

Nadaje się każdy kocioł, który VT potrafi włączać i wyłączać jako kocioł centralny. Wtyczka czyta strefy VT przez
jego własny interfejs wtyczek i nigdy sama nie przełącza kotła. Co najpierw ustawić w VT:
[przewodnik, część 1][guide-prerequisites].

# Instalacja

Zainstaluj najnowsze wydanie ze [strony wydań][releases]. W skrócie:

1. Dodaj `Shadow-230/vtherm-zone-boiler-demand` z linku: w Marketplace (Home Assistant 2026.11 i
   nowszy). Ten przycisk otwiera je w Twoim Home Assistancie:

   [![Otwórz to repozytorium w Marketplace Twojego Home Assistanta][marketplace-badge]][marketplace-link]
2. Zainstaluj: Home Assistant proponuje najnowsze wydanie. Dopóki wydane są tylko bety
   i kandydaci do wydania, najpierw wybierz **Include pre-releases** w menu na stronie wtyczki.
3. Uruchom ponownie Home Assistant.

Masz pierwszą betę, która miała inną nazwę? Zobacz [przewodnik][guide-first-beta].

Krok po kroku, także ręcznie: [przewodnik, część 2][guide-install]. Potem
[szybki start][guide-start] prowadzi przez ustawienia.

# Co robi

- **Decyduje strefa po strefie.** Liczą się tylko strefy, które potrzebują ciepła i mają otwarty
  zawór. Kocioł uruchamia jedna strefa, której wyraźnie brakuje ciepła, albo kilka, którym brakuje po
  trochu.
- **Dwa mechanizmy,** wybierane dla każdej strefy. **Według temperatury:** ile brakuje do nastawy; strefa
  o przeciętnej mocy sama uruchamia kocioł, gdy brakuje jej 0,1 °C. **Według mocy:** waty, o które prosi;
  otwarte strefy razem muszą dojść do progu mocy ustawionego w kotle centralnym VT albo jedna strefa do
  watów, które jej podasz. Kocioł rusza, gdy
  wystarczy jeden mechanizm; obu się nie dodaje. Dopóki nie wybierzesz, strefa nie woła kotła, a mówi o
  tym naprawa.
- **Moc liczy się sama.** Według temperatury mocniejsza strefa woła wcześniej.
- **Grzeje, aż strefy mają dość.** Gdy kocioł ruszy, grzeje, aż strefy w wezwaniu mają dość. Według
  temperatury: 0,1 °C powyżej nastawy albo zawór zamknięty przez regulator. Według mocy: otwarte strefy
  razem proszą o mniej niż próg mocy minus histereza, którą ustawiasz (na początek 50 W), więc przy 350 W
  kocioł rusza od 350 W, a staje poniżej 300 W.
- **Coś innego może wstrzymać ogrzewanie,** jeśli to wybierzesz: dopóki wskazana encja jest włączona,
  wtyczka nie woła kotła.
- **Grzać tylko przy otwartym zaworze:** wtyczka nie wzywa kotła, gdy VT zgłasza wszystkie zawory
  jako zamknięte. **Opóźnienie załączenia** w VT ustaw na czas, którego zawory potrzebują na
  otwarcie.
- **Nie każda strefa musi uruchamiać kocioł:** to ustawienie każdej strefy. Strefa, która nie może wołać
  kotła sama, nie dostanie ciepła, gdy zimno jest tylko w niej, nawet w mróz.
- **Wezwanie nie kończy się tam, gdzie się zaczęło.** Cofa się tylko, gdy kocioł jeszcze nie
  pracował, i kończy się trochę dalej, niż się zaczęło. Przekaźnik z krótkim cyklem może sprawić, że
  kocioł będzie stawał i ruszał w każdym cyklu: zobacz [przekaźniki w
  przewodniku](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia).
- **Mówi dlaczego, słowami.** Wezwanie do grzania podaje powód odpowiedzi i wymienia strefy, które się
  liczą, które są zamknięte i których nie da się odczytać. Każda strefa ma własny czujnik: czego
  potrzebuje, o ile prosi i co ją wstrzymuje.
- **Pokazuje, co zmienia.** Liczy minuty, w których własna reguła VT by grzała, a wtyczka nie, i te, w
  których wtyczka grzała, a reguła VT by nie grzała. Statystyki Home Assistanta przechowują je dzień
  po dniu.
- **Przez VT, nie obok niego.** Wszystkie polecenia wysyła VT, a jego progi zostają rezerwą: decydują
  zawsze, gdy wtyczki nie ma, jest wyłączona albo nie ma świeżej odpowiedzi. Zostaw przynajmniej jeden
  z nich włączony.
- **Ostrożna wobec złych danych.** Strefa, której temperatura jest starsza niż zwłoka trybu
  bezpiecznego VT, nie liczy się. Gdy milczą wszystkie termometry, nie ma grzania.
- **W VTherm Dashboard,** jeśli go używasz: kafelek domu, kafelek wszystkich stref i kafelek na każdym
  termostacie oraz zakładka ze wskaźnikiem każdego mechanizmu i wykresem ostatnich 24 godzin. Wskaźnik
  pokazuje, gdzie kocioł rusza, a według mocy także, gdzie staje.
- **Na Twoich dashboardach w Home Assistant:** trzy karty, kocioł, wykres i strefy, ze zwykłej listy
  kart Home Assistanta. Nie potrzebują VTherm Dashboard.
- **Naprawy prostym językiem,** gdy potrzebna jest Twoja reakcja: kocioł centralny VT bez poleceń, oba
  jego progi wyłączone, brak progu mocy dla stref według mocy, strefa bez mechanizmu albo bez mocy,
  opóźnienie załączenia równe 0, strefa dużo poniżej nastawy bez ciepła.
- **Czasy kotła zostają na swoim miejscu.** Minimalny czas pracy, odpoczynek i opóźnienie przed
  zatrzymaniem nie należą do tej wtyczki. Okna należą do VT.
- **Dane, które udostępnia:** wezwanie do grzania z powodem, zgodność z regułą VT, dwa liczniki minut, dla
  każdej strefy jej prośba oraz „Brak ciepła z kotła”: czy grzejniki nie dostają ciepła z kotła, dla
  regulatora takiego jak SmartPI.
- **Dla asystentów AI,** jeśli to włączysz: cztery narzędzia, które tylko czytają odpowiedź wtyczki,
  strefy, historię i ustawienia, także przez serwer MCP Home Assistanta.
- Każda opcja ma ostrożną wartość domyślną i opis, który mówi, co robi i czym ryzykuje.

# Jak to wygląda

**Jak części do siebie pasują.** Wtyczka czyta strefy VT, VT pyta wtyczkę, czy grzać, i to VT wysyła
polecenia do kotła.

<img src="docs/images/how-pl.svg" alt="Strefy, wtyczka, kocioł centralny Versatile Thermostat i kocioł" width="100%">

Obrazki niżej pokazują wymyślone strefy: najpierw wtyczkę w prawdziwym VTherm Dashboard, potem jej karty.

**Dwa kafelki w dashboardzie: dom i jedna strefa.** Na stronie przeglądu: czy ciepło jest potrzebne i
dlaczego, ostrzeżenie, gdy VT nie słucha wtyczki, jak blisko do startu kotła, mały wykres ostatnich
godzin oraz strefy, które się liczą. Na stronie termostatu: ile tej strefie brakuje albo o ile prosi
i kiedy rusza kocioł.

![Kafelek domu z dwoma wskaźnikami, według mocy i według temperatury, małym wykresem i strefami, a obok kafelek jednej strefy](docs/images/dashboard-tiles-pl.png)

**Ostatnie godziny, na własnej zakładce wtyczki.** Odpowiedź teraz, jak blisko do startu kotła, czego
potrzebowała każda strefa w ciągu ostatnich 1, 6 lub 24 godzin, oraz temperatura, nastawa i powód każdej
strefy.

![Strona Podgląd: odpowiedź teraz, dwa wskaźniki tego, jak blisko do startu kotła, według mocy i według temperatury, wykres ostatnich godzin i strefy z temperaturami](docs/images/dashboard-overview-pl.png)

**Trzy karty na własny dashboard.** Kocioł, wykres ostatnich godzin i strefy. Dodajesz je z listy kart
Home Assistanta i ustawiasz w jego edytorze wizualnym.

![Trzy karty obok siebie: kocioł z dwoma wskaźnikami tego, jak blisko do startu, według mocy i według temperatury, wykres ostatnich godzin i lista stref](docs/images/cards-pl.png)

# Do czego się przydaje

- **Mała strefa, która pozostaje zimna.** Sama mała strefa nigdy nie sięga progu dla całego domu. Gdy
  woła według temperatury albo od własnych watów, jest ogrzewana sama dla siebie.
- **Dwie strefy, którym brakuje po trochu.** Dwie z jednego mechanizmu, każdej brakuje po trochu, razem uruchamiają kocioł.
- **Kocioł, który rusza dla każdego lekko uchylonego zaworu.** Zawór otwarty bez prośby nie woła kotła;
  woła go strefa, której brakuje ciepła.
- **Pokój gościnny,** ustawiony tak, by grzał się razem z innymi: sam nie uruchamia kotła, ale im
  pomaga.
- **Podłogówka na wolnych siłownikach termicznych.** **Opóźnienie załączenia** z VT daje zaworowi czas na
  otwarcie, a wtyczka pilnuje, by był otwarty, więc woda ma dokąd płynąć, gdy kocioł rusza.
- **Coś jest nie tak z pokojem.** Za mały grzejnik, zablokowany zawór, czujnik w przeciągu: strefa
  ciągle prosi, a naprawa podaje jej nazwę.

# Dokumentacja

Wszystko, czego potrzebuje użytkownik, jest w **przewodniku** — 🇵🇱 [Przewodnik
użytkownika][guide] · 🇬🇧 [User guide][guide-en]:

| Co chcesz wiedzieć | Gdzie w przewodniku |
|---|---|
| [Co jest potrzebne][guide-prerequisites], [jak zainstalować][guide-install], [pierwsze ustawienia][guide-start] | 1–3 |
| [Jak to działa: kiedy kocioł jest wzywany, ustawienia każdej strefy, wolne zawory, dashboard, karty, asystenci AI][guide-how] | 4 |
| [Połączenie z Versatile Thermostat][guide-link] | 5 |
| [Bezpieczeństwo: kto kiedy decyduje i co zostaje w razie awarii][guide-safety] | 6 |
| [Co znaczy każda naprawa][guide-repairs] | 7 |
| [Stany sterowania na diagramie][guide-states] | 8 |
| [Encje][guide-entities] | 9 |
| [Jak często odświeżają się dane][guide-updates] i [co zostaje lokalnie][guide-local] | 10, 11 |
| [Opcje i czym każda ryzykuje][guide-options] | 12 |
| [Przykłady automatyzacji][guide-automations] | 13 |
| [Rozwiązywanie problemów][guide-troubleshooting] | 14 |
| [Znane ograniczenia][guide-limitations] | 15 |
| [Usuwanie][guide-removal] | 16 |

Plany wydań i wszystkie inne dokumenty są wymienione na [mapie dokumentacji][docs-map].

Gałąź `main` zawiera kod gotowy do wydania i te dokumenty; rozwijany kod jest na gałęzi [`qas`][qas].

# Stan

Jest już kandydat do wydania wersji 0.1. Co jest zrobione, w pracy i do zrobienia,
pozycja po pozycji, pokazuje jedna tablica: [plan rozwoju][plan].

Co się zmienia, pozycja po pozycji: [CHANGELOG.md](CHANGELOG.md). Każde wydanie jest na
[stronie wydań][releases].

# Plan rozwoju

| Wydanie | Zawartość |
|---|---|
| 0.1 Wezwanie kotła | decyzja strefa po strefie przez VT, ustawienia każdej strefy, encje, naprawy, kafelki i zakładka dashboardu, karty na własne dashboardy, dane dla asystentów AI |

Po 0.1 nie planujemy nowych funkcji. Co będzie dalej, zależy od Waszych [zgłoszeń][issues]; pomysły,
które odpadły, i powody są w [planie rozwoju][plan]. Cele są zamierzeniami, nie zobowiązaniami.

# Współtworzenie

Wkład jest mile widziany — otwieraj pull requesty do `qas`. Najpierw przeczytaj
[`CONTRIBUTING.md`][contributing] (po angielsku): ta integracja decyduje, kiedy grzeje kocioł w domu,
więc każda zmiana jest mała, przetestowana i przejrzana.

# ☕ Wsparcie

Jeśli ta wtyczka Ci się przydaje, możesz wesprzeć jej rozwój tutaj:

<a href="https://buymeacoffee.com/shadow23"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" height="50"></a>

# Autorzy

[@Shadow-230](https://github.com/Shadow-230)

# Licencja

[GNU Affero General Public License v3.0][license] (AGPL-3.0-only): każdy może używać wtyczki,
zmieniać ją i udostępniać za darmo, a kto wbuduje ją we własne oprogramowanie albo udostępni
przez sieć, udostępnia swój kod na tej samej licencji.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[qas]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/tree/qas
[contributing]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/CONTRIBUTING.md
[license]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/LICENSE
[releases]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases
[issues]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/issues
[commits]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/commits/qas
[plan]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/development/plan.md
[marketplace-link]: https://my.home-assistant.io/redirect/marketplace_repository/?owner=Shadow-230&repository=vtherm-zone-boiler-demand&category=integration
[bmc]: https://buymeacoffee.com/shadow23
[guide]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md
[guide-prerequisites]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#prerequisites
[guide-install]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#installation
[guide-start]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#quick-start
[guide-how]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#how-it-works
[guide-link]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#link-with-vt
[guide-safety]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#safety
[guide-repairs]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#repairs
[guide-states]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#state-diagram
[guide-entities]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#entities
[guide-updates]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#data-updates
[guide-local]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#what-stays-local
[guide-options]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#options-and-risks
[guide-automations]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#automation-examples
[guide-troubleshooting]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#troubleshooting
[guide-limitations]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#known-limitations
[guide-first-beta]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#from-the-first-beta
[guide-removal]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md#removal
[guide-en]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md
[docs-map]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/README.md
[commits-shield]: https://img.shields.io/github/commit-activity/m/Shadow-230/vtherm-zone-boiler-demand/qas.svg?style=for-the-badge
[license-shield]: https://img.shields.io/badge/license-AGPL--3.0-blue.svg?style=for-the-badge
[hacs-shield]: https://img.shields.io/badge/HACS-custom%20repository-orange.svg?style=for-the-badge
[marketplace-badge]: https://my.home-assistant.io/badges/marketplace_repository.svg
[bmc-shield]: https://img.shields.io/badge/buy%20me%20a%20coffee-shadow23-ffdd00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black

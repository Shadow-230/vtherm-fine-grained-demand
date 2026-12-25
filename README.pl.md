# VTherm Fine-Grained Demand

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
  <img src="docs/images/banner-light.png" alt="VTherm Fine-Grained Demand" width="600">
</picture>

Decyduje, kiedy kocioł grzeje, strefa po strefie, dla [Versatile Thermostat][vt].

[English](README.md)

> **Stan: w budowie.** Po skonfigurowaniu wtyczka decyduje o kotle, ale potrzebuje wydania
> Versatile Thermostat, które umie ją zapytać; żadne do 13.0.2 tego nie ma. Do tego czasu decydują
> własne progi Versatile Thermostat.

## Po co

Kocioł centralny Versatile Thermostat włącza kocioł według jednego progu dla całego domu: liczby
aktywnych urządzeń grzewczych (zaworów, przełączników) albo ich łącznej mocy. Jeden próg pasuje do niewielu domów: ustawiony
wysoko — mała strefa nigdy nie uruchomi kotła; ustawiony nisko — kocioł startuje przy każdym
krótkim wezwaniu i lekko uchylonym zaworze.

VTherm Fine-Grained Demand patrzy na każdą strefę, czyli jeden termostat Versatile
Thermostat, który Versatile Thermostat liczy do kotła centralnego. Decyduje, strefa po strefie,
czy dom potrzebuje kotła — tak, by każda strefa, której brakuje ciepła, je dostała, a kocioł
pracował tylko wtedy, gdy strefa naprawdę pobiera ciepło.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/problem-pl-dark.svg">
  <img src="docs/images/problem-pl-light.svg" alt="Jeden wysoki próg, jeden niski próg i strefa po strefie" width="100%">
</picture>

## Jak współpracuje z Versatile Thermostat

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-pl-dark.svg">
  <img src="docs/images/how-pl-light.svg" alt="Strefy, wtyczka, kocioł centralny Versatile Thermostat i kocioł" width="100%">
</picture>

- **Przez Versatile Thermostat, nie obok niego.** Kocioł centralny Versatile Thermostat zostaje i
  działa bez tej wtyczki. Wtyczka przekazuje swoją decyzję Versatile Thermostat, który dalej
  wysyła kotłowi polecenia. Wtyczka nigdy sama nie przełącza kotła.
- Gdy wtyczki nie ma, jest wyłączona, zawiedzie albo nie odpowie na czas, Versatile Thermostat
  wraca do własnych progów — dlatego zostaw je ustawione.
- Wtyczka potrzebuje wydania Versatile Thermostat z punktem rozszerzenia dla kotła centralnego.
  Żadne wydanie do 13.0.2 go nie ma. Przy starszym wtyczka mówi o tym w Naprawach, a progi
  Versatile Thermostat decydują dalej.
- Dla Twoich automatyzacji: przełącznik każdej strefy, „… może wzywać kocioł”, odbiera strefie
  możliwość samodzielnego uruchomienia kotła.
- Jej kafelki pokazują się w VTherm Dashboard, jeśli go używasz.
- Działa ze [Smart Boilerem][sb] i bez niego: Smart Boiler dalej podąża za kotłem centralnym
  Versatile Thermostat.

## Instalacja

Wtyczkę instaluje się z jej [wydań](https://github.com/Shadow-230/vtherm-fine-grained-demand/releases);
dopóki ta strona jest pusta, nie ma czego instalować. Wtyczka potrzebuje Home Assistant 2026.11.0
lub nowszego oraz Versatile Thermostat ze skonfigurowanym kotłem centralnym.

- Przez HACS, jako repozytorium własne. Wersje beta i kandydaci na wydanie są na liście tylko
  wtedy, gdy w HACS jest włączony przełącznik wersji testowych dla tego repozytorium.
- Wybierz wydanie, a nie gałąź `main`: gałąź nie ma pliku zip, więc pobieranie kończy się błędem.
- Ręcznie: rozpakuj `vtherm_fine_grained_demand.zip` z wydania do
  `custom_components/vtherm_fine_grained_demand/`, potem uruchom Home Assistant ponownie.

Kroki są w [podręczniku użytkownika](docs/pl/user-guide.md#instalacja).

## Dokumentacja

[Podręcznik użytkownika](docs/pl/user-guide.md): co wtyczka robi, a czego nie robi, czego potrzebuje
Versatile Thermostat, kto kiedy decyduje, ustawienia, encje, kafelki dashboardu, naprawy i znane
ograniczenia.

## Współtworzenie

Zobacz [CONTRIBUTING.md](CONTRIBUTING.md) (po angielsku).

## Licencja

[GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler

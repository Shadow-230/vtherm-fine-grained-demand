[English version](../../en/technical/simulator-results.md)

# Zone Boiler Demand for Versatile Thermostat: wyniki symulatora

Status: aktualny.

Co do tej pory pokazał symulator wtyczki, ułożone według pytań: co wypróbowano i skąd wzięły się wartości. Sam
symulator opisuje [dokumentacja techniczna](technical.md#7-testowanie).

## 1. Jak czytać liczby

- **Symulator** to program, który liczy, jak wymyślone pokoje się grzeją i stygną, jak działają regulatory i
  przekaźniki i kiedy pracuje kocioł. Może powtórzyć te same dni z inną regułą, więc reguły da się porównać. To
  nie jest dom, kocioł ani pomiar i nic nie wie o twoim domu.
- **To obliczenia, a nie pomiary,** i żadna obietnica dla prawdziwego domu. Ufaj kolejności wariantów i temu,
  jak duża jest mniej więcej różnica, a nie pojedynczej liczbie.
- **Za zimno** to część czasu od 10:00 do 22:00, w której strefa jest poniżej nastawy o 0,3 °C lub więcej, a w
  seriach z 28.12.2026 o 0,1 °C lub więcej. **Średnio** to średnia ze wszystkich stref, **najzimniejsza** to
  najgorsza strefa w każdym domu. **Niedobór** mówi, ile °C średnio brakuje strefie do nastawy. **Starty** to
  starty palnika na dobę, a **gaz** podany jest w kWh na dobę.
- **Wcześniejsza beta** to reguła wcześniejszej bety wtyczki, z wartościami domyślnymi z danego dnia: strefy
  miały w niej głosy. Obecny mechanizm według temperatury opisuje 3.8; 3.9 (według mocy) i 3.10 (oba mechanizmy w jednym domu) dotyczą trzeciej bety. **Próg VT** to własny próg
  mocy VT, ustawiony na 2,8 % mocy wszystkich stref razem, chyba że tekst mówi inaczej. Jego opóźnienie
  aktywacji to 0 w seriach z 27.12.2026 i 2 minuty w seriach z 28.12.2026.
- **Seria** to nazwa surowych wyników, z datą na początku. Nie ma ich w repozytorium.
- **Przypadek:** każdy przebieg ma ziarno, czyli liczbę, z której powstają jego losowe zakłócenia. Ze SmartPI, w
  średniej z pięciu domów, samo nowe ziarno zmienia różnicę między dwiema regułami o 3 do 4 punktów (średnio), 5
  do 12 punktów (najzimniejsza), 1 do 4 startów i około 0,2 kWh. Z TPI to około 0,5 punktu, 1,8 punktu, 1,5
  startu i 0,15 kWh. Mniejsze różnice niczego nie dowodzą.

## 2. Co symulowano

- **Domy:** wszystkie wymyślone. Od 1 do 14 stref; grzejniki, wolna podłogówka albo jedno i drugie; mała
  łazienka; za małe grzejniki; kocioł, który umie się tylko włączyć i wyłączyć.
- **Pogoda:** wymyślona, na zewnątrz średnio -14, -8, 0, 7, 14 lub 17,5 °C.
- **Regulatory:** proste TPI, Auto TPI z VT (VT 13.0.2) i SmartPI 1.2.0. Dwa ostatnie zwykle uczyły się od 10
  do 14 dni, zanim zaczęły się dni mierzone.

## 3. Wyniki

### 3.1 Wartości domyślne wcześniejszej bety

**Pierwsze wartości** (sześć domów, -8 i 7 °C). W porównaniu z liczeniem otwartych zaworów przez VT (wystarczy
jeden) wybrany zestaw zużył od 0 do 4,9 % mniej gazu, a palnik ruszał od 23 do 70 % rzadziej (w jednym domu
przy -8 °C tak samo często). Cena: strefom dłużej brakowało 0,1 °C lub więcej. Zestaw nie spełnił 10 ze 108
warunków, a wartości wzięte wprost z literatury 59. Seria: `2026-12-18-p3-sim`,
`2026-12-18-literature-values`.

**Prośba strefy kończy się przy nastawie** (niedobór; starty; gaz). Startów jest mniej więcej o połowę mniej,
gazu od 1 do 4 % mniej, a pokoje są chłodniejsze o kilka setnych stopnia. Słabe grzanie mało ociepla, a dodaje
startów, więc zostało wyłączone. Seria: `2026-12-26-hold-sim`.

| Na zewnątrz | Liczenie otwartych zaworów przez VT | Wcześniejsza beta | Wcześniejsza beta z włączonym słabym grzaniem |
|---|---|---|---|
| -14 °C | 0,24 °C; 86; 103,9 | 0,27 °C; 50; 102,8 | 0,25 °C; 63; 103,3 |
| -8 °C | 0,12 °C; 100; 84,0 | 0,16 °C; 43; 82,2 | 0,13 °C; 61; 83,0 |
| 7 °C | 0,01 °C; 50; 40,8 | 0,05 °C; 19; 39,3 | 0,04 °C; 20; 39,5 |

**„O ile strefa może być poniżej nastawy” 0,2 zamiast 0,3 °C, „Trochę zimna od” 0,15 zamiast 0,25 °C.** Z Auto
TPI strefom brakowało 0,3 °C (średnio) przez 0,6 zamiast 2,7 % czasu przy -8 °C i przez 0,1 zamiast 0,9 % przy 7
°C, a ze SmartPI przez 0,3 zamiast 4,5 % i 0,1 zamiast 1,4 %. Ceną było od 1 do 4 startów więcej. Gaz zmienił
się o mniej niż 0,3 kWh, a to przypadek. Te wartości stały się domyślne we wcześniejszej becie; obecna reguła ma
inne ustawienia (3.8). W silny mróz pomagają niewiele: przy -14 °C około 75 % niedoboru brało się z za małych
grzejników, a samo VT zostawiało te pokoje tak samo zimne. Seria: `2026-12-26-real-regulators`,
`2026-12-26-cold-sim`.

### 3.2 Krótkie włączenia i cykl przekaźników

- **Krótkie włączenia:** cztery strefy z grzejnikami na przekaźnikach, z cyklem 5 minut, uruchamiały kocioł 281
  razy na dobę przy -8 °C i 161 razy przy 7 °C, zwykle na pół minuty. Strefa traciła głos w każdej przerwie
  przekaźnika. Gdy zachowywała go w przerwie krótszej niż czas, który wcześniejsza beta dawała zaworowi na
  otwarcie, startów było 29 i 32, a niedobór najzimniejszej strefy spadł z 0,74 do 0,42 °C i z 0,89 do 0,44 °C.
  Cykl 10 minut pozostał tak samo zły: 144 i 131 startów. Seria: `2026-12-26-short-runs`.
- **Kocioł za mocny na mały dom,** który umie się tylko włączyć i wyłączyć, rusza od 62 do 72 razy na dobę przy
  każdej regule, która czeka na zimną strefę. Seria: `2026-12-27-combos`.
- **Cykl** (Auto TPI, cztery strefy, zwykle jeden przebieg na liczbę; starty; za zimno o 0,3 °C, średnio):
  grzejnikom najlepiej służy 30 minut, podłogówce w mróz 5, a przy 10 minutach startów jest najwięcej. Dwa
  przebiegi grzejników przy 5 minutach pokazują, jak dużo robi przypadek. Rada:
  [4.3](../user-guide/user-guide.md#43-wolne-zawory-siłowniki-termiczne-i-próg-otwarcia) w przewodniku
  użytkownika. Seria: `2026-12-27-relay-hold`.

| Cykl w VT | Grzejniki, -8 °C | Grzejniki, 7 °C | Podłogówka, -8 °C | Podłogówka, 7 °C |
|---|---|---|---|---|
| 5 minut | 36; 8,7 % (drugi przebieg 24; 4,5 %) | od 10 do 12 | od 61 do 64; od 6,5 do 9,5 % | 22 |
| 10 minut | 69; 6,9 % | 29 | 72; 9,0 % | 32 |
| 30 minut | 32; 3,2 % | 14 | od 61 do 62; od 15,0 do 15,9 % | 22 |
| 60 minut | 16; 20,8 % | 14 | 57; 20,0 % | 19 |

### 3.3 Wolna podłogówka, małe strefy, termometry

- **Przy wolnej podłogówce dłuższe czekanie kosztuje ciepło i niczego nie oszczędza.** Sama podłogówka na
  przekaźnikach, TPI, -8 °C, za zimno o 0,3 °C: 0,3 %, gdy kocioł wzywa dowolny otwarty zawór; 18,9, 27,1 i 36,9
  %, gdy jednej strefie musi brakować 0,2, 0,3 lub 0,5 °C; 3,7 %, gdy kilka trochę zimnych stref może go wezwać
  także razem. Seria: `2026-12-27-floors`.
- **Ze SmartPI część chłodu podłogówki bierze się z samego SmartPI:** gdy było za ciepło, prosi potem o
  niewiele. W jednym przebiegu najzimniejsza strefa była za zimna przez 72 % czasu przy każdej próbowanej
  regule, choć kocioł był wzywany od 22 do 24 godzin na dobę. Seria: `2026-12-27-combos`.
- **Mała strefa, która prosi sama** (TPI, 7 °C, siedem domów), wywołała 1,0 z 2,6 włączeń na dobę krótszych niż
  5 minut, a przy progu VT 1,7 z 10,4. Granica 0,5 °C przez 30 minut dała od 0,5 do 0,9, ale strefa była za
  zimna przez 6 do 9 % czasu zamiast 1,3 do 1,7 %. Wcześniejsza beta została więc przy 0,2 °C przez 5 minut.
  Seria: `2026-12-27-small-room`.
- **Krok termometru** (TPI, trzy domy z grzejnikami, jedno ziarno, najzimniejsza strefa za zimna o 0,3 °C, 7
  °C): 0 % przy kroku 0,1 °C, około 1 % przy 0,2 °C, od 0,1 do 0,2 % przy zaokrągleniu do 0,5 °C, ale od 13 do
  14 %, gdy termometr zgłasza dopiero zmianę o całe 0,5 °C (przy -8 °C 36 %, a z krokiem 0,1 °C od 10 do 16 %).
  Wybieraj więc krok 0,1 lub 0,2 °C. Nie sprawdzono, które prawdziwe termometry tak czekają. Seria:
  `2026-12-27-combos`.

### 3.4 Własne progi VT a wcześniejsza beta

Najzimniejsza strefa za zimna o 0,3 °C; starty; gaz; godziny, przez które kocioł jest wzywany. Seria:
`2026-12-27-combos`.

| Regulator, na zewnątrz | Próg VT | Wcześniejsza beta |
|---|---|---|
| SmartPI, 7 °C | 3,1 %; 30,5; 44,2; 11,1 h | 9,1 %; 24,8; 43,3; 6,3 h |
| SmartPI, -8 °C | 12,3 %; 42,3; 102,2; 17,5 h | 10,1 %; 30,2; 101,2; 12,0 h |
| TPI, 7 °C | 2,7 %; 25,9; 47,2; 9,7 h | 0,0 %; 16,3; 47,0; 5,1 h |
| TPI, 0 °C | 2,0 %; 41,0; 78,1; 16,9 h | 4,4 %; 20,7; 76,2; 7,8 h |
| TPI, -8 °C | 5,9 %; 42,1; 111,7; 19,9 h | 11,5 %; 29,9; 110,2; 11,7 h |

- **Wcześniejsza beta** wzywała kocioł przez znacznie mniej godzin, uruchamiała go od 19 do 50 % rzadziej i
  zużywała od 0,4 do 2,4 % mniej gazu. Ze SmartPI różnice w cieple mieściły się w przypadku.
- **Część tego gazu to trochę chłodniejszy dom.** Licząc od 0,1 °C (TPI, 24 przebiegi), strefy były za zimne
  przez 2,5 % (średnio) i 6,9 % (najzimniejsza) z progiem VT, a z wcześniejszą betą przez 12,1 i 22,6 %. Seria:
  `2026-12-28-above-setpoint`.
- **Najlepszy próg mocy VT zależy od pogody:** w jednym domu od 25 do 27 % mocy przy -8 °C, a 10 % przy 7 °C.
  Progi temperatury VT dla TPI pasują do grzejników, ale najgorsza podłogówka była z nimi za zimna przez 25 %
  czasu przy -8 °C. Seria: `2026-12-27-vt-alone`.

### 3.5 Próby: suma próśb czy głosy

**Serie w 3.5 do 3.7 porównują reguły, które można by zbudować. Nie opisują działania wtyczki, a ich
wartości nie są jej ustawieniami.** SmartPI, sześć domów, najzimniejsza strefa za zimna o 0,3 °C; starty; gaz:

| Co wzywa kocioł | -8 °C | 7 °C |
|---|---|---|
| dowolny otwarty zawór | 9,3 %; 74; 121,1 | 4,4 %; 44; 50,3 |
| próg VT | 10,9 %; 74; 121,1 | 5,1 %; 42; 50,1 |
| głosy: reguła wcześniejszej bety | 14,8 %; 56; 119,8 | 15,5 %; 36; 49,0 |
| zsumowane prośby regulatorów, według mocy, bez stref za ciepłych | 14,0 %; 57; 119,8 | 14,6 %; 36; 49,0 |
| zsumowane brakujące stopnie wszystkich stref | 10,6 %; 56; 119,8 | 7,2 %; 34; 49,2 |

Przy 7 °C prawie całą różnicę robi jeden dom, w którym przekaźniki podłogówki włączają się razem. Bez niego
każda reguła daje od 0,8 do 3,6 %. To, jak duża musiała być suma, prawie nie miało znaczenia. Liczyło się to,
czy strefie musiało najpierw być za zimno. Seria: `2026-12-27-campaign`. Drugi symulator, napisany osobno, dał
tę samą kolejność: im wcześniej reguła wzywa kocioł, tym cieplejszy dom i tym więcej gazu, o około 1 %. Nie
potwierdził wielkości różnic, bo zależy ona od tego, jak szybko stygnie powietrze w pokoju. Seria:
`2026-12-27-second-model`.

### 3.6 Próby: moc jako waga, opóźnienie aktywacji VT

- **Moc nic nie daje.** Większe grzejniki liczone do dwóch razy, w porównaniu z każdą strefą liczoną tak samo:
  ze SmartPI przy 7 °C (15 przebiegów) 0,1 punktu mniej (średnio), 0,2 punktu więcej (najzimniejsza), tyle samo
  startów, 0,05 kWh więcej, a z TPI bez różnicy. Obecna reguła korzysta z mocy, przy własnym progu każdej
  strefy; w tej postaci ta seria jej nie sprawdzała. Gdy małe grzejniki liczyły się mniej, mała strefa w domu z
  dwiema strefami była za zimna o 34 punkty dłużej. Seria: `2026-12-28-above-setpoint`.
- **Opóźnienie VT kosztuje trochę ciepła w łagodną pogodę.** Reguła wcześniejszej bety sama czekała już 3 minuty
  na zawór. Gdy opóźnienie VT skrócono z 2 minut do 0, strefom brakowało 0,1 °C przez 5,2 zamiast 6,2 % czasu
  (średnio) i 13,2 zamiast 17,0 % (najzimniejsza), za 1,1 startu więcej (SmartPI, 7 °C, 15 przebiegów).
  Najwięcej zyskał dom z podłogówką na przekaźnikach: 4,1 zamiast 7,5 % i 13,1 zamiast 24,2 %. Trzecie ziarno
  dało tylko 0,1 punktu, a najzimniejszym strefom było w nim gorzej. Przy -8 °C zysku nie było, a z TPI prawie
  żaden (0,1 punktu). Obecna reguła nie ma takiego własnego czekania: potrzebuje opóźnienia załączenia VT
  ustawionego na czas najwolniejszego zaworu, więc te liczby nie są powodem, by ustawić je na 0. Seria:
  `2026-12-28-above-setpoint`.

### 3.7 Próby: brakująca temperatura czy prośba regulatora

Za zimno o 0,1 °C, średnio i najzimniejsza; starty; gaz. Seria: `2026-12-28-above-setpoint`.

| Regulator, na zewnątrz | Wzywa strefa, której brakuje 0,2 °C | Wzywają zsumowane prośby regulatorów | Próg VT |
|---|---|---|---|
| SmartPI, 7 °C | 9,7 i 23,0 %; 31,6; 40,0 | 7,1 i 19,3 %; 36,0; 40,4 | 7,1 i 17,7 %; 35,9; 40,4 |
| SmartPI, -8 °C | 10,6 i 21,2 %; 37,0; 90,3 | 5,8 i 17,7 %; 53,7; 91,2 | 6,2 i 19,8 %; 52,8; 91,2 |
| TPI, 7 °C | 3,1 i 9,0 %; 17,8; 47,0 | 0,5 i 1,5 %; 26,8; 47,4 | 1,4 i 7,9 %; 26,2; 47,4 |
| TPI, 0 °C | 5,9 i 14,2 %; 21,8; 76,8 | 1,6 i 2,8 %; 41,1; 78,0 | 2,3 i 4,7 %; 41,5; 78,0 |
| TPI, -8 °C | 9,4 i 24,9 %; 26,0; 110,5 | 3,4 i 7,1 %; 41,8; 111,7 | 3,8 i 7,9 %; 41,2; 111,6 |

- **Prośby a brakująca temperatura:** dom jest cieplejszy (ze SmartPI przy 7 °C w granicach przypadku),
  startów jest od 4 do 19 więcej, a gazu około 1 % więcej. Większość tego gazu idzie na starty i gorącą wodę w
  kotle, a nie na pokoje.
- **Prośby a próg VT:** ciepło, starty i gaz prawie takie same. Kocioł jest wzywany przy zamkniętych
  wszystkich zaworach przez 1 do 2 minut na dobę, a z progiem VT przez 8 do 55.

### 3.8 Dwa mechanizmy wołania

Pierwsza seria sprawdzała regułę, zanim powstała, druga kod samej wtyczki. Każda strefa woła według temperatury
(ile brakuje jej do nastawy) albo według prośby swojego regulatora, a liczą się tylko otwarte strefy. **Według
temperatury jest tak samo jak teraz. Dwie rzeczy były wtedy inne:** według prośby strefa o przeciętnej mocy
uruchamiała kocioł sama od 15 % swojej mocy, bez względu na próg VT, a w domu mieszanym strefy obu mechanizmów
dodawały się do siebie. Wtyczka nie ma już ani jednego, ani drugiego: zobacz 3.9 i 3.10. Obecną regułę opisuje
[przewodnik użytkownika](../user-guide/user-guide.md#41-kiedy-wtyczka-wzywa-kocioł). Według temperatury
sprawdzono z progiem 0,1, 0,15 i 0,2 °C, według prośby ze startem od 15 % i końcem przy 5 %, a mieszane z co
drugą strefą według prośby i resztą według temperatury przy 0,1 °C. Opóźnienie załączenia VT wynosiło 3 minuty,
a w przebiegach z własnym progiem VT 2 minuty.

Za zimno o 0,1 °C, średnio i najzimniejsza; starty; gaz. Seria: `2026-12-28-two-ways`.

| Co wzywa kocioł | SmartPI, 7 °C | SmartPI, -8 °C | TPI, 7 °C | TPI, 0 °C | TPI, -8 °C |
|---|---|---|---|---|---|
| próg VT | 6,2 i 15,9 %; 36,7; 39,9 | 6,2 i 19,8 %; 52,8; 91,2 | 1,4 i 7,9 %; 26,2; 47,4 | 2,3 i 4,7 %; 41,5; 78,0 | 3,8 i 7,9 %; 41,2; 111,6 |
| według temperatury, 0,1 °C | 7,1 i 21,1 %; 31,7; 39,4 | 10,3 i 22,6 %; 39,5; 90,4 | 2,0 i 7,1 %; 17,9; 47,1 | 5,6 i 13,6 %; 21,7; 76,7 | 11,7 i 25,9 %; 26,1; 110,3 |
| według temperatury, 0,15 °C | 8,2 i 20,7 %; 30,2; 39,4 | 12,9 i 23,8 %; 40,5; 90,5 | 3,4 i 10,0 %; 17,2; 47,2 | 6,9 i 16,5 %; 20,8; 76,5 | 13,5 i 28,0 %; 25,9; 110,3 |
| według temperatury, 0,2 °C | 10,3 i 26,1 %; 30,0; 39,3 | 13,6 i 24,0 %; 38,1; 90,4 | 4,0 i 12,7 %; 16,5; 47,0 | 7,7 i 17,3 %; 20,4; 76,4 | 14,6 i 28,4 %; 25,8; 110,3 |
| według prośby, 15 % | 6,4 i 15,8 %; 35,8; 39,8 | 6,1 i 19,4 %; 53,2; 91,2 | 1,9 i 7,4 %; 26,1; 47,3 | 2,0 i 3,3 %; 39,8; 77,9 | 3,5 i 7,0 %; 41,0; 111,6 |
| mieszane | 7,8 i 18,0 %; 33,4; 39,5 | 8,7 i 24,0 %; 48,5; 90,9 | 1,8 i 6,4 %; 23,1; 47,3 | 3,2 i 6,8 %; 32,0; 77,5 | 4,1 i 7,8 %; 37,6; 111,4 |

- **Według temperatury przy 0,1 °C:** kocioł ruszał od 5 do 20 razy na dobę rzadziej niż z progiem VT i zużywał
  od 0,3 do 1,3 kWh gazu na dobę mniej. Ceną jest ciepło: średnio strefie brakowało go przez czas dłuższy o 0,6
  do 8 punktów, najwięcej w mróz z TPI.
- **Wyższy próg** (0,15 lub 0,2 °C) oszczędza już niewiele startów, a pokoje są chłodniejsze. Próg obecnej
  reguły to 0,1 °C.
- **Według prośby** ciepło, starty i gaz były prawie takie same jak z progiem VT.
- **Mieszane** ma starty pośrednie między jednym a drugim. W cieple nigdy nie było gorsze od słabszego z nich o więcej niż około 1,5 punktu.
- **Dla domu i kotła:** według temperatury kocioł rzadziej rusza na krótko, a pokoje są trochę
  chłodniejsze, głównie w mróz; według prośby dom zachowuje się podobnie jak z progiem VT. Wybór robi
  się dla każdej strefy.

**Kod samej wtyczki.** Te same przypadki jeszcze raz, z gotową wtyczką zamiast próbnej reguły, z
wartościami domyślnymi z tamtego dnia: według temperatury 0,1 °C, według prośby 15 %. Seria: `2026-12-28-gate`.

| Co wzywa kocioł | SmartPI, 7 °C | SmartPI, -8 °C | TPI, 7 °C | TPI, 0 °C | TPI, -8 °C |
|---|---|---|---|---|---|
| według temperatury | 7,4 i 20,8 %; 31,9; 39,4 | 9,8 i 21,9 %; 40,1; 90,5 | 1,9 i 6,8 %; 17,8; 47,1 | 5,6 i 14,0 %; 22,0; 76,8 | 11,8 i 26,0 %; 25,9; 110,3 |
| według prośby | 6,3 i 15,3 %; 35,1; 39,8 | 5,5 i 18,4 %; 52,9; 91,2 | 1,9 i 7,5 %; 25,7; 47,3 | 1,9 i 3,3 %; 40,0; 77,9 | 3,5 i 7,0 %; 41,0; 111,6 |
| mieszane | 7,8 i 18,1 %; 34,0; 39,5 | 8,3 i 24,4 %; 48,6; 90,9 | 1,8 i 6,3 %; 23,2; 47,3 | 3,1 i 6,6 %; 32,1; 77,6 | 4,1 i 7,8 %; 37,3; 111,4 |

- **Średnie powtarzają wyniki prób.** Wyraźnie od prób odbiegły tylko dwa domy, oba z podłogówką: w
  najzimniejszej strefie z SmartPI nawet o 11 punktów, w górę lub w dół, a z TPI najwyżej o 2,4. Wtyczka przy
  swoim starcie raz mówi „nie grzać” i od tej chwili przebiegi się rozchodzą. Gdy tę jedną odpowiedź wstawiono
  do próbnej reguły, obie dały te same liczby.
- **Nie zdarzyło się nic, co nie może się zdarzyć,** w 333 przebiegach, w tym 186 w nietypowych domach: same
  przekaźniki, jedna strefa, dwadzieścia stref, milczące termometry, strefy, które nie mogą wołać same,
  opóźnienie VT od 0 do 10 minut. Kocioł nigdy nie ruszył przy wszystkich zaworach zamkniętych ani na zaworze,
  który nie był otwarty przez całe opóźnienie VT (poza przerwami przekaźnika). Żadne wezwanie nie zaczęło się
  bez strefy, która potrzebuje ciepła, i żadne nie trwało, gdy ostatnia jego strefa miała już dość.
- **Wezwanie może trwać całą dobę.** Przy -8 °C w tych samych dwóch domach trwało według temperatury do
  22 godzin na dobę, a według prośby około 23; tu w części przebiegów nie przerwało się przez cały
  tydzień. Kocioł wyłącza się wtedy i włącza sam, według temperatury swojej wody.
- **W domach z samymi przekaźnikami kocioł stoi w ich przerwach** (cykle 5, 10 i 30 minut): przez 2,3 godziny
  na dobę według temperatury i 5,4 według prośby. Krócej niż 10 minut palił 29 i 60 razy na
  dobę.

### 3.9 Według mocy, wobec progu mocy VT

Mechanizm według mocy z trzeciej bety: strefa prosiła o swoją moc razy prośbę regulatora, w watach, a kocioł ruszał, gdy
otwarte strefy prosiły razem o tyle, ile wynosi próg mocy VT. To domy i dni z 3.8 z kodem decyzji samej wtyczki,
każda strefa według mocy, obok własnej reguły VT. Każdy dom miał dwa progi: 2,8 % mocy wszystkich swoich stref
(od 48 do 398 W) i 350 W (od 2,5 do 20 % tej mocy). Opóźnienie załączenia VT wynosiło 3 minuty, a przy regule VT
z progiem 2,8 % 2 minuty. Seria: `2026-12-29-watts`. Te przebiegi, i te z 3.10, zrobiono z ówczesnymi
końcami (strefa liczyła się od 7 % swojej mocy i kończyła poniżej 5 %); obecnej reguły nie symulowano.

Za zimno o 0,1 °C, średnio i najzimniejsza; starty; gaz.

| Co wzywa kocioł | SmartPI, 7 °C | SmartPI, -8 °C | TPI, 7 °C | TPI, 0 °C | TPI, -8 °C |
|---|---|---|---|---|---|
| reguła VT, 2,8 % | 6,2 i 15,9 %; 36,7; 39,9 | 6,2 i 19,8 %; 52,8; 91,2 | 1,4 i 7,9 %; 26,2; 47,4 | 2,3 i 4,7 %; 41,5; 78,0 | 3,8 i 7,9 %; 41,2; 111,6 |
| według mocy, 2,8 % | 5,7 i 15,2 %; 35,5; 39,8 | 6,0 i 18,5 %; 52,2; 91,2 | 1,3 i 7,3 %; 24,7; 47,3 | 2,1 i 3,7 %; 39,5; 77,9 | 3,6 i 7,1 %; 41,0; 111,6 |
| reguła VT, 350 W | 14,4 i 38,1 %; 29,4; 39,1 | 11,1 i 31,9 %; 48,2; 90,8 | 3,9 i 12,7 %; 21,6; 47,0 | 5,7 i 14,5 %; 34,8; 77,6 | 6,0 i 12,4 %; 36,2; 111,4 |
| według mocy, 350 W | 13,4 i 29,8 %; 30,8; 39,2 | 7,5 i 21,4 %; 49,3; 91,0 | 3,9 i 13,4 %; 21,9; 47,3 | 4,1 i 10,5 %; 33,4; 77,5 | 4,0 i 7,2 %; 39,0; 111,5 |
| to samo, najmniejsza strefa także sama, od 30 % swojej mocy | 10,6 i 25,0 %; 32,0; 39,4 | 7,0 i 20,7 %; 49,7; 91,0 | 2,8 i 9,9 %; 22,4; 47,2 | 3,1 i 6,2 %; 34,1; 77,6 | 3,5 i 7,1 %; 39,5; 111,5 |

- **Najwięcej zależy od wysokości progu.** Przy 2,8 % mocy w pokojach było tak samo ciepło jak z regułą VT. Przy 350 W kocioł ruszał od 2 do 6 razy na dobę rzadziej, ale przy łagodnej
  pogodzie w pokojach było chłodniej. Najgorzej wypadł najmniejszy dom, w którym 350 W to 20 % mocy: w jego
  najzimniejszej strefie było za zimno przez 31 do 73 % czasu (SmartPI, 7 °C, trzy ziarna).
- **Przy tym samym progu w pokojach było tak samo ciepło jak z regułą VT albo cieplej.** Przy 350 W najzimniejszej
  strefie brakowało ciepła przez czas krótszy o 4 do 11 punktów w czterech kolumnach z pięciu, a w piątej tak
  samo długo. W dodatkowych przebiegach przy 700 W, poza tabelą, było to 13 do 24 punktów mniej, za 2 do 7
  startów na dobę więcej (bez prób ze SmartPI przy -8 °C).
- **Przy samych zaworach grzejnikowych wezwania są dłuższe i jest ich mniej,** bo każda strefa grzała wtedy do swojego końca, a wezwanie nie kończyło się,
  gdy suma spadła poniżej progu. Palnik rusza mniej więcej tak samo często: w długim wezwaniu kocioł sam ustala
  sobie rytm.
- **Wszystkie zawory zamknięte:** reguła VT wzywała wtedy kocioł jeszcze nawet przez 0,9 godziny na dobę, wtyczka
  najwyżej przez 0,03 (średnie z kolumn).
- **Własne waty najmniejszej strefy** („Sama od”) pomagają przy łagodnej pogodzie, za około jeden start na dobę więcej.
- **Gaz** różnił się najwyżej o 2 %, a mniej szło go tam, gdzie w pokojach było chłodniej. Żadnej oszczędności
  to nie pokazuje.
- **Co zostaje zimne,** tak samo jak z samą regułą VT (-8 °C, TPI): przy progu wyższym niż moc wszystkich stref
  albo bez progu nic nie uruchamiało kotła i dom stygł. Pokój o mocy 257 W, grzany jako jedyny przy progu 350 W,
  wystygł w trzy dni do 14 °C. Z „Sama od” równym 30 % jego mocy w pokojach zostawało 21 °C.
- **Nie zdarzyło się nic, co nie może się zdarzyć,** w 718 przebiegach, w tym 260 z nietypowymi domami i progami:
  wyłączonym, nie do odczytania, zmiennym, bardzo niskim, nieosiągalnym. Poza punktami z 3.8 sprawdzono też, że
  żadne wezwanie nie zaczyna się poniżej progu i że zaczyna się każde, gdy otwarte strefy go osiągną.

### 3.10 Oba mechanizmy w jednym domu

Obu mechanizmów nigdy się nie dodaje: kocioł rusza, gdy wystarczą strefy według temperatury albo strefy według
mocy. Porównano to z regułą, która je dodaje. Według temperatury wołała największa strefa, najmniejsza albo co
druga, reszta według mocy, z progiem od 48 do 398 W, 350 W i 1500 W. Dni i domy są te same co w 3.8. Seria:
`2026-12-29-watts-only`.

- **Ceną jest odrobina ciepła.** Gdy według temperatury wołała najmniejsza strefa albo co druga, w najzimniejszej
  strefie było za zimno o 0,4 i 0,8 punktu dłużej z TPI, a o 1 i 2 punkty dłużej ze SmartPI. Strefa, której brakuje
  prawie tyle, ile wynosi próg, czeka, aż wystarczy jej własny mechanizm, zwykle od 3 do 25 minut. Starty i gaz
  były takie same.
- **Gdy według temperatury wołała największa strefa, nic się nie zmieniło:** jej automatyczny próg jest tak niski,
  że woła sama przy pierwszym kroku termometru.
- **Wysoki własny próg dużej strefy może zostawić małą w chłodzie.** W domu z dwoma pokojami duży wołał według
  temperatury dopiero przy 0,5 °C, a mały, o mocy 515 W, według mocy z progiem 350 W. W małym było o 0,5 °C za zimno
  przez 22 % czasu zamiast 7: nawet przez 3 godziny każdemu brakowało niewiele do startu i nikt nie wołał. Podaj
  takiej małej strefie „Sama od” albo daj dużej niższy próg.
- **Dom z jednym mechanizmem** dał w każdym przebiegu te same liczby co wcześniej.
- **Nie zdarzyło się nic, co nie może się zdarzyć,** w 695 przebiegach: żaden start jednego mechanizmu z pomocą
  drugiego, żaden bez dostatecznej prośby i żaden przy wszystkich zaworach zamkniętych.

## 4. Czego symulator nie powie

- **Ile gazu naprawdę się oszczędzi.** Woda płynie zawsze z temperaturą 60 °C, a sprawność kotła się nie
  zmienia: nie ma zysku z kondensacji ani krzywej grzewczej.
- **Rury i własne przerwy kotła.** Zawór otwarty jako jedyny dostaje cały swój przepływ, a najkrótszej przerwy
  kotła zwykle nie ma w obliczeniach. Prawdziwy kocioł rusza więc pewnie rzadziej.
- **Życie w domu i długie uczenie się.** Każdy dzień ma tych samych ludzi, to samo słońce i wietrzenie, a okna
  nikt nie otwiera niespodziewanie. SmartPI uczyło się najwyżej dwa tygodnie.
- **Siłowniki termiczne** zamykają się tak wolno, jak się otwierają. To założenie, a nie pomiar.

## 5. Wypróbowane i odrzucone

| Co | Dlaczego | Seria |
|---|---|---|
| Trzymanie wezwania, gdy potrzeba przechodzi ze strefy na strefę | nic przy cyklu przekaźników 30 minut (72,5 startu zamiast 73,9); pomogło tylko przy 10 do 15 minut, a takiego cyklu lepiej unikać | `2026-12-25-p8-sim` |
| Trzymanie wezwania w każdej przerwie przekaźnika | kocioł był wzywany przy zamkniętych zaworach nawet przez 324 minuty na dobę | `2026-12-25-p8-sim` |
| Trzymanie głosu przekaźnika w dłuższych przerwach, cykl 5 minut (wcześniejsza beta) | 53 starty zamiast 33 i wcale nie cieplej | `2026-12-27-relay-hold` |
| Najmniejsza liczba otwartych grzejników przed startem | bez zysku | `2026-12-27-combos` |
| Koniec wezwania, gdy otwarta jest mniej niż jedna cała strefa (wcześniejsza beta) | podłogówka za zimna o 10,5 punktu dłużej | `2026-12-27-combos` |
| Późniejsze wezwanie dla strefy, która jest zimna sama (0,3 °C, 15 minut) | około jednego startu na dobę mniej, gazu tyle samo, zimniej | `2026-12-27-combos` |
| Zbieranie próśb przez pewien czas przed startem | od 2 do 4 startów na dobę mniej, wcale nie cieplej | `2026-12-28-above-setpoint` |
| Niższy koniec dla sumy próśb | **przypadek:** dwa ziarna dały 1,3 i 1,2 punktu mniej zimna, nowe 0,7 więcej | `2026-12-28-above-setpoint` |
| Wcześniejszy koniec wezwania, gdy zostały tylko małe strefy, które dołączyły | najwyżej pół startu na dobę mniej, w najzimniejszym pokoju do 2 punktów zimniej | `2026-12-28-two-ways` |
| Pracę kotła podtrzymują tylko zawory stref, które wołały | przy podłogówce i grzejnikach na przekaźnikach kocioł stawał w każdej przerwie: najzimniejsza strefa za zimna o 0,1 °C przez 27,9 zamiast 20,1 % czasu (SmartPI, 7 °C) | `2026-12-28-two-ways` |

# Poistenie {#insurance}

!!! note "Strojový preklad"
    Táto stránka bola strojovo preložená z angličtiny a zatiaľ nebola skontrolovaná. Ak je niečo nejasné, platí anglická verzia (jazyk prepnete hore).

Modul poistenia eviduje, ktoré poistenia má každá parcela prostredníctvom
spolku -- úrazové poistenie, poistenie majetku alebo čokoľvek iné, čo spolok
ponúka -- a účtuje ich **vopred** s ročnou faktúrou. Poistenia a ich balíky
si zakladáte sami. Zmluva parcely platí rok čo rok, kým ju nezmeníte alebo
neukončíte.

!!! info "Kto to môže používať"
    Členovia výboru a administrátori majú vždy plný prístup. Ostatní
    používatelia potrebujú skupinu, ktorá udeľuje oprávnenia pre
    **Poistenie** (pozri [Skupiny](../administration/groups.md)):

    - **Čítanie** -- vidieť všetky stránky modulu a sťahovať export CSV.
    - **Zápis** -- meniť poistenia, balíky, ceny a zmluvy.
    - **Mazanie** -- mazať poistenia, balíky, ceny a chybne zadané
      zmluvy.

    Modul sa zapína prepínačom **Správa poistení** v časti
    [Zapínanie a vypínanie modulov](../administration/modules.md).
    Predvolene je zapnutý.

Modul nájdete v navigácii pod **Poistenie** s položkami **Prehľad**,
**Parcely**, **Konfigurácia** a **Hodnotenie**.

## Ako to funguje {#how-it-works}

1. V časti [Konfigurácia](#configuration) pridáte poistenia, ich balíky a
   ceny.
2. Na [stránke poistenia parcely](#parcel-insurance-page) pridáte zmluvu:
   balík a začiatok. Všeobecná dávka žiadne zmluvy nepotrebuje.
3. Ročné [vyúčtovanie](finances/invoice-runs.md) účtuje poistenie na
   **nasledujúci** rok.

**Platené vopred.** Vyúčtovanie za rok 2026 účtuje vodu, elektrinu a pracovné
hodiny roku 2026, ale poistenie na rok **2027**. Ak prvá zmluva parcely začne
počas roka, napr. v máji 2027, pridá sa tento rok v plnej cene do ďalšej
ročnej faktúry.

**Zmeny len k 1. januáru.** Začatý rok je zaplatený, iný balík alebo žiadne
poistenie preto platí vždy od 1. januára.

**Noví nájomcovia.** Zmluva patrí k parcele a pri zmene nájomcu platí ďalej;
doterajší nájomca zaplatil celý rok. Parcela je potom označená
**Skontrolovať**, kým zmluvu neopravíte alebo nepotvrdíte.

### Ako sa počítajú náklady {#how-the-cost-is-calculated}

Pre každý balík zvolíte **Výpočet ceny**:

| Výpočet ceny | Čo parcela platí |
|---|---|
| **Pevná suma za parcelu** | Cenu, raz za každú parcelu s týmto balíkom. |
| **Pevná suma za osobu** | Cenu za každú osobu zaškrtnutú ako poistenú. |
| **Za domácnosť a ďalšie osoby** | Cenu raz, ak je zaškrtnutá aspoň jedna osoba z domácnosti, a k tomu cenu z poľa **Cena za ďalšiu osobu** za každú zaškrtnutú osobu mimo domácnosti. |
| **Všeobecná dávka (rozdelená rovnomerne medzi všetky parcely)** | Rovnaký podiel z celkovej sumy, ktorú zadáte. Platia ho všetky prenajaté parcely, bez zmlúv. |

**Príklad:** poistený je pár na rovnakej adrese a spolunájomca, ktorý býva
inde. Pri 20,00 za osobu zaplatia 3 × 20,00 = **60,00**. Pri 20,00 za
domácnosť a 8,00 za ďalšiu osobu zaplatia 20,00 + 1 × 8,00 = **28,00**.

**Všeobecná dávka:** použite ju, ak má spolok jednu poistku pre všetkých.
Pri celkovej sume 500,00 a 100 prenajatých parcelách platí každá 5,00.
Zadajte ju skôr, než vytvoríte ročné faktúry: účtuje sa raz za rok, s prvým
vyúčtovaním, ktoré uzavriete.

Osoba, ktorá parcelu alebo spolok opustila, sa od nasledujúceho roka
nepočíta.

### Kto sa počíta do domácnosti {#who-counts-as-the-household}

Parcella sa pozrie na súčasných nájomcov parcely -- ľudí, ktorých nájom
je aktuálny a ktorých členstvo neskončilo ani nebolo zmazané -- a
porovná ich adresy (ulica, PSČ a mesto; veľké písmená a medzery navyše
nezáležia).

- Najväčšia skupina nájomcov so spoločnou adresou je **domácnosť**. Ak
  sú dve skupiny rovnako veľké, vyhráva prvá nájdená.
- Všetci ostatní sú uvedení ako **ostatní členovia parcely**, ktorí sa
  môžu dodatočne poistiť za cenu za ďalšiu osobu.
- Nájomca bez uloženej adresy nikdy netvorí domácnosť s nikým, ani s
  iným nájomcom, ktorý tiež nemá adresu.
- Parcela s jediným nájomcom: táto osoba je domácnosť, s adresou aj
  bez nej.

!!! tip "Udržujte adresy jednotné"
    „Hlavná 5“ a „Hlavná ul. 5“ sú pre Parcellu rôzne adresy. Ak sa pár
    zobrazí ako domácnosť plus „ostatný člen parcely“, skontrolujte
    pravopis v oboch záznamoch členov.

Pri novej zmluve je domácnosť zaškrtnutá ako poistená. Od tej chvíle platia
zaškrtnutia, nie adresy: osoba, ktorá pribudne neskôr, nie je poistená, kým
ju nezaškrtnete.

## Prehľad {#overview}

![Prehľad](../assets/screenshots/insurance/overview.png)

| Pole / tlačidlo | Čo robí |
|---|---|
| Výber roka (vpravo hore) | Prepne všetky údaje na iný rok. Najprv ukazuje najnovší rok s cenami, nikdy však minulý. |
| Upozornenie na nových nájomcov | Koľko parciel je označených **Skontrolovať**. **Zobraziť** otvorí [zoznam parciel](#parcels) len s nimi. |
| Upozornenie na ceny | Koľko zmlúv nemá cenu pre daný ani skorší rok. Neúčtujú sa. |
| Jedna dlaždica na poistenie | Počet poistených parciel a súčet ich nákladov vrátane všeobecnej dávky. Parcela, kde sú poistené len ďalšie osoby, sa nepočíta ako poistená. |
| **Konfigurácia**, **Spravovať parcely**, **Výročná správa** | Otvoria stránky opísané nižšie. |

## Parcely {#parcels}

![Parcely](../assets/screenshots/insurance/parcels-list.png)

**Poistenie → Parcely** uvádza všetky aktívne parcely s ich zmluvami a
nákladmi za jeden rok. Uvedené sú aj ukončené parcely, označené **ukončená**,
pretože ukončenie nájmu samo osebe nezruší poistnú zmluvu.

| Pole / stĺpec | Čo robí |
|---|---|
| Rok | Zobrazený rok. |
| Filter poistenia | Všetky parcely, parcely s určitým poistením alebo bez neho, alebo s určitým balíkom. |
| **Len na kontrolu** | Len parcely označené **Skontrolovať**. |
| **Parcela** | Číslo parcely s odkazom na jej stránku poistenia. Kliknutím na hlavičku zoradíte. |
| Jeden stĺpec na poistenie | Balík. „(+1)“ je počet ďalších osôb. Výstražná značka znamená, že balík ešte nemá cenu. |
| **Celkové náklady** | Celkové náklady parcely za rok. Kliknutím na hlavičku zoradíte. |
| **Súčet** | Poistené parcely podľa poistenia a celkové náklady uvedených parciel. |

## Stránka poistenia parcely {#parcel-insurance-page}

![Stránka poistenia parcely](../assets/screenshots/insurance/detail.png)

Jedna karta na poistenie so zmluvami parcely, najnovšia prvá.
**Predchádzajúci** a **Ďalší** prechádzajú parcely v poradí ich čísel
(++ctrl+left++ a ++ctrl+right++).

**Pridanie zmluvy:** zvoľte **Balík** a **Začiatok**, zaškrtnite poistené
osoby, ak cena závisí od osôb, a kliknite na **Pridať zmluvu**.

| Pole / tlačidlo | Čo robí |
|---|---|
| **Opraviť alebo potvrdiť** | Zmení balík, začiatok alebo poistené osoby súčasnej zmluvy a odstráni označenie **Skontrolovať**. Keď je zmluva na uzavretej faktúre, možno meniť len osoby. |
| **Zmeniť alebo ukončiť** | Iný balík alebo **Bez poistenia (ukončiť zmluvu)** od 1. januára zadaného roka. Poistené osoby sa prevezmú. |
| **Vziať ukončenie späť** | Ukončená zmluva platí ďalej. |
| **Vymazať (chybné zadanie)** | Odstráni zmluvu, ktorá nikdy nebola účtovaná. Ak nahradila inú, platí tá predchádzajúca ďalej. |
| **Celkom {year}** | Náklady parcely za rok, za všetky poistenia. |

## Konfigurácia {#configuration}

![Konfigurácia](../assets/screenshots/insurance/configuration.png)

Pridajte poistenie tlačidlom **Pridať poistenie** a potom jeho balíky
tlačidlom **Pridať balík**. Tlačidlo s fajkou v riadku uloží jeho zmeny.

| Pole / tlačidlo | Čo robí |
|---|---|
| Výber roka (vpravo hore) | Rok, od ktorého zadané ceny platia. |
| **Balík** | Názov balíka. |
| **Výpočet ceny** | Ako sa cena účtuje. Pozri [Ako sa počítajú náklady](#how-the-cost-is-calculated). |
| **Cena od {year}** | Koľko balík stojí ročne: za parcelu, osobu alebo domácnosť, alebo celková suma všeobecnej dávky. Ak cena pochádza zo skoršieho roka, je tento rok uvedený pod ňou. |
| **Cena za ďalšiu osobu** | Len pri voľbe **Za domácnosť a ďalšie osoby**. |
| **Poradie zoradenia** | Najnižšie číslo prvé, potom podľa názvu. |
| Tlačidlo so šípkou | Odstráni cenu pre tento rok, takže opäť platí skoršia. |
| Tlačidlo s košom | Vymaže balík alebo poistenie. Nejde to, kým naň majú parcely zmluvy, aj minulé, alebo keď už bola všeobecná dávka účtovaná. |

!!! tip "Ceny pre nový rok"
    Ak poisťovňa zmení ceny, vyberte nový rok a zadajte ich skôr, než
    vytvoríte ročné faktúry. Ak sa nič nemení, nemusíte robiť nič: posledná
    cena platí ďalej.

## Výročná správa {#annual-report}

![Výročná správa](../assets/screenshots/insurance/evaluation.png)

**Poistenie → Hodnotenie** uvádza všetky zmluvy roka s ich nákladmi a
všeobecné dávky s celkovou sumou. Porovnáte tu súčty s vyúčtovaním poisťovne.
Filtrovať môžete podľa roka, poistenia a balíka a podľa toho, či sú poistené
ďalšie osoby. **Poistené parcely** počítajú každú parcelu raz, bez ohľadu na
počet zmlúv.

**CSV export** stiahne zoznam tak, ako je práve vyfiltrovaný, ako súbor
oddelený bodkočiarkami s desatinnou čiarkou.

## Súvisiace {#related}

- [Parcely](parcels.md) -- nájmy a ukončenie, ktoré rozhodujú, kto sa
  objaví na stránke poistenia parcely
- [Členovia](members.md) -- adresy používané na zistenie domácnosti
- [Vyúčtovania](finances/invoice-runs.md) -- fakturácia poistenia s
  ročnou faktúrou
- [Skupiny](../administration/groups.md) -- prístup pokladníka k tomuto
  modulu

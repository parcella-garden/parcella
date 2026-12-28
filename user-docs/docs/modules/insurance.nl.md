# Verzekering {#insurance}

!!! note "Machinevertaling"
    Deze pagina is machinaal vertaald uit het Engels en nog niet nagekeken. Als iets onduidelijk is, geldt de Engelse versie (taal wisselt u bovenaan).

De verzekeringsmodule houdt bij welke verzekeringen elk perceel via de
vereniging heeft -- ongevallenverzekering, opstalverzekering of wat uw
vereniging verder aanbiedt -- en factureert ze **vooruit** met de
jaarfactuur. De verzekeringen en hun pakketten maakt u zelf aan. Het contract
van een perceel loopt elk jaar door, tot u het wijzigt of beëindigt.

!!! info "Wie kan dit gebruiken"
    Bestuursleden en beheerders hebben altijd volledige toegang. Andere
    gebruikers hebben een groep nodig die rechten op **Verzekering**
    geeft (zie [Groepen](../administration/groups.md)):

    - **Lezen** -- alle pagina's van de module zien en de CSV-export
      downloaden.
    - **Schrijven** -- verzekeringen, pakketten, prijzen en contracten
      wijzigen.
    - **Verwijderen** -- verzekeringen, pakketten, prijzen en verkeerd
      ingevoerde contracten verwijderen.

    De module wordt ingeschakeld met **Verzekeringsbeheer** onder
    [Modules in- en uitschakelen](../administration/modules.md). Ze staat
    standaard aan.

U vindt de module in de navigatie onder **Verzekering**, met de items
**Overzicht**, **Perceel**, **Configuratie** en **Evaluatie**.

## Hoe het werkt {#how-it-works}

1. Onder [Configuratie](#configuration) voegt u uw verzekeringen toe, met hun
   pakketten en prijzen.
2. Op de [verzekeringspagina van een perceel](#parcel-insurance-page) voegt u
   een contract toe: een pakket en een begindatum. Een algemene omslag heeft
   geen contracten nodig.
3. De jaarlijkse [factuurronde](finances/invoice-runs.md) factureert de
   verzekering voor het **volgende** jaar.

**Vooruit betaald.** De factuurronde voor 2026 factureert water, stroom en
werkuren van 2026, maar de verzekering voor **2027**. Begint het eerste
contract van een perceel in de loop van een jaar, bijv. in mei 2027, dan komt
dat jaar tegen de volle prijs op de volgende jaarfactuur.

**Wijzigen alleen per 1 januari.** Een begonnen jaar is betaald. Een ander
pakket, of geen verzekering meer, geldt daarom altijd vanaf 1 januari.

**Nieuwe huurders.** Een contract hoort bij het perceel en loopt door als de
huurders wisselen; de vorige huurder heeft het hele jaar betaald. Het perceel
is dan gemarkeerd met **Controleren**, tot u het contract corrigeert of
bevestigt.

### Hoe de kosten worden berekend {#how-the-cost-is-calculated}

Per pakket kiest u de **Prijsberekening**:

| Prijsberekening | Wat een perceel betaalt |
|---|---|
| **Vast bedrag per perceel** | De prijs, één keer per perceel met dit pakket. |
| **Vast bedrag per persoon** | De prijs voor elke persoon die als gedekt is aangevinkt. |
| **Per huishouden, plus extra personen** | De prijs één keer, als minstens één persoon van het huishouden als gedekt is aangevinkt, plus de **Prijs per extra persoon** voor elke aangevinkte persoon buiten het huishouden. |
| **Algemene omslag (gelijk verdeeld over alle percelen)** | Een gelijk deel van het totaal dat u invult. Alle verhuurde percelen betalen mee, zonder contracten. |

**Voorbeeld:** een stel op hetzelfde adres en een medehuurder die elders
woont, zijn gedekt. Bij 20,00 per persoon betalen ze 3 × 20,00 = **60,00**.
Bij 20,00 per huishouden en 8,00 per extra persoon betalen ze
20,00 + 1 × 8,00 = **28,00**.

**Algemene omslag:** gebruik deze als de vereniging één polis voor iedereen
heeft. Bij een totaal van 500,00 en 100 verhuurde percelen betaalt elk
perceel 5,00. Vul de omslag in voordat u de jaarfacturen maakt: ze wordt één
keer per jaar gefactureerd, met de eerste ronde die u definitief maakt.

Wie het perceel of de vereniging heeft verlaten, telt vanaf het volgende jaar
niet meer mee.

### Wie als huishouden telt {#who-counts-as-the-household}

Parcella kijkt naar de huidige huurders van het perceel -- mensen van wie
de huur actueel is en van wie het lidmaatschap niet is beëindigd of
verwijderd -- en vergelijkt hun adressen (straat, postcode en plaats;
hoofdletters en extra spaties maken niet uit).

- De grootste groep huurders die hetzelfde adres delen, is het
  **huishouden**. Zijn twee groepen even groot, dan wint de eerst
  gevonden.
- Alle anderen staan als **ander perceellid** dat tegen de prijs per extra persoon
  kan worden meeverzekerd.
- Een huurder zonder adres vormt nooit een huishouden met iemand, ook
  niet met een andere huurder zonder adres.
- Een perceel met maar één huurder: die persoon is het huishouden, met
  of zonder adres.

!!! tip "Houd adressen consistent"
    „Hoofdstraat 5“ en „Hoofdstr. 5“ zijn voor Parcella verschillende
    adressen. Verschijnt een stel als huishouden plus „ander perceellid“,
    controleer dan de spelling in beide ledengegevens.

Bij een nieuw contract is het huishouden als gedekt aangevinkt. Vanaf dan
tellen de vinkjes, niet de adressen: wie er later bij komt, is pas gedekt als
u die persoon aanvinkt.

## Overzicht {#overview}

![Overzicht](../assets/screenshots/insurance/overview.png)

| Veld / knop | Wat het doet |
|---|---|
| Jaarkeuze (rechtsboven) | Toont alle cijfers voor een ander jaar. Eerst ziet u het nieuwste jaar met prijzen, maar nooit een voorbij jaar. |
| Waarschuwing over nieuwe huurders | Hoeveel percelen met **Controleren** zijn gemarkeerd. **Tonen** opent de [perceellijst](#parcels) met alleen die percelen. |
| Waarschuwing over prijzen | Hoeveel contracten geen prijs voor het jaar of een eerder jaar hebben. Ze worden niet gefactureerd. |
| Eén tegel per verzekering | Aantal verzekerde percelen en de som van hun kosten, inclusief een algemene omslag. Een perceel waar alleen extra personen gedekt zijn, telt niet als verzekerd. |
| **Configuratie**, **Percelen beheren**, **Jaarverslag** | Openen de hieronder beschreven pagina's. |

## Percelen {#parcels}

![Percelen](../assets/screenshots/insurance/parcels-list.png)

**Verzekering → Perceel** toont alle actieve percelen met hun contracten en
kosten in één jaar. Beëindigde percelen staan er ook in, gemarkeerd als
**beëindigd**, omdat het einde van een huur het verzekeringscontract niet
vanzelf opzegt.

| Veld / kolom | Wat het doet |
|---|---|
| Jaar | Het getoonde jaar. |
| Verzekeringsfilter | Alle percelen, percelen met of zonder een bepaalde verzekering, of met een bepaald pakket. |
| **Alleen te controleren** | Alleen percelen met de markering **Controleren**. |
| **Perceel** | Perceelnummer, met een link naar de verzekeringspagina. Klik op de kop om te sorteren. |
| Eén kolom per verzekering | Het pakket. „(+1)“ is het aantal extra personen. Een waarschuwingsteken betekent dat het pakket nog geen prijs heeft. |
| **Totale kosten** | Het totaal van het perceel voor het jaar. Klik op de kop om te sorteren. |
| **Som** | Verzekerde percelen per verzekering en de totale kosten van de getoonde percelen. |

## Verzekeringspagina van een perceel {#parcel-insurance-page}

![Verzekeringspagina van een perceel](../assets/screenshots/insurance/detail.png)

Eén kaart per verzekering met de contracten van het perceel, het nieuwste
eerst. **Vorige** en **Volgende** bladeren in de volgorde van de
perceelnummers (++ctrl+left++ en ++ctrl+right++).

**Een contract toevoegen:** kies het **Pakket** en de **Begindatum**, vink de
gedekte personen aan als de prijs van personen afhangt, en klik op **Contract
toevoegen**.

| Veld / knop | Wat het doet |
|---|---|
| **Corrigeren of bevestigen** | Wijzigt pakket, begindatum of gedekte personen van het huidige contract en haalt de markering **Controleren** weg. Staat het contract al op een definitieve factuur, dan kunnen alleen de personen nog worden gewijzigd. |
| **Wijzigen of beëindigen** | Een ander pakket of **Geen verzekering (contract beëindigen)**, vanaf 1 januari van het ingevulde jaar. De gedekte personen worden overgenomen. |
| **Beëindiging terugdraaien** | Het beëindigde contract loopt door. |
| **Verwijderen (verkeerd ingevoerd)** | Verwijdert een contract dat nooit is gefactureerd. Als het een ander verving, loopt dat door. |
| **Totaal {year}** | De kosten van het perceel voor het jaar, voor alle verzekeringen. |

## Configuratie {#configuration}

![Configuratie](../assets/screenshots/insurance/configuration.png)

Voeg een verzekering toe met **Verzekering toevoegen** en daarna de pakketten
met **Pakket toevoegen**. De knop met het vinkje in een rij slaat de
wijzigingen daarin op.

| Veld / knop | Wat het doet |
|---|---|
| Jaarkeuze (rechtsboven) | Het jaar vanaf wanneer de ingevulde prijzen gelden. |
| **Pakket** | De naam van het pakket. |
| **Prijsberekening** | Hoe de prijs wordt berekend. Zie [Hoe de kosten worden berekend](#how-the-cost-is-calculated). |
| **Prijs vanaf {year}** | Wat het pakket per jaar kost: per perceel, persoon of huishouden, of het totaal van een algemene omslag. Komt de prijs uit een eerder jaar, dan staat dat jaar eronder. |
| **Prijs per extra persoon** | Alleen bij **Per huishouden, plus extra personen**. |
| **Sorteervolgorde** | Laagste getal eerst, daarna op naam. |
| Pijlknop | Verwijdert de prijs voor dit jaar, zodat de eerdere weer geldt. |
| Prullenbakknop | Verwijdert het pakket of de verzekering. Dat kan niet zolang percelen er contracten voor hebben, ook oude, of als een algemene omslag al is gefactureerd. |

!!! tip "Prijzen voor een nieuw jaar"
    Wijzigt de verzekeraar de prijzen, kies dan het nieuwe jaar en vul ze in
    voordat u de jaarfacturen maakt. Verandert er niets, dan hoeft u niets te
    doen: de laatste prijs blijft gelden.

## Jaarverslag {#annual-report}

![Jaarverslag](../assets/screenshots/insurance/evaluation.png)

**Verzekering → Evaluatie** toont alle contracten van een jaar met hun kosten,
en algemene omslagen met hun totaal. Vergelijk hier de totalen met de rekening
van de verzekeraar. U kunt filteren op jaar, verzekering en pakket, en met of
zonder extra personen. **Verzekerde percelen** telt elk perceel één keer,
ongeacht het aantal contracten.

**CSV-export** downloadt de lijst zoals die op dat moment gefilterd is, als
bestand met puntkomma's en een decimale komma.

## Gerelateerd {#related}

- [Percelen](parcels.md) -- huren en beëindiging, die bepalen wie op de
  verzekeringspagina van een perceel verschijnt
- [Leden](members.md) -- de adressen waarmee het huishouden wordt herkend
- [Factuurrondes](finances/invoice-runs.md) -- de verzekering met de
  jaarfactuur factureren
- [Groepen](../administration/groups.md) -- een penningmeester toegang
  tot deze module geven

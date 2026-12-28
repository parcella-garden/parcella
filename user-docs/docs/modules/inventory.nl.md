# Inventaris {#inventory}

!!! note "Machinevertaling"
    Deze pagina is machinaal vertaald uit het Engels en nog niet nagekeken. Als iets onduidelijk is, geldt de Engelse versie (taal wisselt u bovenaan).

De inventaris is het bezitsregister van de vereniging: alles wat de
vereniging bezit, en spullen die leden persoonlijk bezitten maar op
verenigingsgrond bewaren. Items worden gegroepeerd in categorieën die u zelf vastlegt, bewaard op opslaglocaties die u ook zelf
vastlegt, hebben een aankoopprijs, huidige waarde en
vervangingswaarde, en kunnen met een eenvoudig uitleen- en
retoursysteem aan leden worden uitgeleend.

!!! info "Wie kan dit gebruiken"
    Bestuursleden en beheerders hebben altijd volledige toegang. Andere
    gebruikers hebben een groep nodig die rechten op **Inventaris** geeft
    (zie [Groepen](../administration/groups.md)):

    - **Lezen** -- de lijst met items, de itempagina's en de actieve
      uitleningen zien.
    - **Schrijven** -- items aanmaken, bewerken en uitfaseren,
      categorieën en opslaglocaties beheren, items uitlenen en als geretourneerd markeren.
    - **Verwijderen** -- items, categorieën en opslaglocaties definitief
      verwijderen.

    De module wordt ingeschakeld met **Inventaris** onder
    [Modules in- en uitschakelen](../administration/modules.md). Ze staat
    standaard aan.

## Inventarislijst {#inventory-list}

![Inventarislijst](../assets/screenshots/inventory/list.png)

**Inventaris** in de navigatie toont alle items, gegroepeerd in één kaart
per categorie in alfabetische volgorde. Items zonder categorie komen als
laatste onder **Zonder categorie**. Binnen een kaart zijn de items op naam
gesorteerd.

De kaarten zijn ingeklapt: klik op de kop van een categorie om haar te openen, elke andere open kaart klapt dan dicht. Het getal naast de naam is het aantal items erin. Wordt maar één categorie getoond (bijvoorbeeld na het kiezen in het filter), dan is haar kaart al open. Rechts in elke kop staat de waarde van de categorie: huidige waarde × aantal van haar items, zonder uitgefaseerde. **Totale waarde** boven de kaarten telt alle getoonde categorieën op.

| Veld / knop | Wat het doet |
|---|---|
| **Actieve uitleningen** | Opent de [lijst van alles wat nu is uitgeleend](#active-loans). |
| **Categorieën beheren** | Opent de [categorieën](#inventory-categories). Alleen zichtbaar met schrijfrecht. |
| **Locaties beheren** | Opent de [opslaglocaties](#storage-locations). Alleen zichtbaar met schrijfrecht. |
| **Nieuw item** | Opent een leeg [itemformulier](#item-form). Alleen zichtbaar met schrijfrecht. |
| **Alle categorieën** / een categorie | Toont alleen de items van één categorie. |
| **Alle locaties** / een locatie | Toont alleen de items op één opslaglocatie. Werkt samen met het categoriefilter. |
| **Uitgefaseerde items meenemen** | Toont ook [uitgefaseerde](#retiring-and-deleting) items, grijs met een badge **Uitgefaseerd**. Standaard uit. |

| Kolom | Wat ze toont |
|---|---|
| **Naam** | Het item, gelinkt aan de pagina ervan. Badges: **Uitgefaseerd**, **Uitleenbaar**. |
| **Eigenaar** | **Eigendom van vereniging** of **Eigendom van lid**. |
| **Opslag** | De [opslaglocatie](#storage-locations). |
| **Aantal** | Bij uitleenbare items beschikbaar / in bezit (bijv. **1 / 2** als een van de twee is uitgeleend); anders het aantal in bezit. |
| **Waarde** | De huidige waarde van alle stuks samen (waarde per stuk × aantal): de ingevulde waarde, anders de berekende. Bij meer dan één stuk staat de berekening eronder. |
| Oogknop | Opent het item. |

## Itempagina {#item-page}

![Itempagina](../assets/screenshots/inventory/detail.png)

Klik op de naam van een item om de pagina ervan te openen.

### Knoppen {#buttons}

| Knop | Wat het doet |
|---|---|
| **Bewerken** | Opent het [itemformulier](#item-form). Vraagt schrijfrecht. |
| **Uitfaseren** | Markeert het item na bevestiging als niet meer in bezit of gebruik. Vraagt schrijfrecht; niet zichtbaar als het item al is uitgefaseerd. Zie [Uitfaseren en verwijderen](#retiring-and-deleting). |
| **Verwijderen** | Verwijdert het item en de volledige uitleengeschiedenis na bevestiging definitief. Vraagt verwijderrecht. |
| **Terug** | Terug naar de inventarislijst. |

Een uitgefaseerd item toont bovenaan de melding „Dit item is
uitgefaseerd -- niet meer in bezit/gebruik.“

### Overzicht {#overview}

| Veld | Wat het toont |
|---|---|
| **Categorie** | De categorie, of **Zonder categorie**. |
| **Eigenaar** | **Eigendom van vereniging**, of de naam van het lid dat het bezit. |
| **Opslaglocatie** | Waar het item wordt bewaard, of „-“. |
| **Aantal** | Bij uitleenbare items „beschikbaar / in bezit **beschikbaar**“, anders het aantal in bezit. |
| **Beschrijving**, **Notities** | Alleen getoond als ze zijn ingevuld. |

### Financiën {#financials}

| Veld | Wat het toont |
|---|---|
| **Aankoopdatum** | Wanneer het is gekocht. |
| **Aankoopprijs** | Wat het kostte. |
| **Huidige waarde** | Een door het bestuur ingevulde waarde, met „per“ en de datum waarop ze voor het laatst is gecontroleerd; is er geen ingevuld, dan de waarde die uit de [afschrijving](#depreciation) is berekend, gemarkeerd met „(berekend)“. Onder een ingevulde waarde staat ook de berekende. |
| **Vervangingswaarde** | Wat vervangen zou kosten. |
| **Gebruiksduur** | Het aantal jaren waarover het item wordt afgeschreven. Alleen getoond als die is ingevuld. |
| **Jaarlijkse afschrijving** | Aankoopprijs ÷ gebruiksduur. |
| **Afschrijving tot nu toe** | Alles wat van de aankoopdatum tot vandaag is afgeschreven. |

De laatste twee worden alleen getoond als het item een gebruiksduur, een
aankoopprijs en een aankoopdatum heeft.

Alle bedragen gelden per stuk. Bij meer dan één stuk staat naast elk bedrag het totaal voor alle stuks.

Lege velden tonen „-“.

### Uitlenen {#check-out}

Alleen getoond bij items die als uitleenbaar zijn gemarkeerd. Is er niets
beschikbaar, dan staat er **Momenteel niets beschikbaar om te lenen.**
Het formulier vraagt schrijfrecht.

| Veld / knop | Wat het doet |
|---|---|
| **Lid** | Wie het item leent. Toont huidige leden. Verplicht. |
| **Aantal** | Hoeveel stuks. Minstens 1, hoogstens het aantal dat nu beschikbaar is. Standaard 1. |
| **Datum** | De dag waarop het is geleend. Standaard vandaag. |
| **Vergoeding** | Optioneel. Alleen een getal, bijv. `5` of `2,50` -- geen valutateken of tekst. Leeg gelaten wordt de **Voorgestelde uitleenvergoeding** van het item gerekend (de hint onder het veld toont die). |
| **Notitie** | Optionele vrije tekst, bijv. „zondag terug“. |
| **Uitlenen** | Legt de uitlening vast. Het beschikbare aantal daalt overeenkomstig. |

Klopt er iets niet -- geen lid gekozen, meer stuks dan beschikbaar
(„Slechts 1 van 2 nu beschikbaar.“), een vergoeding met tekst erin, een
ongeldige datum --, dan toont de pagina de melding boven het formulier
en houdt ze vast wat u hebt getypt.

!!! note "Vergoedingen worden vastgelegd, niet gefactureerd"
    De vergoeding wordt bij de uitlening opgeslagen, zodat het bestuur
    weet wat is afgesproken. Parcella maakt er geen factuur of boeking
    voor aan.

### Uitleengeschiedenis {#loan-history}

Elke uitlening van dit item, de nieuwste eerst.

| Kolom | Wat ze toont |
|---|---|
| **Lid** | Wie het leende. |
| **Aantal** | Hoeveel stuks. |
| **Geleend** | De uitleendatum. |
| **Geretourneerd** | De retourdatum, of een badge **Openstaand** zolang het nog uit is. |
| **Vergoeding** | De gerekende vergoeding, of „-“. |
| **Markeren als geretourneerd** | Legt de retour vast met de datum van vandaag. Getoond bij openstaande uitleningen met schrijfrecht. |

## Itemformulier {#item-form}

![Nieuw item](../assets/screenshots/inventory/form-new.png)

Hetzelfde formulier wordt gebruikt voor **Nieuw item** en **Bewerken**,
met de titel **Inventarisitem**.

### Algemeen {#general}

| Veld | Wat het doet |
|---|---|
| **Naam** | Wat het item is. Verplicht. |
| **Categorie** | Een van uw [categorieën](#inventory-categories), of **Geen categorie**. |
| **Beschrijving** | Optionele langere beschrijving. |
| **Opslaglocatie** | Een van uw [opslaglocaties](#storage-locations), of **Geen locatie**. Staat los van de categorie. |

Eén item heeft één opslaglocatie. Liggen stuks van hetzelfde op verschillende
plekken -- bijvoorbeeld twee barbecues in de gereedschapsschuur en één in het
clubhuis -- voer dan per plek één item in: „Barbecue“ met aantal 2 in de
schuur en „Barbecue“ met aantal 1 in het clubhuis. Beide kunnen in dezelfde
categorie staan.

### Eigendom {#ownership}

| Veld | Wat het doet |
|---|---|
| **Eigendom van de vereniging** | De standaard. |
| **Persoonlijk eigendom van een lid** | Voor spullen die leden op verenigingsgrond bewaren maar zelf bezitten -- het waard om vast te leggen voor verzekering en aansprakelijkheid. Toont **Eigenaar (lid)**. |
| **Eigenaar (lid)** | Het lid dat het bezit. Verplicht als het item eigendom van een lid is; toont huidige leden. |

### Financiën {#financials_1}

Alle bedragen gelden per stuk; totalen worden uit het aantal berekend.

| Veld | Wat het doet |
|---|---|
| **Aankoopdatum** | Optioneel. |
| **Aankoopprijs** | Optioneel. |
| **Huidige waarde** | Optioneel. Laat leeg om de berekende waarde te gebruiken (zie hieronder); een hier ingevulde waarde gaat voor tot u het veld leegmaakt. |
| **Vervangingswaarde** | Optioneel. |
| **Waarde laatst gecontroleerd op** | Optionele datum, zodat iedereen ziet hoe actueel een ingevulde waarde is. |
| **Gebruiksduur (jaren)** | Optioneel, 1 tot 200. Schakelt [afschrijving](#depreciation) in. |

Bedragen zijn alleen getallen: `5`, `2,50` of `2.50`. Tekst, een
valutateken of een negatief bedrag wordt met een melding geweigerd.

#### Afschrijving {#depreciation}

Met een gebruiksduur, een aankoopprijs en een aankoopdatum schrijft Parcella
de aankoopprijs in gelijke delen over de gebruiksduur af (lineaire
afschrijving). Voorbeeld: schuttingdelen van 500 per stuk met een
gebruiksduur van 50 jaar verliezen 10 per stuk en jaar. De huidige waarde is
de aankoopprijs min de afschrijving tot nu toe, en komt nooit onder 0.

Hoe het aankoopjaar telt, hangt af van uw belastingrecht of boekhouding.
Daarom is het een instelling van de vereniging: **Afschrijving: hoe het
aankoopjaar telt** onder
[Instellingen → Inventaris](../administration/settings.md#inventory). De
lopende maand of het lopende jaar telt als afgeschreven.

### Uitlenen {#lending}

| Veld | Wat het doet |
|---|---|
| **Aantal in bezit** | Voor hoeveel identieke stuks dit item staat -- drie kruiwagens kunnen één item met aantal 3 zijn. Een geheel getal van 1 of meer; standaard 1. |
| **Leden kunnen dit lenen** | Zet uitlenen en retour voor dit item aan. Toont **Voorgestelde uitleenvergoeding**. |
| **Voorgestelde uitleenvergoeding** | Optioneel. Gebruikt als vergoeding als een uitlening zonder vergoeding wordt vastgelegd; per uitlening aan te passen. |

### Notities {#notes}

Vrije tekst voor al het andere.

Klik op **Opslaan** om het item op te slaan en de pagina ervan te
openen, of op **Annuleren**.

!!! tip "Eén item per soort ding"
    Leg identieke dingen vast als één item met een aantal, niet als
    aparte items. Het uitlenen toont dan „2 van 3 beschikbaar“, en een
    prijswijziging doet u één keer.

## Uitfaseren en verwijderen {#retiring-and-deleting}

- **Faseer** een item **uit** dat echt bestond en nu verkocht, gesloopt
  of verloren is. Het blijft vastgelegd met prijzen en
  uitleengeschiedenis, maar is in de lijst verborgen tenzij u
  **Uitgefaseerde items meenemen** aanvinkt. Er is geen knop om
  uitfaseren ongedaan te maken.
- **Verwijder** alleen een echte vergissing, bijv. een dubbel ingevoerd
  item. Dat haalt het item en al zijn uitleningen definitief weg.
<!-- TODO(verify): a retired borrowable item still shows the Check out form and can still be lent; and there is no way in the web UI to un-retire an item. Confirm both are intended. -->

## Inventariscategorieën {#inventory-categories}

![Inventariscategorieën](../assets/screenshots/inventory/categories.png)

**Categorieën beheren** in de inventarislijst opent deze pagina. Ze
vraagt schrijfrecht. **Terug** brengt u naar de lijst.

| Veld / knop | Wat het doet |
|---|---|
| Naam (bijv. „Speeltuin, Hekken, Sloten & sleutels“) | De naam van de nieuwe categorie. Verplicht; mag nog niet bestaan („Er bestaat al een categorie met deze naam.“). |
| **Optionele beschrijving** | Een korte beschrijving. |
| **Toevoegen** | Maakt de categorie aan. |
| Kolommen **Naam**, **Beschrijving** | De bestaande categorieën. |
| Prullenbakknop | Verwijdert de categorie na bevestiging. De items erin worden **niet** verwijderd -- ze komen onder **Zonder categorie**. Vraagt verwijderrecht. |

Categorieën kunnen op deze pagina niet worden hernoemd. Om er een te
hernoemen, maakt u de nieuwe categorie aan, verplaatst u de items door
ze te bewerken, en verwijdert u de oude.

## Opslaglocaties {#storage-locations}

![Opslaglocaties](../assets/screenshots/inventory/locations.png)

**Locaties beheren** in de inventarislijst opent deze pagina. Ze vraagt
schrijfrecht. **Terug** brengt u naar de lijst. Opslaglocaties werken als de
categorieën, maar los daarvan: een item heeft een categorie *en* een locatie.

| Veld / knop | Wat het doet |
|---|---|
| Naam (bijv. „gereedschapsschuur, kelder clubhuis“) | De naam van de nieuwe locatie. Verplicht; mag nog niet bestaan („Er bestaat al een locatie met deze naam.“). |
| **Optionele beschrijving** | Een korte beschrijving, bijv. waar de sleutel ligt. |
| **Toevoegen** | Maakt de locatie aan. |
| Kolommen **Naam**, **Beschrijving** | De bestaande locaties. |
| Prullenbakknop | Verwijdert de locatie na een bevestiging. De items worden **niet** verwijderd -- ze hebben alleen geen locatie meer. Vraagt verwijderrecht. |

Locaties kunnen op deze pagina niet worden hernoemd, net als categorieën.

!!! note "Als u van een oudere versie komt"
    Vóór versie 7.4 was de opslaglocatie vrije tekst bij elk item. De update
    maakt van elke verschillende tekst een opslaglocatie op deze pagina en
    koppelt de items eraan. Teksten die nauwelijks verschilden („Schuur“ en
    „schuur“) worden twee locaties: verplaats de items naar één ervan en
    verwijder de andere.

## Actieve uitleningen {#active-loans}

![Actieve uitleningen](../assets/screenshots/inventory/active-loans.png)

**Actieve uitleningen** in de inventarislijst toont alles wat nu is
uitgeleend, over alle items heen, de oudste uitlening eerst. Gebruik het
om voor een werksessie of aan het einde van het seizoen te zien wie wat
heeft.

| Kolom / knop | Wat ze toont |
|---|---|
| **Item** | Het item, gelinkt aan de pagina ervan. |
| **Lid** | Wie het heeft. |
| **Aantal** | Hoeveel stuks. |
| **Sinds** | De uitleendatum. |
| **Vergoeding** | De gerekende vergoeding, of „-“. |
| **Markeren als geretourneerd** | Legt de retour vast met de datum van vandaag en opent de pagina van het item. Vraagt schrijfrecht. |

Is er niets uit, dan zegt de pagina **Momenteel niets uitgeleend.**

!!! tip "Beschikbaarheid in de kalender zien"
    Staat de kalendermodule aan, dan toont **Kalender → Middelen** de uitleenbare items van de vereniging (zonder
    uitgefaseerde) met hun status -- **Beschikbaar**, **Uitgeleend** of
    „1 van 2 beschikbaar“ -- en wie ze sinds wanneer heeft. Daarvoor is
    ook leesrecht op de inventaris nodig. Zie [Kalender](calendar.md).

## Gerelateerd {#related}

- [Leden](members.md) -- leners en eigenaars van items in eigendom van
  leden
- [Aankoopaanvragen](purchase-requests.md) -- goedkeuring krijgen voordat
  u iets nieuws koopt
- [Groepen](../administration/groups.md) -- iemand toegang tot de
  inventaris geven zonder volledige bestuursrechten

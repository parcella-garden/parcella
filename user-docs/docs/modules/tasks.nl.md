# Takenbord {#task-board}

!!! note "Machinevertaling"
    Deze pagina is machinaal vertaald uit het Engels en nog niet nagekeken. Als iets onduidelijk is, geldt de Engelse versie (taal wisselt u bovenaan).

Een gedeeld takenbord voor de eigen zaken van het bestuur die niet aan
een werksessie vastzitten: „verzekeringspolis verlengen“, „elektricien
bellen“, „dakdekker nabellen“. Taken zijn kaarten in kolommen die u van
links naar rechts sleept naarmate het werk vordert.

!!! info "Wie kan dit gebruiken"
    - De moduleschakelaar is **Takenbord** onder **Administratie →
      Modules in- en uitschakelen**. Ze staat standaard **aan**.
    - Alleen de rollen **Bestuur** en **Beheerder**, en leden van een
      groep met **Volledige toegang tot elke module**, zien **Takenbord**
      in het menu.
    - Een groep waarbij **Takenbord** in de rechtentabel is aangevinkt,
      ziet het menu-item ook, maar alleen de kaarten die de leden zelf
      hebben gemaakt of die aan hen zijn toegewezen. **Lezen**: bekijken
      en reageren. **Schrijven**: ook kaarten maken, bewerken,
      verplaatsen en toewijzen. **Verwijderen**: zelf gemaakte kaarten
      verwijderen. Lijsten, labels, het activiteitenrapport en het
      overnemen van Deck-kaarten blijven bij volledige toegang.
    - Optioneel kunnen kaarten uit een bord in Nextcloud Deck worden
      overgenomen (moduleschakelaar **Nextcloud Deck-synchronisatie**,
      standaard uit). Zie [Kaarten uit Nextcloud Deck](#cards-from-nextcloud-deck).

!!! note "Niet hetzelfde als taken bij werksessies"
    De klussen die leden tijdens een werksessie doen („haag snoeien“)
    staan in de module [werkuren](work-hours.md) onder **Taken**. Het
    takenbord is voor de eigen takenlijst van het bestuur.

## Het bord {#the-board}

![Takenbord](../assets/screenshots/tasks/board.png)

Het bord toont alle lijsten (kolommen) naast elkaar; scrol opzij als er
meer zijn dan op het scherm passen. Nieuwe installaties beginnen met drie
lijsten: „To Do“, „In Progress“ en „Done“. U kunt lijsten naar wens
hernoemen, toevoegen, verplaatsen en verwijderen.

Een lange lijst toont eerst 20 kaarten; er verschijnen er meer als u naar
beneden scrolt. Het getal naast de lijstnaam telt altijd alle kaarten, en
zoeken, filters en sorteren gelden ook voor de nog niet getoonde kaarten.

Het menu-item **Takenbord** toont een rood getal als er taken te laat
zijn. Het dashboard heeft een kaart **Achterstallige taken** met
hetzelfde getal; de knop **Toon alles** opent het bord met **Alleen
achterstallige** al aangevinkt.

### Knoppen bovenaan {#buttons-at-the-top}

| Knop | Wat het doet |
|---|---|
| **Lijst toevoegen** | Opent een klein venster om een lijst toe te voegen. Vul een **Naam** in (maximaal 100 tekens) en klik op **Toevoegen**. De nieuwe lijst komt helemaal rechts op het bord. |
| **Labels beheren** | Opent [Taaklabels](#task-tags). |
| **Rapport exporteren** | Opent [Activiteitenrapport exporteren](#export-activity-report). |
| **Nieuwe taak** | Opent het [taakvenster](#the-task-window) voor een nieuwe kaart. |

### Een lijst (kolom) {#a-list-column}

Elke kolomkop toont de naam van de lijst, een groen vinkpictogram als het
een [klaar-lijst](#done-lists) is, en het aantal kaarten erin.

| Actie | Wat het doet |
|---|---|
| De kop slepen | Verplaatst de hele lijst naar een nieuwe plek op het bord. |
| **⋮** → **Naam wijzigen** | Opent **Lijst hernoemen**; wijzig de **Naam** en klik op **Wijzigingen opslaan**. |
| **⋮** → **Markeren als klaar-lijst** / **Niet meer als klaar-lijst markeren** | Zet de klaar-lijstfunctie voor deze lijst aan of uit. Zie [Klaar-lijsten](#done-lists). |
| **⋮** → **Verwijderen** | Opent **Lijst verwijderen**. Niet mogelijk voor de laatste overgebleven lijst. |

Verwijdert u een lijst die nog kaarten heeft, dan zegt het venster **Deze
lijst bevat nog kaarten. Kies een andere lijst om ze naartoe te
verplaatsen voordat u verwijdert.** Kies het doel in **Verplaats de
kaarten naar** en klik op **Lijst verwijderen**. De kaarten worden
achteraan die lijst toegevoegd, in hun huidige volgorde -- er wordt nooit
een kaart samen met een lijst verwijderd. Een lege lijst vraagt **Lijst
"{naam}" verwijderen? Dit kan niet ongedaan worden gemaakt.**

### Een kaart {#a-card}

Elke kaart toont:

- de badge **prioriteit** (**Hoog**, **Gemiddeld** of **Laag**), als die
  is ingesteld;
- een wolkpictogram als de kaart uit Nextcloud Deck komt;
- de **titel** -- klik erop om het [taakvenster](#the-task-window) te
  openen;
- aan wie ze is toegewezen, en de **vervaldatum**. Een verstreken
  vervaldatum wordt rood getoond;
- **Klaar {datum}** in groen bij afgeronde kaarten, die ook vervaagd en
  doorgestreept worden getoond;
- haar **tags** als gekleurde labels.

Een lege lijst toont **Geen taken**.

**Sleep een kaart** naar een andere lijst, of omhoog en omlaag binnen een
lijst, om haar plaats te wijzigen. De volgorde wordt meteen opgeslagen.
Mislukt het opslaan, dan laadt de pagina opnieuw om de echte stand te
tonen.

!!! note "Wanneer slepen is uitgeschakeld"
    Zolang een andere sortering dan **Handmatig (sleepvolgorde)** actief is,
    kunnen kaarten niet worden gesleept, omdat het bord ze dan niet in hun
    echte volgorde toont. Zet de sortering terug op **Handmatig
    (sleepvolgorde)**. Kaarten die via zoeken of een filter zijn gevonden,
    kunnen wel worden gesleept, en hele lijsten verplaatsen werkt altijd.

### Zoeken, filters en sorteren {#search-filters-and-sort}

De balk boven het bord beperkt wat u ziet. Dat gebeurt meteen in uw
browser en verandert niets aan het bord zelf.

| Veld / knop | Wat het doet |
|---|---|
| Zoekveld | Doorzoekt titel, beschrijving, tags en reacties. |
| **Elke prioriteit** | Toont alleen kaarten met prioriteit **Hoog**, **Gemiddeld** of **Laag**. |
| **Elke tag** | Toont alleen kaarten met deze tag. Alleen tags die op het bord worden gebruikt, worden aangeboden. |
| **Elke eigenaar** | Toont alleen kaarten die aan deze persoon zijn toegewezen. Alleen mensen met kaarten worden aangeboden. |
| **Elke vervalmaand** | Toont alleen kaarten die in deze maand vervallen (bijv. „juli 2026“). Alleen maanden die voorkomen, worden aangeboden. |
| **Alleen achterstallige** | Toont alleen achterstallige kaarten: een vervaldatum in het verleden en niet klaar. |
| **Filters wissen** | Zet zoekopdracht en filters terug. |
| Sorteren (**Handmatig (sleepvolgorde)**, **Vervaldatum**, **Prioriteit**) | Ordent de kaarten binnen elke lijst om te bekijken: op vervalmaand, of Hoog → Gemiddeld → Laag met kaarten zonder prioriteit achteraan. **Handmatig (sleepvolgorde)** toont weer uw eigen volgorde. De sortering wordt nooit opgeslagen. |

Komt er niets overeen: **Geen taken komen overeen met je
zoekopdracht/filters.**

## Het taakvenster {#the-task-window}

![Taakvenster](../assets/screenshots/tasks/task-modal.png)

Klikken op **Nieuwe taak** of op de titel van een kaart opent een venster
boven het bord, met de kop **Nieuwe taak** of **Taak bewerken**. Elke
kaart heeft een eigen webadres, zodat u haar als bladwijzer kunt
bewaren of de link naar een ander bestuurslid kunt sturen. Het venster
sluiten (X, **Annuleren**, Esc of ernaast klikken) brengt u zonder
opslaan terug naar het bord.

| Veld / knop | Wat het doet |
|---|---|
| **Titel** | Verplicht. |
| **Omschrijving** | Optionele vrije tekst. |
| **Deadline** | Optioneel. Een kaart waarvan de vervaldatum voorbij is, telt als achterstallig tot ze klaar is. |
| **Prioriteit** | **Geen prioriteit** (standaard), **Laag**, **Gemiddeld** of **Hoog**. Prioriteit verandert de volgorde van de kaarten niet; ze toont alleen een badge en u kunt erop filteren en sorteren. |
| **Tags** | Vink een van de [taaklabels](#task-tags) van de vereniging aan. Bestaan er nog geen: **Nog geen labels aangemaakt.** met een link naar **Labels beheren**. U kunt hier geen nieuwe tags typen. |
| **Lijst** | In welke lijst de kaart staat. Een nieuwe kaart gaat naar de eerste lijst tenzij u een andere kiest; ze wordt achteraan toegevoegd. |
| **Klaar** | Markeert de kaart als klaar (met datum en tijd). Afgeronde taken worden nooit als achterstallig getoond. Een kaart naar een klaar-lijst verplaatsen markeert hem automatisch als klaar. Vink uit om haar te heropenen. |
| **Toegewezen aan** | Vink zoveel mensen aan als u wilt. Alleen actieve gebruikersaccounts worden getoond. Iedereen die u toevoegt krijgt een e-mail met een link naar de kaart, behalve als u uzelf toevoegt. |
| **Aanmaken** / **Wijzigingen opslaan** | Slaat de kaart op en brengt u terug naar het bord. |
| **Taak verwijderen** | Alleen bij bestaande kaarten. Verwijdert de kaart met haar reacties na **Deze taak verwijderen? Dit kan niet ongedaan worden gemaakt.** |

### Links {#links}

In de beschrijving en in een nieuwe reactie kun je andere dingen in
Parcella koppelen: typ **/** aan het begin van een woord. Er opent een
klein menu met **Supportticket**, **Agenda-item**, **Mededeling**,
**Inventaris**, **Werkbeurt** en **Cloudbestand**. Alleen de soorten
waarvan de module aan staat, verschijnen.

- Typ verder om het menu te verkleinen en kies met de pijltjestoetsen en
  Enter, of met een klik.
- Typ een paar letters van wat je zoekt en kies een resultaat. De link
  komt als `[naam](adres)` in de tekst.
- **Cloudbestand** toont de mappen van de gekoppelde cloudopslag. Klik
  door naar het bestand; **Map omhoog** gaat terug. De link downloadt het
  bestand via Parcella.
- Escape sluit het menu zonder het taakvenster te sluiten.

Onder de beschrijving toont een rij **Links** elke link uit de
beschrijving als klikbaar label. In reacties zijn de links direct in
de tekst klikbaar. Een link naar een agenda-item opent de agenda en
springt naar het item, zolang het nog moet komen.

### Iemand vermelden {#mentions}

In de beschrijving en in een nieuwe reactie kunt u een andere gebruiker
vermelden: typ **@** aan het begin van een woord. Een klein menu toont de
gebruikers die deze kaart kunnen openen. Typ verder om de lijst te verkleinen
en kies dan met de pijltjestoetsen en Enter, of met een klik. De naam komt als
`@Naam` in de tekst.

Als u de kaart opslaat of de reactie toevoegt, krijgt iedereen die u nieuw
hebt vermeld een e-mail met de tekst en een link naar de kaart. Een
beschrijving opnieuw opslaan verstuurt de e-mail niet nog eens, en voor een
vermelding van uzelf krijgt u er nooit een. In reacties worden vermeldingen
gemarkeerd.

Groepsleden die alleen hun eigen kaarten zien, kunt u alleen vermelden op
kaarten die ze zelf hebben gemaakt of die aan hen zijn toegewezen. Wilt u hen
erbij betrekken, wijs de kaart dan aan hen toe.

### Reacties {#comments}

Bestaande kaarten hebben een gedeelte **Reacties**: een doorlopend logboek
van notities voor wie de taak daarna oppakt. Elke reactie toont auteur
en tijd.

- Typ in **Nieuwe reactie** en klik op **Reactie toevoegen**.
- Onder elke reactie staat een kleine rode link **Reactie verwijderen**,
  die de reactie verwijdert na **Deze reactie verwijderen? Dit kan niet
  ongedaan worden gemaakt.** Elk bestuurslid kan elke reactie
  verwijderen. Reacties kunnen niet worden bewerkt.


### Wijzigingsgeschiedenis {#change-history}

Onder de reacties toont **Wijzigingsgeschiedenis** elke vastgelegde
wijziging, de nieuwste eerst: **Tijdstempel**, **Veld**, **Oude
waarde**, **Nieuwe waarde** en **Gewijzigd door**. Vastgelegd worden
wijzigingen van titel, beschrijving, vervaldatum, prioriteit, tags, lijst
(getoond met de naam van de lijst) en de markering klaar. Ook wijzigingen in aan wie de kaart is toegewezen worden vastgelegd, met namen. Zijn er nog
geen: **Nog geen wijzigingen geregistreerd.**

## Klaar-lijsten {#done-lists}

Een kaart is alleen „klaar“ als ze als klaar is gemarkeerd -- nooit
alleen omdat ze in een kolom met de naam „Done“ staat. Om een kaart bij
het verplaatsen naar een kolom als klaar te markeren, markeert u die
kolom als klaar-lijst:

1. Open het menu **⋮** van de lijst die u voor afgeronde taken gebruikt.
2. Kies **Markeren als klaar-lijst**. Naast de naam verschijnt een groen
   vinkje.

Vanaf dan:

- een kaart **naar** een klaar-lijst verplaatsen markeert haar als klaar
  (slepen, **Lijst** in het taakvenster wijzigen, of haar daar
  aanmaken);
- haar **eruit** naar een gewone lijst verplaatsen heropent haar;
- verplaatsen tussen twee gewone lijsten verandert niets;
- het vakje **Klaar** markeert of heropent een kaart in elke lijst.

Een lijst markeren markeert de kaarten die er al in staan als klaar. Een
markering weghalen laat de kaarten zoals ze zijn.

Zolang er geen lijst gemarkeerd is, toont het bord een blauwe melding
die dit uitlegt.

## Taaklabels {#task-tags}

![Taaklabels](../assets/screenshots/tasks/tags.png)

**Labels beheren** op het bord opent **Taaklabels**: de vaste lijst met
labels die kaarten kunnen dragen. Kaarten kunnen alleen de hier
aangemaakte labels dragen. **Terug naar het bord** brengt u terug naar
het bord.

| Veld / knop | Wat het doet |
|---|---|
| **Naam** + kleur + **Label toevoegen** | Maakt een label aan. De naam is verplicht, maximaal 100 tekens, en moet uniek zijn (hoofd-/kleine letters tellen niet). Kleuren: **Grijs** (standaard), **Rood**, **Oranje**, **Geel**, **Groen**, **Turkoois**, **Blauw**, **Paars**. |
| Naam en kleur van een bestaand label + vinkknop | Hernoemt het label of geeft het een andere kleur. De wijziging is meteen op elke kaart zichtbaar. |
| „{aantal} ta(a)k(en)“ | Hoeveel kaarten het label dragen. |
| Prullenbakknop | Verwijdert het label na **Label ‘{naam}’ verwijderen? Het wordt van alle taken verwijderd.** De kaarten blijven. |

Mogelijke fouten: **Een label heeft een naam nodig.**, **Er bestaat al
een label met deze naam.**, **Onbekende kleur.** Zonder labels: **Nog
geen labels.**

## Activiteitenrapport exporteren {#export-activity-report}

![Activiteitenrapport exporteren](../assets/screenshots/tasks/export.png)

**Rapport exporteren** downloadt een Markdown-tekstbestand over de
activiteit op het bord, bijvoorbeeld om de notulen van het bestuur of een
maandelijkse samenvatting op te stellen (ook met hulp van een
AI-assistent).

| Veld / knop | Wat het doet |
|---|---|
| **Van** | Begin van de periode. Standaard de eerste dag van vorige maand. |
| **Tot** | Einde van de periode. Standaard de laatste dag van vorige maand. |
| **Downloaden** | Downloadt het rapport. |

Vanaf de 1e van elke maand herinnert een rood **!** naast **Takenbord** in het
menu en op **Rapport exporteren** eraan dat het rapport over vorige maand klaar moet.
Het verdwijnt voor iedereen zodra iemand die maand een rapport downloadt.

Het rapport toont onder **Activiteit per kaart** elke kaart
die in de periode is aangemaakt, gewijzigd of van een reactie voorzien:
haar huidige stand en beschrijving, dan een tijdlijn, oudste eerst, met
elke vastgelegde wijziging (oude waarde → nieuwe waarde, wie, wanneer)
en elke reactie volledig.

!!! note "Wat het rapport niet kan tonen"
    Wijzigingen staan er pas in vanaf het moment dat het bord ze
    vastlegt (toewijzingen sinds december 2026). Verwijderde kaarten en
    reacties ontbreken. Tijden zijn in UTC. Het bestand zegt dat zelf,
    zodat wie het leest niets verzint wat er niet staat.

## Kaarten uit Nextcloud Deck {#cards-from-nextcloud-deck}

Plande uw vereniging vroeger in Nextcloud Deck, dan kan Parcella één
Deck-bord naar het takenbord kopiëren en bijhouden. Dit is een
eenrichtingsspiegel, bedoeld om u te helpen overstappen.

Ingericht door een beheerder: schakel **Nextcloud Deck-synchronisatie**
in onder **Modules in- en uitschakelen** en vul dan server, gebruiker,
app-wachtwoord en **Deck-bord-ID** in onder **Administratie →
Integraties → Nextcloud Deck** (zie
[Integraties](../administration/integrations.md)). Parcella controleert
Deck dan elke 15 minuten; **Nu synchroniseren** daar doet het meteen.

Wat u op het bord ziet:

- Elke Deck-kolom wordt een lijst met dezelfde naam (zo nodig
  aangemaakt).
- Gesynchroniseerde kaarten hebben een wolkpictogram (**Gesynchroniseerd
  vanuit Nextcloud Deck**).
- In het taakvenster zegt een grijze melding: **Deze kaart is
  gesynchroniseerd vanuit Nextcloud Deck -- titel, beschrijving,
  vervaldatum en lijst worden daar beheerd en automatisch bijgewerkt.
  Prioriteit, tags, toegewezenen en reacties bestaan alleen in Parcella
  en zijn altijd bewerkbaar.** Titel, beschrijving, vervaldatum en lijst
  kunnen in Parcella niet worden gewijzigd.
- **Overnemen in Parcella** verbreekt de koppeling: vanaf dan is de kaart
  een gewone Parcella-kaart, volledig bewerkbaar, en verandert Deck haar
  niet meer.
- Een kaart die in Deck wordt verwijderd of gearchiveerd, wordt in
  Parcella nooit verwijderd. Ze wordt gewoon niet meer gesynchroniseerd,
  alsof u haar had overgenomen.
- Gearchiveerde Deck-kaarten worden helemaal niet gekopieerd.

## Gerelateerd {#related}

- [Dashboard](../getting-started/dashboard.md) -- de kaart
  **Achterstallige taken**.
- [Werkuren](work-hours.md) -- taken voor werksessies.
- [Integraties](../administration/integrations.md) -- de koppeling met
  Nextcloud Deck.
- [Modules in- en uitschakelen](../administration/modules.md)

# Pojištění {#insurance}

!!! note "Strojový překlad"
    Tato stránka byla strojově přeložena z angličtiny a dosud nebyla zkontrolována. Pokud je něco nejasné, platí anglická verze (jazyk přepnete nahoře).

Modul pojištění eviduje, která pojištění má každá parcela prostřednictvím
spolku -- úrazové pojištění, pojištění majetku nebo cokoli jiného, co spolek
nabízí -- a účtuje je **předem** s roční fakturou. Pojištění a jejich balíčky
si zakládáte sami. Smlouva parcely platí rok za rokem, dokud ji nezměníte
nebo neukončíte.

!!! info "Kdo to může používat"
    Členové výboru a administrátoři mají vždy plný přístup. Ostatní
    uživatelé potřebují skupinu, která dává oprávnění pro **Pojištění**
    (viz [Skupiny](../administration/groups.md)):

    - **Čtení** -- vidět všechny stránky modulu a stahovat export CSV.
    - **Zápis** -- měnit pojištění, balíčky, ceny a smlouvy.
    - **Mazání** -- mazat pojištění, balíčky, ceny a chybně zadané
      smlouvy.

    Modul se zapíná přepínačem **Správa pojištění** v části
    [Zapínání a vypínání modulů](../administration/modules.md). Ve
    výchozím stavu je zapnutý.

Modul najdete v navigaci pod **Pojištění** s položkami **Přehled**,
**Parcely**, **Konfigurace** a **Vyhodnocení**.

## Jak to funguje {#how-it-works}

1. V části [Konfigurace](#configuration) přidáte pojištění, jejich balíčky a
   ceny.
2. Na [stránce pojištění parcely](#parcel-insurance-page) přidáte smlouvu:
   balíček a začátek. Obecná dávka žádné smlouvy nepotřebuje.
3. Roční [vyúčtování](finances/invoice-runs.md) účtuje pojištění na
   **následující** rok.

**Placeno předem.** Vyúčtování za rok 2026 účtuje vodu, elektřinu a pracovní
hodiny roku 2026, ale pojištění na rok **2027**. Pokud první smlouva parcely
začne během roku, např. v květnu 2027, přidá se tento rok v plné ceně do
další roční faktury.

**Změny jen k 1. lednu.** Započatý rok je zaplacený, jiný balíček nebo
žádné pojištění proto platí vždy od 1. ledna.

**Noví nájemci.** Smlouva patří k parcele a při změně nájemce platí dál;
dosavadní nájemce zaplatil celý rok. Parcela je pak označena **Zkontrolovat**,
dokud smlouvu neopravíte nebo nepotvrdíte.

### Jak se počítají náklady {#how-the-cost-is-calculated}

Pro každý balíček zvolíte **Výpočet ceny**:

| Výpočet ceny | Co parcela platí |
|---|---|
| **Pevná částka za parcelu** | Cenu, jednou za každou parcelu s tímto balíčkem. |
| **Pevná částka za osobu** | Cenu za každou osobu zaškrtnutou jako pojištěnou. |
| **Za domácnost a další osoby** | Cenu jednou, pokud je zaškrtnuta alespoň jedna osoba z domácnosti, a k tomu cenu z pole **Cena za další osobu** za každou zaškrtnutou osobu mimo domácnost. |
| **Obecná dávka (rozdělena rovnoměrně mezi všechny parcely)** | Stejný podíl z celkové částky, kterou zadáte. Platí ho všechny pronajaté parcely, bez smluv. |

**Příklad:** pojištěn je pár na stejné adrese a spolunájemce, který bydlí
jinde. Při 20,00 za osobu zaplatí 3 × 20,00 = **60,00**. Při 20,00 za
domácnost a 8,00 za další osobu zaplatí 20,00 + 1 × 8,00 = **28,00**.

**Obecná dávka:** použijte ji, pokud má spolek jednu pojistku pro všechny.
Při celkové částce 500,00 a 100 pronajatých parcelách platí každá 5,00.
Zadejte ji dříve, než vytvoříte roční faktury: účtuje se jednou za rok, s
prvním vyúčtováním, které uzavřete.

Osoba, která parcelu nebo spolek opustila, se od následujícího roku
nepočítá.

### Kdo se počítá do domácnosti {#who-counts-as-the-household}

Parcella se podívá na současné nájemce parcely -- osoby, jejichž nájem
trvá a jejichž členství neskončilo ani nebylo smazáno -- a porovná jejich
adresy (ulice, PSČ a město; na velkých písmenech a nadbytečných mezerách
nezáleží).

- Největší skupina nájemců se stejnou adresou je **domácnost**. Pokud
  jsou dvě skupiny stejně velké, vyhrává ta nalezená první.
- Všichni ostatní jsou uvedeni jako **ostatní členové parcely**, které
  lze navíc pojistit za cenu za další osobu.
- Nájemce bez zadané adresy nikdy netvoří domácnost s nikým, ani s
  jiným nájemcem, který také nemá adresu.
- Parcela s jediným nájemcem: tato osoba je domácnost, s adresou nebo
  bez ní.

!!! tip "Udržujte adresy jednotné"
    „Hlavní 5“ a „Hlavní ul. 5“ jsou pro Parcellu různé adresy. Pokud se
    pár zobrazuje jako domácnost plus „ostatní člen parcely“,
    zkontrolujte pravopis v obou záznamech členů.

U nové smlouvy je domácnost zaškrtnuta jako pojištěná. Od té chvíle platí
zaškrtnutí, ne adresy: osoba, která přibude později, není pojištěna, dokud ji
nezaškrtnete.

## Přehled {#overview}

![Přehled](../assets/screenshots/insurance/overview.png)

| Pole / tlačítko | Co dělá |
|---|---|
| Výběr roku (vpravo nahoře) | Přepne všechny údaje na jiný rok. Nejprve ukazuje nejnovější rok s cenami, nikdy však minulý. |
| Upozornění na nové nájemce | Kolik parcel je označeno **Zkontrolovat**. **Zobrazit** otevře [seznam parcel](#parcels) jen s nimi. |
| Upozornění na ceny | Kolik smluv nemá cenu pro daný ani dřívější rok. Neúčtují se. |
| Jedna dlaždice na pojištění | Počet pojištěných parcel a součet jejich nákladů včetně obecné dávky. Parcela, kde jsou pojištěny jen další osoby, se nepočítá jako pojištěná. |
| **Konfigurace**, **Spravovat parcely**, **Výroční zpráva** | Otevřou stránky popsané níže. |

## Parcely {#parcels}

![Parcely](../assets/screenshots/insurance/parcels-list.png)

**Pojištění → Parcely** vypisuje všechny aktivní parcely s jejich smlouvami a
náklady za jeden rok. Uvedeny jsou i ukončené parcely, označené **ukončená**,
protože ukončení nájmu samo o sobě nezruší pojistnou smlouvu.

| Pole / sloupec | Co dělá |
|---|---|
| Rok | Zobrazený rok. |
| Filtr pojištění | Všechny parcely, parcely s určitým pojištěním nebo bez něj, nebo s určitým balíčkem. |
| **Jen ke kontrole** | Jen parcely označené **Zkontrolovat**. |
| **Parcela** | Číslo parcely s odkazem na její stránku pojištění. Kliknutím na záhlaví seřadíte. |
| Jeden sloupec na pojištění | Balíček. „(+1)“ je počet dalších osob. Výstražná značka znamená, že balíček ještě nemá cenu. |
| **Celkové náklady** | Celkové náklady parcely za rok. Kliknutím na záhlaví seřadíte. |
| **Součet** | Pojištěné parcely podle pojištění a celkové náklady uvedených parcel. |

## Stránka pojištění parcely {#parcel-insurance-page}

![Stránka pojištění parcely](../assets/screenshots/insurance/detail.png)

Jedna karta na pojištění se smlouvami parcely, nejnovější první.
**Předchozí** a **Další** procházejí parcely v pořadí jejich čísel
(++ctrl+left++ a ++ctrl+right++).

**Přidání smlouvy:** zvolte **Balíček** a **Začátek**, zaškrtněte pojištěné
osoby, pokud cena závisí na osobách, a klikněte na **Přidat smlouvu**.

| Pole / tlačítko | Co dělá |
|---|---|
| **Opravit nebo potvrdit** | Změní balíček, začátek nebo pojištěné osoby současné smlouvy a odstraní označení **Zkontrolovat**. Jakmile je smlouva na uzavřené faktuře, lze měnit jen osoby. |
| **Změnit nebo ukončit** | Jiný balíček nebo **Bez pojištění (ukončit smlouvu)** od 1. ledna zadaného roku. Pojištěné osoby se převezmou. |
| **Vzít ukončení zpět** | Ukončená smlouva platí dál. |
| **Smazat (chybné zadání)** | Odstraní smlouvu, která nikdy nebyla účtována. Pokud nahradila jinou, platí ta předchozí dál. |
| **Celkem {year}** | Náklady parcely za rok, za všechna pojištění. |

## Konfigurace {#configuration}

![Konfigurace](../assets/screenshots/insurance/configuration.png)

Přidejte pojištění tlačítkem **Přidat pojištění** a poté jeho balíčky
tlačítkem **Přidat balíček**. Tlačítko s fajfkou v řádku uloží jeho změny.

| Pole / tlačítko | Co dělá |
|---|---|
| Výběr roku (vpravo nahoře) | Rok, od kterého zadané ceny platí. |
| **Balíček** | Název balíčku. |
| **Výpočet ceny** | Jak se cena účtuje. Viz [Jak se počítají náklady](#how-the-cost-is-calculated). |
| **Cena od {year}** | Kolik balíček stojí ročně: za parcelu, osobu nebo domácnost, nebo celková částka obecné dávky. Pokud cena pochází z dřívějšího roku, je tento rok uveden pod ní. |
| **Cena za další osobu** | Jen u volby **Za domácnost a další osoby**. |
| **Pořadí řazení** | Nejnižší číslo první, potom podle názvu. |
| Tlačítko se šipkou | Odebere cenu pro tento rok, takže opět platí dřívější. |
| Tlačítko s košem | Smaže balíček nebo pojištění. Nejde to, dokud na ně mají parcely smlouvy, i minulé, nebo když už byla obecná dávka účtována. |

!!! tip "Ceny pro nový rok"
    Pokud pojišťovna změní ceny, vyberte nový rok a zadejte je dříve, než
    vytvoříte roční faktury. Pokud se nic nemění, nemusíte dělat nic:
    poslední cena platí dál.

## Výroční zpráva {#annual-report}

![Výroční zpráva](../assets/screenshots/insurance/evaluation.png)

**Pojištění → Vyhodnocení** vypisuje všechny smlouvy roku s jejich náklady a
obecné dávky s celkovou částkou. Porovnáte zde součty s vyúčtováním
pojišťovny. Filtrovat můžete podle roku, pojištění a balíčku a podle toho,
zda jsou pojištěny další osoby. **Pojištěné parcely** počítají každou parcelu
jednou, bez ohledu na počet smluv.

**CSV export** stáhne seznam tak, jak je právě vyfiltrovaný, jako soubor
oddělený středníky s desetinnou čárkou.

## Související {#related}

- [Parcely](parcels.md) -- nájmy a ukončení, které určují, kdo se
  objeví na stránce pojištění parcely
- [Členové](members.md) -- adresy používané ke zjištění domácnosti
- [Vyúčtování](finances/invoice-runs.md) -- vyúčtování pojištění v roční
  faktuře
- [Skupiny](../administration/groups.md) -- přístup pokladníka k tomuto
  modulu

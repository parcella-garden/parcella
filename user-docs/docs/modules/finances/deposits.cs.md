# Kauce {#deposits}

Kauce jsou peníze, které spolek uchovává pro nájemce a po skončení nájmu je vrací. Nejsou příjmem: neobjevují se v účetním přehledu ani mezi všemi zápisy.

!!! info "Kdo to může používat"
    Modul **Kauce** musí být zapnutý, viz [Moduly](../../administration/modules.md); modul **Finance** není potřeba. Potřebujete oprávnění k **Financím**: čtení, zápis nebo mazání.

## Seznam kaucí {#list-of-deposits}

![Kauce](../../assets/screenshots/finances/deposits.png)

**Finance > Kauce** ukazuje kauce v úschově, kolik mají nájemci ještě zaplatit a kolik se má vrátit, a pod tím každou nevyřízenou kauci. Filtr **Stav** ukáže ostatní. **Platba nezaznamenána** znamená, že nájem skončil bez zaznamenané platby: pokud proběhla, zaznamenejte ji, jinak nastavte částku u parcely na 0.

## Výzva k platbě {#requesting-the-payment}

Na kartě **Kauce** u parcely klikněte na **Výzva k platbě**. Dostanete dopis v PDF s částkou k úhradě, účtem spolku a účelem platby, pro každou adresu jeden. Parcella jej neodesílá.

## Zaznamenání plateb {#recording-payments}

Na téže kartě otevřete **Zaznamenat platbu** a zvolte **Přijato**, **Vráceno** nebo **Zadrženo**. Částečné platby jsou možné; nelze vrátit víc, než má spolek v úschově. U **Zadrženo** je důvod povinný. Při [importu výpisu](bank-accounts.md) se nabízejí kauce se stejnou částkou; platbu pak zde nezaznamenávejte podruhé.

Pokud peníze zadržíte kvůli nezaplacené faktuře, zaznamenejte je také jako platbu této faktury, bez účtu. Teprve pak je faktura zaplacená a částka se počítá jako příjem.

## Když se nájemci změní {#when-the-leaseholders-change}

Dřívější kauce zůstává pod **Dřívější kauce**, dokud není vrácena; noví nájemci mají vlastní. Zůstane-li někdo nájemcem, stará kauce se nepřevádí: zaznamenejte ji jako vrácenou a u nové jako přijatou.

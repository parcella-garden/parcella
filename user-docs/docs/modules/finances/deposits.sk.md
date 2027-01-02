# Kaucie {#deposits}

Kaucia sú peniaze, ktoré spolok uchováva pre nájomcov a po skončení nájmu ich vracia. Nie sú príjmom: neobjavujú sa v účtovnom prehľade ani medzi všetkými zápismi.

!!! info "Kto to môže používať"
    Modul **Kaucie** musí byť zapnutý, pozri [Moduly](../../administration/modules.md); modul **Financie** nie je potrebný. Potrebujete oprávnenie k **Financiám**: čítanie, zápis alebo mazanie.

## Zoznam kaucií {#list-of-deposits}

![Kaucie](../../assets/screenshots/finances/deposits.png)

**Financie > Kaucie** ukazuje kaucie v úschove, koľko majú nájomcovia ešte zaplatiť a koľko sa má vrátiť, a pod tým každú nevybavenú kauciu. Filter **Stav** ukáže ostatné. **Platba nezaznamenaná** znamená, že nájom sa skončil bez zaznamenanej platby: ak prebehla, zaznamenajte ju, inak nastavte sumu pri parcele na 0.

## Výzva na platbu {#requesting-the-payment}

Na karte **Kaucia** pri parcele kliknite na **Výzva na platbu**. Dostanete list v PDF so sumou na úhradu, účtom spolku a účelom platby, pre každú adresu jeden. Parcella ho neodosiela.

## Zaznamenanie platieb {#recording-payments}

Na tej istej karte otvorte **Zaznamenať platbu** a zvoľte **Prijaté**, **Vrátené** alebo **Zadržané**. Čiastočné platby sú možné; nedá sa vrátiť viac, než má spolok v úschove. Pri **Zadržané** je dôvod povinný. Pri [importe výpisu](bank-accounts.md) sa ponúkajú kaucie s rovnakou sumou; platbu tu potom nezaznamenávajte druhýkrát.

Ak peniaze zadržíte pre nezaplatenú faktúru, zaznamenajte ich aj ako platbu tejto faktúry, bez účtu. Až potom je faktúra zaplatená a suma sa počíta ako príjem.

## Keď sa nájomcovia zmenia {#when-the-leaseholders-change}

Skoršia kaucia zostáva pod **Skoršie kaucie**, kým nie je vrátená; noví nájomcovia majú vlastnú. Ak niekto zostane nájomcom, stará kaucia sa neprevádza: zaznamenajte ju ako vrátenú a pri novej ako prijatú.

# Kaucje {#deposits}

Kaucja to pieniądze, które stowarzyszenie przechowuje dla dzierżawców i zwraca po zakończeniu dzierżawy. Nie jest przychodem: nie pojawia się w zestawieniu księgowym ani wśród wszystkich księgowań.

!!! info "Kto może z tego korzystać"
    Moduł **Kaucje** musi być włączony, zob. [Moduły](../../administration/modules.md); moduł **Finanse** nie jest potrzebny. Potrzebne jest uprawnienie do **Finansów**: odczyt, zapis lub usuwanie.

## Lista kaucji {#list-of-deposits}

![Kaucje](../../assets/screenshots/finances/deposits.png)

**Finanse > Kaucje** pokazuje kaucje przechowywane, kwoty do zapłaty przez dzierżawców i do zwrotu, a poniżej każdą nierozliczoną kaucję. Filtr **Status** pokazuje pozostałe. **Nie zapisano płatności** oznacza, że dzierżawa skończyła się bez zapisanej płatności: zapisz ją, jeśli była, w przeciwnym razie ustaw kwotę przy działce na 0.

## Wezwanie do zapłaty {#requesting-the-payment}

Na karcie **Kaucja** działki kliknij **Wezwanie do zapłaty**. Otrzymasz list PDF z kwotą do zapłaty, kontem stowarzyszenia i tytułem przelewu, po jednym egzemplarzu na adres. Parcella go nie wysyła.

## Zapisywanie płatności {#recording-payments}

Na tej samej karcie otwórz **Zapisz płatność** i wybierz **Otrzymano**, **Zwrócono** lub **Zatrzymano**. Możliwe są płatności częściowe; nie można zwrócić więcej, niż stowarzyszenie przechowuje. Przy **Zatrzymano** powód jest wymagany. Przy [imporcie wyciągu](bank-accounts.md) proponowane są kaucje o tej samej kwocie; nie zapisuj wtedy płatności drugi raz tutaj.

Jeśli zatrzymujesz pieniądze za niezapłaconą fakturę, zapisz je też jako płatność tej faktury, bez konta. Dopiero wtedy faktura jest opłacona, a kwota liczy się jako przychód.

## Gdy zmieniają się dzierżawcy {#when-the-leaseholders-change}

Dawna kaucja pozostaje w sekcji **Wcześniejsze kaucje** do czasu zwrotu; nowi dzierżawcy mają własną. Jeśli ktoś pozostaje dzierżawcą, dawna kaucja nie przechodzi: zapisz ją jako zwróconą, a przy nowej jako otrzymaną.

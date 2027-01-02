# Kautionen {#deposits}

Eine Kaution ist Geld, das der Verein für seine Pächter verwahrt und nach der
Pacht zurückzahlt. Sie ist keine Einnahme. Deshalb führt Parcella sie getrennt
von Rechnungen: Sie erscheint weder in der Buchhaltungsübersicht noch unter
allen Buchungen.

!!! info "Wer das nutzen kann"
    - Nur mit eingeschaltetem Modul **Kautionen**, siehe
      [Module ein- und ausschalten](../../administration/modules.md). Das
      Modul **Finanzen** brauchst du dafür nicht.
    - Du brauchst ein Recht für **Finanzen**: **Lesen** für Zahlungen und
      Liste, **Schreiben** zum Eintragen, **Löschen** zum Löschen von
      Zahlungen.

Wie der Betrag vereinbart wird, steht unter [Kaution](../parcels.md#deposit)
bei der Parzelle.

## Liste der Kautionen {#list-of-deposits}

![Kautionen, alle offenen](../../assets/screenshots/finances/deposits.de.png)

**Finanzen > Kautionen** zeigt drei Summen: **Verwahrte Kautionen**, **Von
Pächtern noch zu zahlen** und **Zurückzuzahlen**. Darunter steht jede Kaution,
die noch nicht erledigt ist. Wähle einen anderen **Status**, um andere zu sehen:

| Status | Bedeutung |
|---|---|
| **Noch nicht bezahlt** / **Teilweise bezahlt** | Die Pächter schulden noch alles oder einen Teil. |
| **Bezahlt** | Der Verein verwahrt das Geld. |
| **Zurückzuzahlen** | Die Pacht ist beendet, und der Verein hat noch Geld. |
| **Keine Zahlung eingetragen** | Die Pacht ist beendet, aber niemand hat eine Zahlung eingetragen. Wurde sie bezahlt, trag das jetzt nach. Wenn nicht, setze den Betrag bei der Parzelle auf 0. |
| **Erledigt** | Nichts ist mehr offen. |

Ein Klick auf die Parzellennummer öffnet die Kaution bei der Parzelle.

## Zahlung anfordern {#requesting-the-payment}

Klick auf der Karte **Kaution** der Parzelle auf **Zahlungsaufforderung**. Du
bekommst einen Brief als PDF mit dem offenen Betrag, dem Bankkonto des Vereins
und dem Verwendungszweck, z. B. „Kaution Parzelle 12“. Pächter mit
verschiedenen Adressen bekommen je ein Exemplar. Parcella verschickt den Brief
nicht: Druck ihn aus oder häng ihn an eine E-Mail.

Das Bankkonto kommt aus den
[Vereinseinstellungen](../../administration/settings.md). Pächter stehen erst
im Brief, wenn ihnen die Parzelle zugewiesen ist.

## Zahlungen eintragen {#recording-payments}

Öffne auf der Karte **Kaution** der Parzelle **Zahlung eintragen**:

| Feld | Was es bewirkt |
|---|---|
| **Art** | **Erhalten**, **Zurückgezahlt** oder **Einbehalten**. |
| **Betrag** | Der offene Betrag ist vorgeschlagen. Teilzahlungen gehen auch. Du kannst nicht mehr zurückzahlen oder einbehalten, als der Verein verwahrt. |
| **Datum** | Heute oder früher. |
| **Konto** | Bankkonto oder Kasse. Nur sichtbar, wenn du das Modul **Finanzen** nutzt und ein aktives Konto hast. |
| **Notiz** | Freiwillig; bei **Einbehalten** ist der Grund Pflicht. |

Wenn du [einen Kontoauszug importierst oder eine Buchung
hinzufügst](bank-accounts.md), schlägt Parcella Kautionen mit genau diesem
Betrag vor. Trag die Zahlung dann nicht noch einmal hier ein.

!!! tip "Einbehaltenes Geld"
    Behältst du Geld für eine unbezahlte Rechnung ein, trag es auch bei dieser
    Rechnung als Zahlung ein, ohne Konto. Erst dann gilt die Rechnung als
    bezahlt und der Betrag als Einnahme.

## Wenn die Pächter wechseln {#when-the-leaseholders-change}

Die alte Kaution endet und bleibt bei der Parzelle unter **Frühere Kautionen**
stehen, bis sie zurückgezahlt ist. Die neuen Pächter bekommen ihre eigene.
Bleibt jemand Pächter, geht die alte Kaution nicht über: Trag sie als
zurückgezahlt und bei der neuen als erhalten ein.

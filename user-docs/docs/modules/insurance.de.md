# Versicherungen {#insurance}

Das Versicherungsmodul hält fest, welche Versicherungen eine Parzelle über
den Verein hat -- Unfallversicherung, Sachversicherung oder was dein Verein
sonst anbietet -- und berechnet sie **im Voraus** mit der Jahresrechnung.
Die Versicherungen und ihre Pakete legst du selbst an. Der Vertrag einer
Parzelle läuft jedes Jahr weiter, bis du ihn änderst oder beendest.

!!! info "Wer das nutzen kann"
    Vorstandsmitglieder und Administratoren haben immer vollen Zugriff.
    Andere Benutzer brauchen eine Gruppe, die Rechte für **Versicherungen**
    gewährt (siehe [Gruppen](../administration/groups.md)):

    - **Lesen** -- alle Seiten des Moduls sehen und den CSV-Export
      herunterladen.
    - **Schreiben** -- Versicherungen, Pakete, Preise und Verträge ändern.
    - **Löschen** -- Versicherungen, Pakete, Preise und falsch eingegebene
      Verträge löschen.

    Eingeschaltet wird das Modul mit **Versicherungsverwaltung** unter
    [Module ein- und ausschalten](../administration/modules.md). Es ist
    standardmäßig an.

Du findest das Modul in der Navigation unter **Versicherungen**, mit den
Einträgen **Übersicht**, **Parzellen**, **Konfiguration** und
**Auswertung**.

## So funktioniert es {#how-it-works}

1. Unter [Konfiguration](#configuration) legst du deine Versicherungen mit
   ihren Paketen und Preisen an.
2. Auf der [Versicherungsseite einer Parzelle](#parcel-insurance-page)
   legst du einen Vertrag an: ein Paket und einen Beginn. Eine allgemeine
   Umlage braucht keine Verträge.
3. Der jährliche [Rechnungslauf](finances/invoice-runs.md) berechnet die
   Versicherung für das **Folgejahr**.

**Im Voraus bezahlt.** Der Rechnungslauf für 2026 berechnet Wasser, Strom
und Arbeitsstunden von 2026, aber die Versicherung für **2027**. Beginnt der
erste Vertrag einer Parzelle mitten im Jahr, z.B. im Mai 2027, kommt dieses
Jahr zum vollen Preis auf die nächste Jahresrechnung.

**Änderungen nur zum 1. Januar.** Ein begonnenes Jahr ist bezahlt. Ein
anderes Paket oder gar keine Versicherung gilt deshalb immer ab dem
1. Januar.

**Neue Pächter.** Ein Vertrag gehört zur Parzelle und läuft bei einem
Pächterwechsel weiter; der bisherige Pächter hat das ganze Jahr bezahlt. Die
Parzelle ist dann mit **Bitte prüfen** markiert, bis du den Vertrag
korrigierst oder bestätigst.

### Wie die Kosten berechnet werden {#how-the-cost-is-calculated}

Du wählst für jedes Paket die **Preisberechnung**:

| Preisberechnung | Was eine Parzelle zahlt |
|---|---|
| **Festbetrag je Parzelle** | Den Preis, einmal je Parzelle mit diesem Paket. |
| **Festbetrag je Person** | Den Preis für jede Person, die als versichert angehakt ist. |
| **Je Haushalt, plus Zusatzpersonen** | Den Preis einmal, wenn mindestens eine Person aus dem Haushalt als versichert angehakt ist, plus den **Preis je Zusatzperson** für jede angehakte Person außerhalb des Haushalts. |
| **Allgemeine Umlage (gleichmäßig auf alle Parzellen aufgeteilt)** | Den gleichen Anteil am Gesamtbetrag, den du einträgst. Alle verpachteten Parzellen zahlen ihn, ohne Verträge. |

**Beispiel:** Versichert sind ein Paar unter derselben Adresse und ein
Mitpächter, der woanders wohnt. Bei 20,00 je Person zahlen sie 3 × 20,00 =
**60,00**. Bei 20,00 je Haushalt und 8,00 je Zusatzperson zahlen sie
20,00 + 1 × 8,00 = **28,00**.

**Allgemeine Umlage:** Nimm sie, wenn der Verein eine Police für alle hat.
Bei einem Gesamtbetrag von 500,00 und 100 verpachteten Parzellen zahlt jede
5,00. Trag sie ein, bevor du die Jahresrechnungen erstellst: Sie wird einmal
im Jahr berechnet, mit dem ersten Lauf, den du festschreibst.

Wer die Parzelle oder den Verein verlassen hat, zählt ab dem Folgejahr nicht
mehr mit.

### Wer als Haushalt zählt {#who-counts-as-the-household}

Parcella schaut auf die aktuellen Pächter der Parzelle -- Personen mit
laufendem Pachtverhältnis, deren Mitgliedschaft weder beendet noch gelöscht
ist -- und vergleicht ihre Adressen (Straße, Postleitzahl und Ort; Groß- und
Kleinschreibung und zusätzliche Leerzeichen spielen keine Rolle).

- Die größte Gruppe von Pächtern mit derselben Adresse ist der
  **Haushalt**. Sind zwei Gruppen gleich groß, gewinnt die zuerst
  gefundene.
- Alle anderen stehen als **weitere Parzellenmitglieder** da, die zum
  Preis je Zusatzperson mitversichert werden können.
- Ein Pächter ohne hinterlegte Adresse bildet nie einen Haushalt mit
  jemandem, auch nicht mit einem anderen Pächter ohne Adresse.
- Eine Parzelle mit nur einem Pächter: Diese Person ist der Haushalt, mit
  oder ohne Adresse.

!!! tip "Adressen einheitlich halten"
    „Hauptstraße 5“ und „Hauptstr. 5“ sind für Parcella verschiedene
    Adressen. Taucht ein Paar als Haushalt plus „weiteres
    Parzellenmitglied“ auf, prüf die Schreibweise in beiden
    Mitgliedseinträgen.

Bei einem neuen Vertrag ist der Haushalt als versichert angehakt. Ab dann
zählen die Häkchen, nicht die Adressen: Wer später dazukommt, ist erst
versichert, wenn du die Person anhakst.

## Übersicht {#overview}

![Übersicht](../assets/screenshots/insurance/overview.png)

| Feld / Schaltfläche | Was es macht |
|---|---|
| Jahresauswahl (oben rechts) | Stellt alle Zahlen auf ein anderes Jahr um. Zuerst siehst du das neueste Jahr mit Preisen, aber nie ein vergangenes. |
| Hinweis auf neue Pächter | Wie viele Parzellen mit **Bitte prüfen** markiert sind. **Anzeigen** öffnet die [Parzellenliste](#parcels) mit genau diesen. |
| Hinweis auf Preise | Wie viele Verträge keinen Preis für das Jahr oder ein früheres haben. Sie werden nicht berechnet. |
| Eine Kachel je Versicherung | Zahl der versicherten Parzellen und die Summe ihrer Kosten, samt einer allgemeinen Umlage. Eine Parzelle, bei der nur Zusatzpersonen versichert sind, zählt nicht als versichert. |
| **Konfiguration**, **Parzellen verwalten**, **Jahresauswertung** | Öffnen die unten beschriebenen Seiten. |

## Parzellen {#parcels}

![Parzellen](../assets/screenshots/insurance/parcels-list.png)

**Versicherungen → Parzellen** listet alle aktiven Parzellen mit ihren
Verträgen und Kosten in einem Jahr. Gekündigte Parzellen stehen auch da, mit
**gekündigt** markiert, denn mit dem Pachtvertrag endet der
Versicherungsvertrag nicht von selbst.

| Feld / Spalte | Was es macht |
|---|---|
| Jahr | Das angezeigte Jahr. |
| Versicherungsfilter | Alle Parzellen, nur die mit oder ohne eine bestimmte Versicherung oder nur die mit einem bestimmten Paket. |
| **Nur zu prüfende** | Nur Parzellen mit **Bitte prüfen**. |
| **Parzelle** | Parzellennummer, verlinkt mit der Versicherungsseite. Klick auf die Überschrift sortiert. |
| Eine Spalte je Versicherung | Das Paket. „(+1)“ ist die Zahl der Zusatzpersonen. Ein Warnzeichen heißt: Das Paket hat noch keinen Preis. |
| **Kosten gesamt** | Die Gesamtkosten der Parzelle im Jahr. Klick auf die Überschrift sortiert. |
| **Summe** | Versicherte Parzellen je Versicherung und die Gesamtkosten der gelisteten Parzellen. |

## Versicherungsseite einer Parzelle {#parcel-insurance-page}

![Versicherungsseite einer Parzelle](../assets/screenshots/insurance/detail.png)

Eine Karte je Versicherung mit den Verträgen der Parzelle, der neueste
zuerst. **Vorherige** und **Nächste** blättern in der Reihenfolge der
Parzellennummern (++ctrl+left++ und ++ctrl+right++).

**Vertrag anlegen:** Wähl **Paket** und **Beginn**, hak die versicherten
Personen an, falls der Preis von Personen abhängt, und klick auf
**Vertrag anlegen**.

| Feld / Schaltfläche | Was es macht |
|---|---|
| **Korrigieren oder bestätigen** | Ändert Paket, Beginn oder versicherte Personen des laufenden Vertrags und entfernt die Markierung **Bitte prüfen**. Steht der Vertrag schon auf einer festgeschriebenen Rechnung, lassen sich nur noch die Personen ändern. |
| **Wechseln oder beenden** | Ein anderes Paket oder **Keine Versicherung (Vertrag beenden)** ab dem 1. Januar des Jahres, das du einträgst. Die versicherten Personen werden übernommen. |
| **Ende zurücknehmen** | Der beendete Vertrag läuft weiter. |
| **Löschen (Fehleingabe)** | Entfernt einen Vertrag, der nie berechnet wurde. Hat er einen anderen abgelöst, läuft dieser weiter. |
| **Gesamt {year}** | Die Kosten der Parzelle im Jahr, für alle Versicherungen. |

## Konfiguration {#configuration}

![Konfiguration](../assets/screenshots/insurance/configuration.png)

Leg mit **Versicherung hinzufügen** eine Versicherung an, dann mit **Paket
hinzufügen** ihre Pakete. Der Haken in einer Zeile speichert deine
Änderungen daran.

| Feld / Schaltfläche | Was es macht |
|---|---|
| Jahresauswahl (oben rechts) | Das Jahr, ab dem die eingetragenen Preise gelten. |
| **Paket** | Der Name des Pakets. |
| **Preisberechnung** | Wie der Preis berechnet wird. Siehe [Wie die Kosten berechnet werden](#how-the-cost-is-calculated). |
| **Preis ab {year}** | Was das Paket im Jahr kostet: je Parzelle, Person oder Haushalt, oder der Gesamtbetrag einer allgemeinen Umlage. Stammt der Preis aus einem früheren Jahr, steht dieses darunter. |
| **Preis je Zusatzperson** | Nur bei **Je Haushalt, plus Zusatzpersonen**. |
| **Reihenfolge** | Kleinste Zahl zuerst, dann nach Name. |
| Pfeil | Entfernt den Preis für dieses Jahr; der frühere gilt wieder. |
| Papierkorb | Löscht das Paket oder die Versicherung. Das geht nicht, solange Parzellen Verträge dazu haben, auch vergangene, oder wenn eine allgemeine Umlage schon berechnet wurde. |

!!! tip "Preise für ein neues Jahr"
    Ändert der Versicherer die Preise, wähl das neue Jahr und trag sie ein,
    bevor du die Jahresrechnungen erstellst. Ändert sich nichts, musst du
    nichts tun: Der letzte Preis gilt weiter.

## Jahresauswertung {#annual-report}

![Jahresauswertung](../assets/screenshots/insurance/evaluation.png)

**Versicherungen → Auswertung** listet alle Verträge eines Jahres mit ihren
Kosten und allgemeine Umlagen mit ihrem Gesamtbetrag. Damit vergleichst du die Summen mit der Rechnung des Versicherers.
Filtern kannst du nach Jahr, Versicherung, Paket und danach, ob
Zusatzpersonen versichert sind. **Versicherte Parzellen** zählt jede
Parzelle einmal, egal wie viele Verträge sie hat.

**CSV Export** lädt die Liste so herunter, wie sie gerade gefiltert ist, als
Datei mit Semikolon als Trennzeichen und Dezimalkomma.

## Siehe auch {#related}

- [Parzellen](parcels.md) -- Pachtverhältnisse und Kündigung, die bestimmen,
  wer auf der Versicherungsseite einer Parzelle erscheint
- [Mitglieder](members.md) -- die Adressen, an denen der Haushalt erkannt
  wird
- [Rechnungsläufe](finances/invoice-runs.md) -- die Versicherung mit der
  Jahresrechnung abrechnen
- [Gruppen](../administration/groups.md) -- einer Kassiererin oder einem
  Kassierer Zugriff auf dieses Modul geben

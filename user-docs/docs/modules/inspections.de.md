# Begehungen {#inspections}

Ein- oder mehrmals im Jahr geht der Vorstand über die Anlage und prüft,
ob jede Parzelle den Gesetzen und den Regeln des Vereins entspricht.
Parcella hält jede Begehung fest: wer dabei war, was du sehen konntest,
und eine rote, gelbe oder grüne Bewertung für jeden Punkt der
Checkliste deines Vereins. Du kannst nach roten Bewertungen filtern,
siehst, welche Parzellen in einer Runde noch offen sind, und vergleichst
jede Begehung mit der vorherigen derselben Parzelle.

!!! info "Wer das nutzen kann"
    - Der Modulschalter ist **Parzellenbegehungen** unter
      **Administration → Module ein- und ausschalten**. Er ist
      standardmäßig **an**.
    - Die Rollen **Vorstand** und **Administrator** sowie Mitglieder
      einer Gruppe mit **Voller Zugriff auf jedes Modul** können alles.
    - Alle anderen brauchen das Recht **Begehungen** in einer
      ihrer [Gruppen](../administration/groups.md):
        - *Lesen*: Begehungen, Runden und den Vergleich sehen;
        - *Schreiben*: Runden anlegen, Begehungen erfassen und ändern,
          Runden abschließen und wieder öffnen;
        - *Löschen*: Begehungen und leere Runden löschen.
    - Die **Checkliste** richten Administratoren ein, siehe
      [Eigene Felder](../administration/custom-fields.md).
    - Mitglieder sehen die Ergebnisse von Begehungen in Parcella nie.

## Die Checkliste {#the-checklist}

Jeder Verein prüft andere Dinge, deshalb richtest du die Checkliste
selbst ein. Öffne **Administration → Eigene Felder** und wähle
**Checkliste Begehung** (oder klicke in der Liste der Begehungen auf
**Checkliste bearbeiten**).

Die Checkliste ist anfangs leer; du legst jeden Punkt selbst an. Wähle
den Feldtyp, der zu dem passt, was du festhalten willst:

| Du willst festhalten | Feldtyp | Beispiel |
|---|---|---|
| Eine Note von gut bis schlecht | **Ampel (rot/gelb/grün)** | Kleingärtnerische Nutzung |
| Etwas gefunden oder nicht, und auch, ob du es überhaupt geprüft hast | **Auswahl** mit den Werten „ja“ und „nein“ -- bleibt sie auf „–“, ist der Punkt nicht geprüft | Neophyten und Koniferen; Mehr als eine Laube; Hecken und Zäune vorschriftsmäßig |
| Etwas, das nur zählt, wenn etwas anderes da ist | **Gruppe (Ja/Nein mit Unterfeldern)** | Pool vorhanden → zu groß |
| Eine Bemerkung | **Langer Text** | Bemerkungen zur Laube |

Die **Gesamtbewertung** einer Begehung folgt der schlechtesten Ampel;
mit einer einzigen Ampel wie „Kleingärtnerische Nutzung“ folgt sie also
genau dieser. Du kannst sie jederzeit von Hand ändern.

!!! tip
    Ein archivierter Punkt erscheint bei neuen Begehungen nicht mehr,
    die bisherigen Bewertungen bleiben aber erhalten und kommen zurück,
    wenn du ihn wiederherstellst.

## Liste der Begehungen {#inspection-list}

![Liste der Begehungen](../assets/screenshots/inspections/list.png)

Öffne **Begehungen** im Menü. Die neuesten stehen oben.

| Feld / Knopf | Was es macht |
|---|---|
| **Runden** | Öffnet [Runden](#rounds). |
| **Checkliste bearbeiten** | Öffnet die Checkliste in den eigenen Feldern. Nur für Administratoren. |
| **Neue Begehung** | Öffnet [Eine Begehung erfassen](#recording-an-inspection). Braucht *Schreiben*. |
| **Alle Runden** | Nur die Begehungen einer Runde. |
| **Alle Parzellen** | Nur die Begehungen einer Parzelle. |
| **Von** / **Bis** | Nur Begehungen an oder zwischen diesen Tagen. |
| **Jede Gesamtbewertung** | Nur Begehungen mit roter, gelber oder grüner Gesamtbewertung. |
| **– eigenes Feld –** | Wähle einen Punkt der Checkliste, dann einen Wert: bei einer Ampel **Rot**, **Gelb** oder **Grün**, sonst „ausgefüllt“ / „leer“. |
| **Filtern** / **Zurücksetzen** | Wendet die Filter an oder löscht alle. |

| Spalte | Was sie zeigt |
|---|---|
| **Datum** | Der Tag der Begehung, verlinkt auf ihre Seite. |
| **Parzelle** | Die begangene Parzelle. |
| **Runde** | Die Runde, falls es eine gibt. |
| **Gesamtbewertung** | Rot, gelb oder grün. |
| Eine Spalte je Ampel-Punkt | Die Bewertung dieses Punkts. |

## Runden {#rounds}

![Runden](../assets/screenshots/inspections/rounds.png)

Eine Runde ist eine Begehung aller Parzellen, zum Beispiel
„Frühjahrsbegehung 2027“. **Begehungen → Runden** zeigt sie, offene
zuerst, mit der Zahl der schon begangenen Parzellen. Unter **Neue
Runde** gibst du einen **Namen** und auf Wunsch das Datum ein, an dem
sie **Geplant am** ist, und klickst auf **Anlegen**.

### Die Seite einer Runde {#a-rounds-page}

![Die Seite einer Runde](../assets/screenshots/inspections/round.png)

Die Seite zeigt „*n* von *m* Parzellen begangen“; gezählt werden alle
aktiven Parzellen.

| Teil | Was er macht |
|---|---|
| **Noch offen** | Aktive Parzellen ohne Begehung in dieser Runde. **Jetzt begehen** öffnet eine neue Begehung mit Runde und Parzelle schon ausgefüllt. |
| **Begangen** | Die in dieser Runde begangenen Parzellen mit Datum und Gesamtbewertung, verlinkt auf die Begehung. |
| **Runde bearbeiten** | **Name**, **Geplant am** und **Notizen** ändern. Braucht *Schreiben*. |
| **Runde abschließen** / **Runde wieder öffnen** | Eine abgeschlossene Runde kann für neue Begehungen nicht gewählt werden und hat keine **Jetzt begehen**-Knöpfe. Ihre Begehungen bleiben, wie sie sind. |
| **Runde löschen** | Nur für eine Runde ohne Begehungen. Braucht *Löschen*. |
| **In der Liste zeigen** | Die Liste der Begehungen, gefiltert auf diese Runde. |

Gemeinschaftsflächen und gekündigte Parzellen zählen nicht als offen,
du kannst sie aber trotzdem begehen.

## Eine Begehung erfassen {#recording-an-inspection}

![Neue Begehung](../assets/screenshots/inspections/form.png)

Klicke auf **Neue Begehung** oder auf der Seite einer Runde auf **Jetzt
begehen**.

| Feld | Was du einträgst |
|---|---|
| **Parzelle** | Pflichtfeld. |
| **Datum** | Pflichtfeld; das heutige Datum ist vorausgefüllt. |
| **Runde** | Die Runde, oder „– keine Runde –“ für eine Begehung außerhalb einer Runde. Jede Parzelle kann pro Runde nur einmal begangen werden. |
| **Begangen von** | Wer dabei war. Dein Name ist vorausgefüllt; ergänze die anderen. |
| **Mitglied anwesend** | **Ja**, **Nein** oder **nicht erfasst**. |
| **Parzelle von innen gesehen** | **Ja**, **Nein** oder **nicht erfasst**: ob du die Parzelle von innen sehen konntest, nicht nur über den Zaun. |
| **Checkliste** | Die Punkte deines Vereins. Bei einer Ampel klickst du **Grün**, **Gelb** oder **Rot**, oder **–** für nicht bewertet. |
| **Gesamtbewertung** | Folgt der schlechtesten Bewertung der Checkliste, bis du selbst eine wählst. Bleibt sie leer, gilt die schlechteste Bewertung. |
| **Notizen** | Alles, was sonst festgehalten werden soll. |

Klicke auf **Speichern**. Fehlt etwas oder stimmt etwas nicht, zeigt das
Formular den Grund und behält deine Eingaben.

## Die Seite einer Begehung {#an-inspections-page}

![Eine Begehung mit Vergleich](../assets/screenshots/inspections/detail.png)

Die obere Karte zeigt die Parzelle (verlinkt), **Begangen von**,
**Mitglied anwesend**, **Parzelle von innen gesehen** und die
**Notizen**.

Die Karte **Checkliste** vergleicht diese Begehung mit der vorherigen
derselben Parzelle („Verglichen mit der Begehung vom …“, verlinkt). Es
gibt eine Spalte je Datum und eine Spalte **Veränderung**:

- **besser** / **schlechter**: eine Ampel ist hoch- oder runtergegangen;
- **unverändert**: derselbe Wert wie beim letzten Mal;
- **geändert**: ein anderer Wert (bei Punkten, die keine Ampel sind);
- **vorher nicht erfasst**: die vorherige Begehung hatte dafür keinen Wert.

Bei der ersten Begehung einer Parzelle steht dort „Keine frühere
Begehung dieser Parzelle“, und du siehst nur die Werte dieser Begehung.

**Bearbeiten** ändert die Begehung (braucht *Schreiben*); **Begehung
löschen** entfernt sie samt Checkliste endgültig (braucht *Löschen*).

Auf der Seite einer [Parzelle](parcels.md) zeigt die Karte **Letzte
Begehung** Datum und Gesamtbewertung der neuesten Begehung und verlinkt
auf **Alle Begehungen dieser Parzelle**.

## Siehe auch {#related}

- [Eigene Felder](../administration/custom-fields.md)
- [Parzellen](parcels.md)
- [Rollen, Gruppen und Berechtigungen](../getting-started/roles-and-permissions.md)

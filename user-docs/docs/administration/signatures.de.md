# Unterschriften

Mit **Unterschriften** schickt Parcella ein Dokument wie eine
E-Mail-Einwilligung, einen Mitgliedsantrag oder einen Pachtvertrag an
ein Mitglied oder einen Bewerber zur elektronischen Unterschrift. Das
Dokument kommt per E-Mail, schon mit den Daten der Person ausgefüllt.
Sobald es unterschrieben ist, legt Parcella die unterschriebene PDF ab
und übernimmt, was die Person eingetragen hat.

Das Unterschreiben selbst läuft in einem eigenen Signaturdienst.
Parcella arbeitet mit **DocuSeal** (selbst gehostet oder in der Cloud;
die kostenlose Community Edition reicht).

Ohne Signaturdienst ändert sich nichts: Es gibt nirgends einen Button,
und du setzt Häkchen oder die **E-Mail-Einwilligung** wie bisher von
Hand.

!!! info "Wer das nutzen kann"
    Einrichten: Administratoren. Ein Dokument senden: alle, die
    Mitglieder bearbeiten dürfen (bei Bewerbern: Bewerber).

## Einrichten {#setting-it-up}

1. Schalte das Modul **Unterschriften** unter
   [Module ein- und ausschalten](modules.md) ein.
2. Leg in DocuSeal ein **API-Token** an (Einstellungen → API).
3. Öffne in Parcella **Administration → Integrationen → Unterschriften**,
   wähl **DocuSeal** und füll aus:

    | Feld | Was du einträgst |
    |---|---|
    | **DocuSeal-Adresse** | Die öffentliche Adresse von DocuSeal, die aus seinen E-Mails, z. B. `https://sign.example.org`. |
    | **API-Token** | Das Token aus Schritt 2. |
    | **Webhook-Secret** | Siehe Schritt 4. |

4. Die Karte zeigt jetzt die **Webhook-Adresse**. Öffne in DocuSeal
   Einstellungen → Webhooks, leg einen Webhook mit dieser Adresse an und
   hak die Ereignisse `form.completed` und `submission.completed` an (gern
   auch `form.declined` und `submission.expired`). Kopier sein **HMAC-Secret** (beginnt mit
   `whsec_`) in **Webhook-Secret** und klick **Speichern**.
5. Klick **Verbindung testen**.

DocuSeal schickt seine E-Mails in der Sprache, die in seinen eigenen
Kontoeinstellungen eingestellt ist.

## Dokumente {#documents}

Jedes Dokument wird zweimal eingerichtet: einmal in DocuSeal, wo du die
PDF hochlädst und ihre Felder platzierst (Name, Adresse, Unterschrift
…), und einmal in Parcella, wo du festlegst, welche Parcella-Daten
welches Feld füllen.

Klick unter **Integrationen → Unterschriften → Dokumente** auf
**Dokument hinzufügen**:

1. **Vorlage im Signaturdienst**: Wähl die DocuSeal-Vorlage und klick
   **Felder laden**.
2. **Name in Parcella**: So heißt das Dokument in der Auswahl.
3. **Kann gesendet werden an**: **Mitglieder**, **Bewerber** oder
   **Mitglieder und Bewerber**.
4. **Felder**: Wähl für jedes Feld der Vorlage die **Parcella-Daten**,
   die es füllen -- Vorname, Nachname, vollständiger Name,
   E-Mail-Adresse, Telefonnummer, Geburtsdatum, Straße, PLZ, Ort oder
   Parzellennummer(n) -- oder lass es **– nicht befüllt –**.
   Unterschriftsfelder stehen nicht in der Liste; die füllt immer die
   Person selbst aus.
5. **Die Unterschrift setzt die E-Mail-Einwilligung**: Hak das bei einem
   Einwilligungsformular an.
6. **Speichern**.

**Archivieren** nimmt ein Dokument aus der Auswahl; bereits gesendete
Dokumente behalten ihren Verlauf. **Wiederherstellen** holt es zurück. **Löschen**
(der Papierkorb) entfernt ein Dokument endgültig, mit allen Versendungen:
Die verschwinden von den Karten der Mitglieder und Bewerber. Bereits in
der Cloud abgelegte Dateien bleiben dort. Parcella fragt vorher nach und
sagt, wie viele Versendungen mitgehen.

## Formulare aus einer Markdown-Datei {#forms-from-a-markdown-file}

Statt ein Formular in DocuSeal zu bauen, kannst du es als
**Markdown-Datei** schreiben (`.md`, mit jedem Texteditor), mit
Platzhaltern. Parcella setzt den Briefkopf des Vereins dazu, und du lädst
nur das fertige PDF in DocuSeal hoch: Felder setzt du dort nie.

1. Leg die Datei im **Vorlagen-Ordner** deines Cloud-Speichers ab. Den
   Ordner wählst du frei auf der Karte Unterschriften -- tipp ihn ein oder
   klick auf **Durchsuchen…** und wähl ihn aus (Standard:
   **Signature templates**). Ohne Cloud-Speicher bewahrt Parcella die
   Dateien selbst auf: Nimm **Formular hochladen (.md)** auf der Seite
   des Formulars. Das Hochladen klappt auch mit Cloud-Speicher; eine
   Datei mit gleichem Namen wird ersetzt.
2. Schreib den Text und setz Platzhalter, wo das Formular Daten braucht:

    | Platzhalter | Gefüllt mit |
    |---|---|
    | `{{first_name}}`, `{{last_name}}`, `{{full_name}}` | dem Namen der Person |
    | `{{email}}`, `{{phone}}`, `{{date_of_birth}}` | Kontaktdaten, Geburtsdatum |
    | `{{street}}`, `{{postal_code}}`, `{{city}}` | der Adresse |
    | `{{signature}}`, `{{date}}` | Unterschrift und Datum |
    | `{{confirm}}` | einem Kästchen, das die Person ankreuzen muss, um zu unterschreiben; schreib daneben, was sie bestätigt |
    | `{{board_signature}}`, `{{board_date}}` | der Unterschrift des Vorstands, nach der Person |
    | `{{board_name}}` | dem Namen des Vorstandsmitglieds, das unterschreibt (siehe [Mehrere Vorstandsmitglieder](#several-board-members)) |
    | `{{board_signature_2}}`, `{{board_date_2}}`, `{{board_name_2}}`, … | einem zweiten Vorstandsmitglied und so weiter (siehe [Mehrere Vorstandsmitglieder](#several-board-members)) |

    Nach einem Doppelpunkt geht eine Breite: `{{street:9cm}}`. Daten werden als
    `02.01.2027` gedruckt.

    Im Pächterblock eines Pachtvertrags schließen sich die Lücken nach kurzen
    Angaben beim Senden. Überall sonst bleibt die Breite, wie sie ist: Nimm
    eine kleine, wo die Angabe kurz ist, zum Beispiel `{{plot_number:1cm}}`.

3. Klick unter **Integrationen → Unterschriften → Dokumente** auf
   **Formular aus einer Markdown-Datei**. Die Seite nummeriert ihre
   Schritte: Lade die Datei hoch (Schritt 1; überspring ihn, wenn sie schon
   im Ordner liegt), wähl sie dann aus, gib dem Formular einen Namen und
   speichere (Schritt 2). Eine gerade hochgeladene Datei ist schon
   ausgewählt. Hak **Der Vorstand unterschreibt mit** an, wenn die Datei
   `{{board_signature}}` hat; der Vorstand unterschreibt mit der
   **Vorstands-E-Mail (für Unterschriften)** aus den
   [Einstellungen](settings.md).
4. Unter **Formular für DocuSeal** (Schritte 3 bis 5 auf der Seite):
   **PDF für DocuSeal herunterladen**, in DocuSeal als neue Vorlage hochladen und so lassen: keine Felder, und
   nicht aus DocuSeal verschicken (sie hat keine Felder, die Person könnte
   nichts ausfüllen). Lade danach die Seite in Parcella neu, wähl die
   Vorlage unter **DocuSeal-Vorlage (das hochgeladene PDF)** und klick auf
   **Ich habe es hochgeladen**. Diese Liste zeigt die Vorlagen in DocuSeal,
   nie deine `.md`-Dateien; eine Vorlage, deren Name die Version des PDFs
   enthält, ist schon ausgewählt.
5. Verschick es aus Parcella, über die Karte **Unterschriften** eines
   Mitglieds oder Bewerbers. Jede Versendung bekommt ihre eigene Kopie der
   Vorlage mit den Feldern darauf.

Beim Senden werden die Daten der Person eingetragen, und was sie ändert,
kommt zurück, wie bei jedem Dokument.

**Wenn du die Datei änderst**, zeigt Parcella auf der Karte Unterschriften
neben dem Dokument **hochladen nötig** und auf der Seite des Dokuments, was
sich geändert hat (neue, entfernte, verschobene Felder oder nur Text). Bis du
das neue PDF hochlädst, wird die bisherige Version gesendet, sodass nie eine
halbfertige Änderung rausgeht.

### Mehrere Vorstandsmitglieder {#several-board-members}

Müssen zwei oder mehr Vorstandsmitglieder gemeinsam unterschreiben, gib
jedem einen Platz im Formular, lückenlos nummeriert (bis 9):

```
| Datum            | Name             | Für den Vorstand      |
|------------------|------------------|-----------------------|
| {{board_date}}   | {{board_name}}   | {{board_signature}}   |
| {{board_date_2}} | {{board_name_2}} | {{board_signature_2}} |
```

Trag unter **Vorstands-E-Mail (für Unterschriften)** in den
[Einstellungen](settings.md) die Adressen aller ein, die für den Vorstand
unterschreiben dürfen, mit Komma getrennt.

- **Mehr Adressen als Plätze:** Wer das Dokument sendet, wählt unter **Wer
  unterschreibt für den Vorstand?** aus, wer unterschreibt. Das geht auf der
  Karte eines Mitglieds oder Bewerbers, in einem Vorgang und beim
  Pachtvertrag gleich.
- **So viele Adressen wie Plätze:** Es gibt nichts auszuwählen, alle
  unterschreiben.
- **Weniger Adressen als Plätze:** Parcella sendet das Dokument nicht und
  sagt das.

Die Plätze folgen der Reihenfolge der Adressen in den Einstellungen: Die
erste ausgewählte Person bekommt `{{board_signature}}`, die nächste
`{{board_signature_2}}`. Jede bekommt ihre eigene E-Mail von DocuSeal, alle
gleichzeitig, sobald die Person (oder alle Pächter) unterschrieben hat, und
jede hat ihr eigenes Datum. Das Dokument ist abgeschlossen, wenn alle
unterschrieben haben.

`{{board_name}}` druckt den Namen des Mitglieds mit dieser Adresse. Hat sie
kein Mitglied oder mehr als eines, muss die Person ihren Namen vor dem
Unterschreiben eintippen.

## Pachtverträge {#leases}

Ein Pachtvertrag ist **ein Vertrag für alle Pächter einer Parzelle**: 1, 2
oder mehr Personen, gemeinsam haftend, danach der Vorstand. Schreib ihn als
Formular (siehe oben) mit der Art **Pachtvertrag (alle Pächter einer
Parzelle)** und setz, was jeder Pächter ausfüllt und unterschreibt, in einen
Block:

```
{{#leaseholders}}
**Pächter:** {{full_name}}, **geboren** {{date_of_birth}}

**Anschrift:** {{street}}, {{postal_code}} {{city}}, **Telefon:** {{phone}}

{{confirm}} Ich habe den Vertrag gelesen und weiß, dass ich gemeinsam mit den
anderen Pächtern für die gesamte Pacht hafte.

{{signature}} {{date}}
{{/leaseholders}}

Für den Verein: {{board_signature}} {{board_date}}
```

Das PDF reserviert für diesen Block **Pächter-Plätze** (Standard 6), auf dem
Papier unsichtbar. Jeder Versand füllt genau so viele Plätze, wie es Pächter
gibt; der Rest bleibt leer.

Du kannst den Block mehrmals verwenden, zum Beispiel oben für die Angaben
aller Pächter und am Ende für die Unterschriften:

```
{{#leaseholders}}

| Pächter | Datum | Unterschrift |
|---|---|---|
| {{full_name:5cm}} | {{date:2.5cm}} | {{signature:6cm}} |

{{/leaseholders}}
```

- **Tabellen:** Setz die ganze Tabelle in den Block, nie den Block in eine
  Tabelle.
- **Nicht einrücken:** Fang jede Zeile am linken Rand an. Zeilen, die um vier
  oder mehr Leerzeichen eingerückt sind, werden als Code gedruckt.

Die Seite des Formulars meldet beide Fehler.

Außerhalb des Blocks kann ein Pachtvertrag auch Daten der Parzelle drucken.
Die Unterzeichnenden können sie nicht ändern:

| Platzhalter | Druckt |
|---|---|
| `{{plot_number}}` | die Parzellennummer |
| `{{plot_area}}` | die Fläche der Parzelle, nur die Zahl: schreib `{{plot_area}} m²` |
| `{{lease_start}}` | den Pachtbeginn: das Übergabedatum oder bei einer bestehenden Pacht das **Seit**-Datum der Pächter auf der Seite der Parzelle |
| `{{deposit}}` | die Kaution mit Währung, z. B. 250,00 € (siehe [Kaution](../modules/parcels.md#deposit)) |
| `{{agreements}}` | die individuellen Vereinbarungen für diesen einen Vertrag (siehe [Individuelle Vereinbarungen](#special-agreements)) |

Druckt das Formular die Fläche oder den Pachtbeginn und Parcella hat den Wert
nicht, wird der Vertrag nicht gesendet und Parcella sagt, warum. Das gilt auch,
wenn die **Seit**-Daten der Pächter verschieden sind: Parcella kann nicht
wissen, welches der Vertrag meint.

**Senden:**

- **Vor einer Übergabe**, bei [Parzelle zuweisen](../modules/applicants.md#assign-a-parcel):
  Die Karte **Pachtvertrag** schickt ihn an den Bewerber und die gewählten
  Mitbewerber, danach an den Vorstand.
- **Für eine bestehende Pacht**, auf der Seite der Parzelle: Die Karte
  **Pachtvertrag** schickt ihn an die aktuellen und künftigen Pächter,
  danach an den Vorstand.

Jeder bekommt eine eigene E-Mail mit dem ganzen Vertrag und unterschreibt
selbst:

- **Eigene E-Mail-Adresse:** Jeder Pächter braucht eine. Fehlt eine oder haben
  zwei Personen dieselbe, sendet Parcella den Vertrag nicht und sagt das.
- **Telefonnummer:** Steht `{{phone}}` im Block, kann niemand unterschreiben,
  ohne eine einzutragen.
- **Gelesen:** Steht `{{confirm}}` im Block, kann niemand unterschreiben, ohne
  den Satz daneben anzukreuzen.

Alle Pächter unterschreiben gleichzeitig; der Vorstand bekommt die E-Mail
erst, wenn alle unterschrieben haben. Was jeder Pächter einträgt, geht in
**seinen eigenen** Mitgliedsdatensatz (bei Bewerbern: bei Parzelle zuweisen),
und der unterschriebene Vertrag wird einmal abgelegt, im Ordner der Parzelle
für die neuen Pächter.

### Individuelle Vereinbarungen {#special-agreements}

Etwas gilt nur für diesen einen Pachtvertrag, zum Beispiel ein Baum, der
bleiben darf, oder eine Kaution? Trag es auf der Seite der Parzelle in der
Karte **Individuelle Vereinbarungen** ein (siehe
[Parzellen](../modules/parcels.md#special-agreements)), bei einer Übergabe in
der Vorschau von **Parzelle zuweisen**. Danach sendest du den Pachtvertrag:

- `{{agreements}}` druckt, was zu Beginn der Pacht gilt, alle lesen es also
  vor dem Unterschreiben. Hat eine Vereinbarung ein Enddatum, steht es dabei.
- Ohne Vereinbarungen steht im Vertrag „Keine.“
- Platz ist für etwa acht Zeilen. Passen die Vereinbarungen nicht, sendet
  Parcella den Vertrag nicht und sagt es dir: Kürze sie oder leg sie in eine
  Anlage.
- Fehlt `{{agreements}}` im Formular, obwohl die Parzelle Vereinbarungen hat,
  warnt dich die Karte **Pachtvertrag**.

Im Formular gehört der Platzhalter in eine eigene Zeile.

## Ein Dokument senden {#sending-a-document}

Auf der Seite eines Mitglieds die Karte **Unterschriften** (auch über den
Button **Zur Unterschrift senden** neben **E-Mail-Einwilligung**), auf
der Seite einer Bewerbung ebenfalls die Karte **Unterschriften**:

1. Wähl das **Dokument**.
2. Bei einem Mitglied mit mehreren Adressen wähl die **E-Mail-Adresse**.
3. Klick **Zur Unterschrift senden**.

DocuSeal schickt das Dokument per E-Mail an die Person. Die
vorausgefüllten Werte lassen sich dort noch korrigieren. Die Karte
listet jedes gesendete Dokument mit seinem Status: **Gesendet**,
**Unterschrieben**, **Abgelehnt** oder **Abgelaufen**.

Bleibt ein Dokument auf **Gesendet**, obwohl alle unterschrieben haben,
klick auf **Status prüfen**: Parcella fragt bei DocuSeal nach, setzt den
Status und legt das unterschriebene PDF ab. Der Knopf steht auf der Seite
des Mitglieds, des Bewerbers oder (bei einem Pachtvertrag) der Parzelle.
Brauchst du ihn öfter, prüf Adresse, Secret und Ereignisse des Webhooks
unter [Einrichten](#setting-it-up).

## Wenn es unterschrieben ist {#when-its-signed}

- **Die unterschriebene PDF und das Prüfprotokoll werden abgelegt**: im
  Parzellenordner des Mitglieds in der Cloud. Bei einem Mitglied ohne
  genau einen Parzellenordner oder bei einem Bewerber landen sie in einem
  Unterordner des **Ergebnis-Ordners in der Cloud (unterschriebene
  Dokumente)** (Integrationen → Unterschriften; eintippen oder mit
  **Durchsuchen…** auswählen). Ist der Ordner leer oder gibt es keinen
  Cloud-Speicher, bleiben sie nur in Parcella. In jedem Fall öffnest du sie über die Karte
  (**Unterschriebenes Dokument**, **Prüfprotokoll**).
- Die **E-Mail-Einwilligung** wird eingeschaltet, wenn das Dokument so
  eingerichtet ist.
- **Was die Person eingetragen hat, kommt zurück:**
    - Leere Felder des Mitglieds werden gefüllt.
    - Ein Wert, der von dem in Parcella abweicht, steht auf der Karte,
      z. B. eine neue E-Mail-Adresse, mit **Übernehmen** und
      **Ignorieren**. Ohne dich wird nichts überschrieben.
    - Bei einem Bewerber stehen die Werte unter
      **Aus unterschriebenen Dokumenten** und gehen in die
      Mitgliedsdaten, wenn du
      [eine Parzelle zuweist](../modules/applicants.md#assign-a-parcel).
      Wurden mehrere Dokumente unterschrieben, gilt das neueste.

Schlägt das Ablegen fehl (zum Beispiel weil die Cloud nicht erreichbar
ist), steht das auf der Karte. Das unterschriebene Original bleibt in
DocuSeal.

## In einem Vorgang {#in-a-process}

Ein Häkchen in einem [Vorgang](../modules/processes.md#moving-on) kann auf
eine Unterschrift warten: Wähl in der Vorlage unter
**Angehakt, sobald dieses Dokument unterschrieben ist** ein Dokument. Die
Vorgangsseite hat dann neben diesem Häkchen einen Button
**Zur Unterschrift senden**. Sobald das Dokument unterschrieben ist, wird
das Häkchen gesetzt, und fehlt in der Stufe sonst nichts, geht der
Vorgang von selbst weiter.

## Siehe auch {#related}

- [Integrationen](integrations.md) -- die anderen Verbindungen
- [Mitglieder](../modules/members.md) -- E-Mail-Einwilligung
- [Bewerber](../modules/applicants.md) -- eine Parzelle zuweisen

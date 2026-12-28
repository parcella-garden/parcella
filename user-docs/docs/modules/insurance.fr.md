# Assurances {#insurance}

!!! note "Traduction automatique"
    Cette page a été traduite automatiquement de l'anglais et n'a pas encore été relue. En cas de doute, la version anglaise fait foi (changez de langue en haut de la page).

Le module des assurances indique quelles assurances chaque parcelle a
souscrites par l'association -- assurance accident, assurance des biens ou
toute autre assurance que votre association propose -- et les facture
**d'avance** avec la facture annuelle. Vous créez vous-même les assurances et
leurs forfaits. Le contrat d'une parcelle se poursuit chaque année jusqu'à ce
que vous le changiez ou le résiliiez.

!!! info "Qui peut l'utiliser"
    Les membres du bureau et les administrateurs ont toujours un accès
    complet. Les autres utilisateurs ont besoin d'un groupe qui accorde
    des droits sur **Assurance** (voir
    [Groupes](../administration/groups.md)) :

    - **Lecture** -- voir toutes les pages du module et télécharger
      l'export CSV.
    - **Écriture** -- modifier les assurances, forfaits, prix et contrats.
    - **Suppression** -- supprimer des assurances, forfaits, prix et
      contrats saisis par erreur.

    Le module s'active avec **Gestion des assurances** sous
    [Activer et désactiver les modules](../administration/modules.md).
    Il est activé par défaut.

Vous trouvez le module dans la navigation sous **Assurance**, avec les
entrées **Aperçu**, **Parcelles**, **Configuration** et **Évaluation**.

## Comment ça marche {#how-it-works}

1. Sous [Configuration](#configuration), vous ajoutez vos assurances, leurs
   forfaits et leurs prix.
2. Sur la [page d'assurance d'une parcelle](#parcel-insurance-page), vous
   ajoutez un contrat : un forfait et une date de début. Une cotisation
   générale n'a pas besoin de contrats.
3. La [série de factures](finances/invoice-runs.md) annuelle facture
   l'assurance de l'année **suivante**.

**Payé d'avance.** La série de factures pour 2026 facture l'eau,
l'électricité et les heures de travail de 2026, mais l'assurance de **2027**.
Si le premier contrat d'une parcelle commence en cours d'année, p. ex. en mai
2027, cette année est ajoutée au prix plein à la facture annuelle suivante.

**Changements uniquement au 1er janvier.** Une année commencée est payée : un
autre forfait, ou l'absence d'assurance, s'applique donc toujours à partir du
1er janvier.

**Nouveaux locataires.** Un contrat appartient à la parcelle et se poursuit
quand ses locataires changent ; l'ancien locataire a payé toute l'année. La
parcelle est alors marquée **À vérifier** jusqu'à ce que vous corrigiez ou
confirmiez le contrat.

### Comment le coût est calculé {#how-the-cost-is-calculated}

Vous choisissez le **Calcul du prix** de chaque forfait :

| Calcul du prix | Ce que paie une parcelle |
|---|---|
| **Montant fixe par parcelle** | Le prix, une fois par parcelle avec ce forfait. |
| **Montant fixe par personne** | Le prix pour chaque personne cochée comme couverte. |
| **Par foyer, plus personnes supplémentaires** | Le prix une fois, si au moins une personne du foyer est cochée comme couverte, plus le **Prix par personne supplémentaire** pour chaque personne cochée hors du foyer. |
| **Cotisation générale (répartie également entre toutes les parcelles)** | Une part égale du total que vous saisissez. Toutes les parcelles louées la paient, sans contrat. |

**Exemple :** un couple vivant à la même adresse et un colocataire vivant
ailleurs sont couverts. À 20,00 par personne, ils paient 3 × 20,00 =
**60,00**. À 20,00 par foyer et 8,00 par personne supplémentaire, ils paient
20,00 + 1 × 8,00 = **28,00**.

**Cotisation générale :** utilisez-la si l'association a une seule police
pour tout le monde. Avec un total de 500,00 et 100 parcelles louées, chacune
paie 5,00. Saisissez-la avant d'établir les factures annuelles : elle est
facturée une fois par an, avec la première série que vous finalisez.

Une personne qui a quitté la parcelle ou l'association n'est plus comptée à
partir de l'année suivante.

### Qui compte comme foyer {#who-counts-as-the-household}

Parcella regarde les locataires actuels de la parcelle -- les personnes
dont le bail est en cours et dont l'adhésion n'est ni terminée ni
supprimée -- et compare leurs adresses (rue, code postal et ville ; les
majuscules et espaces superflus n'ont pas d'importance).

- Le plus grand groupe de locataires partageant la même adresse est le
  **foyer**. Si deux groupes ont la même taille, le premier trouvé
  l'emporte.
- Tous les autres sont listés comme **autres membres de la parcelle**,
  qui peuvent être assurés en plus au prix par personne supplémentaire.
- Un locataire sans adresse enregistrée ne forme jamais de foyer avec
  personne, même avec un autre locataire lui aussi sans adresse.
- Une parcelle avec un seul locataire : cette personne est le foyer,
  avec ou sans adresse.

!!! tip "Gardez des adresses cohérentes"
    « 5 rue Principale » et « 5 r. Principale » sont des adresses
    différentes pour Parcella. Si un couple apparaît comme foyer plus
    « autre membre de la parcelle », vérifiez l'orthographe dans les
    deux fiches membres.

Pour un nouveau contrat, le foyer est coché comme couvert. Ensuite, ce sont
les coches qui comptent, pas les adresses : une personne arrivée plus tard
n'est pas couverte tant que vous ne la cochez pas.

## Aperçu {#overview}

![Aperçu](../assets/screenshots/insurance/overview.png)

| Champ / bouton | Ce qu'il fait |
|---|---|
| Sélecteur d'année (en haut à droite) | Affiche tous les chiffres pour une autre année. Au départ, il montre l'année la plus récente qui a des prix, mais jamais une année passée. |
| Avertissement sur les nouveaux locataires | Combien de parcelles sont marquées **À vérifier**. **Afficher** ouvre la [liste des parcelles](#parcels) avec celles-ci uniquement. |
| Avertissement sur les prix | Combien de contrats n'ont pas de prix pour l'année ou une année antérieure. Ils ne sont pas facturés. |
| Une tuile par assurance | Nombre de parcelles assurées et somme de leurs coûts, y compris une cotisation générale. Une parcelle où seules des personnes supplémentaires sont couvertes ne compte pas comme assurée. |
| **Configuration**, **Gérer les parcelles**, **Rapport annuel** | Ouvrent les pages décrites ci-dessous. |

## Parcelles {#parcels}

![Parcelles](../assets/screenshots/insurance/parcels-list.png)

**Assurance → Parcelles** liste toutes les parcelles actives avec leurs
contrats et leurs coûts pour une année. Les parcelles résiliées sont listées
aussi, marquées **résilié**, car la fin d'un bail n'annule pas d'elle-même le
contrat d'assurance.

| Champ / colonne | Ce qu'il fait |
|---|---|
| Année | L'année affichée. |
| Filtre d'assurance | Toutes les parcelles, celles avec ou sans une certaine assurance, ou celles avec un certain forfait. |
| **Seulement à vérifier** | Seulement les parcelles marquées **À vérifier**. |
| **Parcelle** | Numéro de parcelle, avec un lien vers sa page d'assurance. Cliquez sur l'en-tête pour trier. |
| Une colonne par assurance | Le forfait. « (+1) » est le nombre de personnes supplémentaires. Un symbole d'avertissement signifie que le forfait n'a pas encore de prix. |
| **Coût total** | Le total de la parcelle pour l'année. Cliquez sur l'en-tête pour trier. |
| **Somme** | Parcelles assurées par assurance et coût total des parcelles listées. |

## Page d'assurance d'une parcelle {#parcel-insurance-page}

![Page d'assurance d'une parcelle](../assets/screenshots/insurance/detail.png)

Une carte par assurance, avec les contrats de la parcelle, le plus récent en
premier. **Précédent** et **Suivant** parcourent les parcelles dans l'ordre
de leurs numéros (++ctrl+left++ et ++ctrl+right++).

**Ajouter un contrat :** choisissez le **Forfait** et le **Début**, cochez les
personnes couvertes si le prix dépend des personnes, puis cliquez sur
**Ajouter le contrat**.

| Champ / bouton | Ce qu'il fait |
|---|---|
| **Corriger ou confirmer** | Modifie le forfait, le début ou les personnes couvertes du contrat en cours et retire la marque **À vérifier**. Une fois le contrat sur une facture finalisée, seules les personnes peuvent être modifiées. |
| **Changer ou résilier** | Un autre forfait, ou **Aucune assurance (résilier)**, à partir du 1er janvier de l'année saisie. Les personnes couvertes sont reprises. |
| **Annuler la résiliation** | Le contrat résilié se poursuit. |
| **Supprimer (erreur de saisie)** | Supprime un contrat qui n'a jamais été facturé. S'il en remplaçait un autre, celui-ci se poursuit. |
| **Total {year}** | Le coût de la parcelle pour l'année, toutes assurances comprises. |

## Configuration {#configuration}

![Configuration](../assets/screenshots/insurance/configuration.png)

Ajoutez une assurance avec **Ajouter l'assurance**, puis ses forfaits avec
**Ajouter le forfait**. Le bouton avec la coche dans une ligne enregistre ses
modifications.

| Champ / bouton | Ce qu'il fait |
|---|---|
| Sélecteur d'année (en haut à droite) | L'année à partir de laquelle s'appliquent les prix saisis. |
| **Forfait** | Le nom du forfait. |
| **Calcul du prix** | Comment le prix est facturé. Voir [Comment le coût est calculé](#how-the-cost-is-calculated). |
| **Prix à partir de {year}** | Ce que coûte le forfait par an : par parcelle, personne ou foyer, ou le total d'une cotisation générale. Si le prix date d'une année antérieure, celle-ci est indiquée en dessous. |
| **Prix par personne supplémentaire** | Seulement pour **Par foyer, plus personnes supplémentaires**. |
| **Ordre de tri** | Le plus petit nombre d'abord, puis par nom. |
| Bouton flèche | Retire le prix de cette année ; le précédent s'applique à nouveau. |
| Bouton corbeille | Supprime le forfait ou l'assurance. Impossible tant que des parcelles ont des contrats correspondants, même passés, ou si une cotisation générale a déjà été facturée. |

!!! tip "Prix d'une nouvelle année"
    Si l'assureur change ses prix, sélectionnez la nouvelle année et
    saisissez-les avant d'établir les factures annuelles. Si rien ne change,
    vous n'avez rien à faire : le dernier prix reste valable.

## Rapport annuel {#annual-report}

![Rapport annuel](../assets/screenshots/insurance/evaluation.png)

**Assurance → Évaluation** liste tous les contrats d'une année avec leur coût,
et les cotisations générales avec leur total. Comparez-y les sommes avec la
facture de l'assureur. Vous pouvez filtrer par année, assurance et forfait,
et avec ou sans personnes supplémentaires. **Parcelles assurées** compte
chaque parcelle une fois, quel que soit son nombre de contrats.

**Export CSV** télécharge la liste telle qu'elle est filtrée, sous forme de
fichier séparé par des points-virgules avec virgule décimale.

## Voir aussi {#related}

- [Parcelles](parcels.md) -- baux et résiliation, qui déterminent qui
  apparaît sur la page d'assurance d'une parcelle
- [Membres](members.md) -- les adresses utilisées pour détecter le foyer
- [Séries de factures](finances/invoice-runs.md) -- facturer l'assurance
  avec la facture annuelle
- [Groupes](../administration/groups.md) -- donner à un trésorier
  l'accès à ce module

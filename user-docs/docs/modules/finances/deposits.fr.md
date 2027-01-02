# Cautions {#deposits}

Une caution est de l'argent que l'association garde pour ses locataires et rembourse après la location. Ce n'est pas une recette : elle n'apparaît ni dans le relevé comptable ni dans la liste de toutes les écritures.

!!! info "Qui peut l'utiliser"
    Le module **Cautions** doit être activé, voir [Modules](../../administration/modules.md) ; le module **Finances** n'est pas nécessaire. Il faut un droit sur **Finances** : lecture, écriture ou suppression.

## Liste des cautions {#list-of-deposits}

![Cautions](../../assets/screenshots/finances/deposits.png)

**Finances > Cautions** montre les cautions détenues, ce que les locataires doivent encore et ce qui est à rembourser, puis chaque caution non réglée. Le filtre **Statut** montre les autres. **Aucun paiement enregistré** signifie que la location est terminée sans paiement saisi : enregistrez-le s'il a eu lieu, sinon mettez le montant à 0 sur la parcelle.

## Demander le paiement {#requesting-the-payment}

Sur la carte **Caution** de la parcelle, cliquez sur **Demande de paiement**. Vous obtenez une lettre PDF avec le montant dû, le compte bancaire de l'association et la référence de paiement, un exemplaire par adresse. Parcella ne l'envoie pas.

## Enregistrer des paiements {#recording-payments}

Sur la même carte, ouvrez **Enregistrer un paiement** et choisissez **Reçu**, **Remboursé** ou **Retenu**. Les paiements partiels sont possibles ; vous ne pouvez pas rembourser plus que ce que l'association détient. Pour **Retenu**, la raison est obligatoire. Lors de l'[import d'un relevé](bank-accounts.md), les cautions du même montant sont proposées ; n'enregistrez alors pas le paiement une seconde fois ici.

Si vous retenez de l'argent pour une facture impayée, enregistrez-le aussi comme paiement de cette facture, sans compte. Alors seulement la facture est payée et le montant compte comme recette.

## Quand les locataires changent {#when-the-leaseholders-change}

L'ancienne caution reste sous **Anciennes cautions** jusqu'à son remboursement ; les nouveaux locataires ont la leur. Si une personne reste locataire, son ancienne caution n'est pas reprise : enregistrez-la comme remboursée, puis comme reçue sur la nouvelle.

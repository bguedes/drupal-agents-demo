# Résultats de l'évaluation de la recherche

Mesure du 31 décembre 2026 : recherche vectorielle seule, embeddings `text-embedding-bge-m3`, 6 extraits, contenus de
`data/jsonapi`, jeu `evals/recherche.json` (20 requêtes). Pour la refaire : `python scripts/evaluer_recherche.py`.

| | Recall | MRR | NDCG |
|---|---|---|---|
| **Moyenne** | **0,93** | **0,87** | **0,88** |

12 requêtes sur 20 sont parfaites. Définition des métriques et des notes : en tête de `scripts/evaluer_recherche.py`.

## Détail par requête

| Identifiant | Requête | Recall | MRR | NDCG |
|---|---|---|---|---|
| **cantine-quotient-1500** | Combien coûte la cantine pour un quotient familial de 1 500 euros ? | 1,00 | 0,50 | 0,80 |
| **piscine-fermeture** | La piscine est-elle ouverte demain ? | 1,00 | 1,00 | 0,91 |
| piscine-tarif-enfant | Combien coûte une entrée à la piscine pour un enfant ? | 1,00 | 1,00 | 1,00 |
| **passeport-delai** | Combien de temps faut-il pour obtenir un passeport ? | 1,00 | 0,50 | 0,80 |
| **encombrants-collecte** | Comment se débarrasser d'un vieux canapé ? | 1,00 | 1,00 | 0,95 |
| carte-resident-2027 | Combien coûtera la carte résident annuelle si je l'achète en février 2027 ? | 1,00 | 1,00 | 1,00 |
| acte-naissance-gratuit | Est-ce que je dois payer pour obtenir un acte de naissance ? | 1,00 | 1,00 | 1,00 |
| inscription-ecole-pieces | Quelles pièces faut-il pour inscrire mon enfant à l'école ? | 1,00 | 1,00 | 1,00 |
| nuit-de-la-lecture | C'est quand la Nuit de la lecture ? | 1,00 | 1,00 | 1,00 |
| conservatoire-tarif | Quel est le prix du conservatoire pour un enfant ? | 1,00 | 1,00 | 1,00 |
| **conseil-municipal-date** | Quand a lieu la prochaine séance du conseil municipal ? | 1,00 | 1,00 | 0,91 |
| **pacs-cerfa** | cerfa 15725 | 0,00 | 0,00 | 0,00 |
| bus-ligne-12 | La ligne 12 est-elle déviée ? | 1,00 | 1,00 | 1,00 |
| cles-perdues | J'ai perdu mes clés en ville, où les récupérer ? | 1,00 | 1,00 | 1,00 |
| aide-facture-electricite | Je n'arrive plus à payer mon électricité, qui peut m'aider ? | 1,00 | 1,00 | 1,00 |
| **personne-isolee-hiver** | Ma mère vit seule et je m'inquiète pour elle cet hiver | 0,50 | 1,00 | 0,70 |
| salle-club-gratuite | Notre club peut-il avoir une salle sans payer ? | 1,00 | 1,00 | 1,00 |
| **lampadaire-en-panne** | Un lampadaire ne marche plus dans ma rue | 1,00 | 0,33 | 0,50 |
| extension-maison | Faut-il une autorisation pour agrandir ma maison de 15 m² ? | 1,00 | 1,00 | 1,00 |
| loisirs-vacances-hiver | Jusqu'à quand inscrire mon fils au centre de loisirs pour les vacances d'hiver ? | 1,00 | 1,00 | 1,00 |

En gras : les requêtes qui ne sont pas parfaites.

## Pourquoi certaines requêtes ne sont pas parfaites

| Identifiant | Explication |
|---|---|
| cantine-quotient-1500 | La page des tarifs 2024 passe devant l'actualité des tarifs 2026. |
| piscine-fermeture | Les horaires habituels passent devant l'actualité de la fermeture. |
| passeport-delai | La FAQ périmée, presque identique à la question, passe devant la page à jour. |
| encombrants-collecte | La page déchets, périmée, s'intercale entre les deux bonnes pages. |
| conseil-municipal-date | La page générale passe devant l'événement de l'agenda. |
| pacs-cerfa | Échec complet : la page PACS est au 18e rang, au-delà des 6 extraits. Terme exact, sans contexte. |
| personne-isolee-hiver | L'actualité du plan grand froid est première, mais la page complémentaire du CCAS manque. |
| lampadaire-en-panne | La bonne page n'est que 3e : les travaux rue Pasteur et les objets perdus passent devant. |

## À retenir

- **Une information périmée mieux classée que l'information à jour** : la recherche ne tient pas compte des dates. Dans
  l'application, `actualite_plus_recente` ajoute les actualités plus récentes après la page trouvée.
- **Les termes exacts** : c'est la limite du vectoriel, et l'argument pour une recherche hybride. Analyse de `cerfa 15725`
  dans le [guide du code](../docs/guide-du-code.md#17-questions-fréquentes).
- **20 requêtes donnent une indication, pas une preuve statistique.** Comparer deux versions requête par requête, sur le
  même jeu : une moyenne stable peut cacher une amélioration et une régression.

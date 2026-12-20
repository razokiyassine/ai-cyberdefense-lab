# V3 — Matrice de conformité provisoire

Sources : cahier des charges `data/Projet-AI.docx`, sorties de commandes communiquées par Yassine le 20 décembre 2026. Les captures et l'autorisation de périmètre restent à contrôler par l'équipe. Ce document ne donne pas de note estimée.

| Exigences | État et preuves |
|---|---|
| A1 | Deux scénarios prévus par l'énoncé : échecs d'authentification simulés et rejeu d'observations atypiques. Validation explicite du périmètre par l'enseignante à consigner. |
| A2, A4 | Assistant arbre de décision, règle de référence et F1 macro mesurés sur partitions indépendantes. Résultats conservés même lorsque les règles sont meilleures. |
| A3 | Fiches `FICHES_SCENARIOS.md` : hypothèses, contexte, attentes, preuves, limites. |
| B1–B5 | Données synthétiques + benchmark NSL-KDD ; 6 530 lignes brutes, 30 doublons supprimés, 6 500 uniques ; variables, encodage, imputation, déséquilibre et partitions par groupe. Prétraitements ajustés sur train seulement. Les logs HTTP de validation restent une preuve distincte du dataset synthétique. |
| C1–C4 | LR, RF, Isolation Forest et MLP, confusion, précision, rappel et F1 ; coût des FP/FN discuté. Inspection des dix scores Isolation Forest les plus faibles : six exemples suspects et quatre normaux. |
| D1–D5 | 37 alertes par exécution, priorités, deux playbooks, validation humaine, tickets SIM, audit, tests de doublon et de double approbation. Le dashboard a créé SIM-0072 pour la deuxième exécution. Les actions restent fictives. |
| E1–E6 | Expérience reproductible de variation de télémétrie indépendante des décisions, validation d'entrées et entraînement augmenté, résultat avant/après mesuré. La défense n'améliore pas le rappel ni le F1 : RF initial conservé. Ce test n'est pas une attaque adversariale ciblée. Équivalence à faire valider ou expérience supplémentaire à réaliser avec des échantillons approuvés ; ART/CleverHans non exécutés. |
| 7.6 | Q-learning à 24 états, trois actions, 20 000 épisodes d'apprentissage / 5 000 test, comparaison honnête de la politique de référence. |
| 7.7 | PyTorch et TensorFlow/Keras entraînés et évalués sous deux environnements séparés. |
| 8–9 | Collecteur, base SQLite, dashboard, deux exécutions intégrées, validation SOAR par navigateur. Intégrité SQLite : `ok`, contrôle des clés étrangères sans résultat. Sauvegardes récupérées sur Windows. Démonstration en isolation complète non confirmée : NAT toujours actif, SSH Host-only depuis Windows indisponible et `lab-run-003` interrompu (collecteur arrêté). |
| R1–R3 | Échange de traces, évaluation hors entraînement, boucle de robustesse avant/après. R3 côté adversarial ciblé dépend de la validation de l'expérience de robustesse. |
| R4–R5 | Compréhension croisée, identité des quatre membres, contributions et journal hebdomadaire à renseigner par l'équipe réelle ; aucune attribution fictive. |

## Points finaux à vérifier

1. Isoler le réseau de démonstration : cartes NAT temporairement déconnectées, routes par défaut absentes, Host-only opérationnel. Conserver les adresses de préparation sans les supprimer.
2. Rejouer une nouvelle exécution, générer les recommandations, approuver et rejeter depuis le dashboard, vérifier l'intégrité SQLite.
3. Inspection d'anomalies Isolation Forest terminée : six positives, quatre normales parmi les dix scores les plus faibles. Ne pas assimiler un score d'anomalie à une preuve d'intrusion.
4. Vérifier le dossier de captures et sauvegarder séparément RED, SOC, base SQLite et dépendances, sans jetons ni comptes réels dans le livrable.
5. Faire valider l'équivalence ou compléter E1–E6 avec le professeur ; consigner les contributions réelles et les étapes du rapport/soutenance.

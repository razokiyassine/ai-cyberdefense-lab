# V3 — Fiches des scénarios RED-01 / SOC-01

Module IA pour la cybersécurité, 5e année CIR, EMSI — 20 décembre 2026.

## Périmètre commun

- RED-01 (Kali) : `192.168.56.2`, interface `eth1`.
- SOC-01 (Debian 12) : `192.168.56.20`, interface `ens33`.
- Service HTTP de démonstration : port 18080. Collecteur : port 18081, source autorisée RED-01, jeton propre au laboratoire. Dashboard : port 8765 sur loopback via tunnel SSH.
- Données fictives, aucun compte ou secret réel. Les réponses SOAR sont simulées et nécessitent une décision humaine. Validation du périmètre offensif par l'enseignante : à consigner par l'équipe. Les adaptateurs NAT sont utilisés pour la préparation ; la preuve de leur déconnexion pendant la démonstration finale reste à produire.
- Chaque lot contient 60 observations, transmis à faible volume ; une retransmission sous le même `run_id` est dédupliquée. Les fichiers de vérité terrain sont conservés côté RED pour évaluer après inférence. Aucun paquet d'exploitation n'est reproduit à partir du CSV.

## S01 — Connexions échouées simulées

**Hypothèse.** Des caractéristiques d'authentification et de connexion inhabituelles peuvent aider à identifier un comportement suspect, avec recouvrement entre erreurs légitimes et observations suspectes.

**Contexte.** Rejeu synthétique de 60 observations préétablies : 38 normales, 22 suspectes de type `auth`. Le fichier ne constitue pas des journaux d'une attaque réelle. Une expérimentation préliminaire distincte a réalisé deux requêtes HTTP sur un service local fictif, produisant les codes 200 et 401.

**Événements attendus.** Réception de 60 observations valides, classification binaire, priorités pour les alertes et proposition de playbook à partir des caractéristiques observées.

**Preuves observées.** Transmission depuis RED-01 via Host-only, SHA-256 de `S01_observations.csv` : `a17556f5f38854920fa56dd5da4040647623e9b970166c52e017942d91ac7784`. Le collecteur a reçu et classé les 60 observations, avec 17 alertes (11 hautes, 6 moyennes). Évaluation : VP=16, VN=37, FP=1, FN=6 ; rappel=72,73 %, F1=82,05 %. Les requêtes HTTP de validation préliminaire ont produit 20 paquets dans `S01-auth-v2.pcap` (deux connexions TCP), sans pertes de capture rapportées. Cette capture ne représente pas le lot de 60 observations.

**Limites.** Les échecs et volumes présents dans le CSV sont synthétiques, non mesurés dans une campagne active. Le score Random Forest n'est pas une preuve d'intrusion ; certains événements S01 peuvent être orientés vers le playbook réseau, sur la base des caractéristiques.

## S02 — Rejeu d'observations de trafic atypique

**Hypothèse.** Les durées, volumes et compteurs d'activité peuvent permettre de reconnaître des comportements réseau atypiques malgré les variations naturelles.

**Contexte.** Lot synthétique de 60 observations préétablies : 36 normales, 24 suspectes de type `network`. Jeu distinct de l'entraînement et de S01.

**Événements attendus.** Réception de 60 observations, classification et priorisation, triage réseau ou authentification selon les caractéristiques, preuve d'intégrité du transfert.

**Preuves observées.** SHA-256 de `S02_observations.csv` : `6153e259feeb1862bdf0973927479bab08b1591c143d1646fcf33524a601220e`. Le collecteur a reçu 60 observations, avec 20 alertes (18 hautes, 2 moyennes). Évaluation : VP=19, VN=35, FP=1, FN=5 ; rappel=79,17 %, F1=86,36 %.

**Limites.** Les observations réseau sont synthétiques ; aucun PCAP d'intrusion n'a été produit pour ce lot. Une anomalie statistique n'est pas une preuve d'attaque.

## Résultat commun

Sur les 120 observations : 37 alertes, VP=35, VN=72, FP=2, FN=11. Précision 94,59 %, rappel 76,09 %, F1 84,34 %. Le même résultat a été reproduit via le collecteur sur `lab-run-001` et `lab-run-002`.

L'assistant Red Team (arbre de décision) obtient un F1 macro de 86,39 % sur les deux scénarios contre 84,27 % pour la règle de référence, mais reste inférieur aux règles sur validation et test général. Ne pas présenter ces mesures comme une efficacité d'attaque réelle.

## Dictionnaire des variables

| Variable | Type | Unité / domaine | Sens |
|---|---|---|---|
| `duration_s` | numérique | secondes, >= 0 | durée observée |
| `src_bytes` | entier | octets, >= 0 | volume source |
| `dst_bytes` | entier | octets, >= 0 | volume destination |
| `failed_logins` | entier | compteur, >= 0 | échecs observés |
| `connections` | entier | compteur, >= 1 | connexions observées |
| `packets` | entier | compteur, >= connections | paquets observés |
| `protocol` | catégorie | tcp, udp, icmp | protocole |
| `event_id`, `timestamp`, `group`, `split` | métadonnées | identifiant / temps / partition | traçabilité, exclus des variables du modèle |
| `kind`, `label` | étiquettes | normal/auth/network ; 0/1 | apprentissage ou évaluation uniquement |

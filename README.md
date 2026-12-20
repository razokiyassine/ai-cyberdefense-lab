# AI CyberDefense Lab

Plateforme pédagogique Red Team / Blue Team assistée par IA, réalisée pour le module **IA pour la cybersécurité – EMSI**. Deux machines virtuelles VMware coopèrent : Kali Linux (RED-01) prépare et rejoue des observations synthétiques ; Debian 12 (SOC-01) collecte, détecte, priorise et permet à un analyste de valider des réponses simulées.

> **Educational cybersecurity lab:** an end-to-end, two-VM threat-simulation, machine-learning detection and human-approved incident response workflow. It does not execute real attacks, perform intrusion exploitation or change network infrastructure automatically.

## Architecture

```mermaid
flowchart LR
    subgraph RED[RED-01 — Kali Linux]
        S[Scénarios synthétiques S01 / S02] --> A[Assistant IA vs règles]
        S --> R[Rejeu JSON]
        T[Vérité terrain séparée]
    end
    subgraph SOC[SOC-01 — Debian 12]
        C[Collecteur HTTP] --> V[Validation des données]
        V --> M[Random Forest]
        M --> D[(SQLite)]
        D --> P[Playbooks SOAR]
        P --> H[Validation humaine]
        H --> K[Tickets simulés et audit]
        D --> W[Dashboard local]
        K --> W
    end
    R -->|Host-only · 18081| C
    D -. Prédictions exportées .-> T
    W -->|Tunnel SSH| B[Navigateur Windows]
```

| Machine | Adresse de laboratoire | Rôle |
|---|---|---|
| RED-01 | `192.168.56.2/24` | Préparation, assistante IA, rejeu, évaluation |
| SOC-01 | `192.168.56.20/24` | Collecte, modèles, SQLite, SOAR, dashboard |

Le réseau Host-only transporte les observations de laboratoire. Le port 18081 est réservé au collecteur ; l'interface d'administration reste liée à `127.0.0.1:8765`. Les adresses peuvent être adaptées dans les scripts concernés. Les essais de laboratoire doivent être réalisés sans accès aux réseaux tiers.

## Résultats expérimentaux

### Détection des 120 observations synthétiques

| Scénario | Observations | Alertes | VP | FP | FN | Rappel | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| S01 — Authentification | 60 | 17 | 16 | 1 | 6 | 72,73 % | 82,05 % |
| S02 — Trafic atypique | 60 | 20 | 19 | 1 | 5 | 79,17 % | 86,36 % |
| **Total** | **120** | **37** | **35** | **2** | **11** | **76,09 %** | **84,34 %** |

Précision globale : **94,59 %**. Deux exécutions complètes (`lab-run-001` et `lab-run-002`) ont reproduit ces comptes sur les VM. Les 120 doublons retransmis sous le même identifiant d'exécution n'ont créé aucune alerte supplémentaire. Le dashboard a créé un ticket simulé via la validation humaine.

### Comparaison des modèles — télémétrie synthétique

| Modèle | Accuracy (test) | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| Logistic Regression | 88,07 % | 70,12 % | 85,14 % | 76,90 % |
| Random Forest | 90,07 % | 76,10 % | 83,71 % | 79,73 % |
| Isolation Forest | 77,93 % | 52,55 % | 56,00 % | 54,22 % |
| MLP PyTorch | 89,13 % | 72,64 % | 85,71 % | 78,64 % |
| MLP TensorFlow | 90,00 % | 75,64 % | 84,29 % | 79,73 % |

Random Forest est retenu en raison du meilleur F1 de validation (81,73 %). L'assistant Red Team atteint un F1 macro de 86,39 % sur S01/S02 contre 84,27 % pour les règles ; les règles restent meilleures sur le test général. Le benchmark NSL-KDD distinct donne un F1 strict de 77,70 % au MLP PyTorch. La défense par augmentation des données n'améliore pas le F1 ni le rappel et n'est pas déployée. L'expérience Q-learning réduit le nombre d'incidents simulés ignorés, mais obtient une récompense moyenne inférieure à la politique de référence.

Les résultats mesurés lors du lancement original sont archivés dans [`results/`](results/). Ils sont séparés des fichiers de résultats générés lors d'une nouvelle expérience.

## Structure

```text
ai-cyberdefense-lab/
├── data/synthetic/          # entrées synthétiques vérifiées par SHA-256
├── redteam/
│   ├── assistant/           # arbre de décision et comparaison aux règles
│   └── scenarios/           # séparation des labels, rejeu, évaluation
├── soc/
│   ├── services/            # service test HTTP et collecteur
│   ├── soar/                # playbooks et validation humaine
│   ├── dashboard/           # interface locale HTML/CSS/JS + backend Python
│   ├── cyberlab/            # générateur de données et benchmark NSL-KDD
│   └── *.py                # pipeline ML, MLP, robustesse, Q-learning
├── scripts/                # préparation reproductible des entrées
├── results/                # résultats agrégés de la réalisation VMware
└── docs/                   # scénarios, conformité et limites
```

## Reproduire le laboratoire

### 1. Préparer les deux VM

Installer Kali et Debian 12, sur un même VMnet Host-only. Pour installer les paquets, une carte NAT temporaire est possible. **Déconnecter le NAT avant le rejeu formel**, vérifier l'absence de routes par défaut IPv4 et IPv6 ainsi que la liaison privée entre les deux VM. Ne pas configurer de pont ou de partage réseau vers l'extérieur.

Sur chaque VM, cloner le dépôt dans `~/ai-cyberdefense-lab` puis installer, pendant la phase de préparation :

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-numpy python3-pandas python3-sklearn python3-joblib
cd ~/ai-cyberdefense-lab
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
```

Sur Debian seulement :

```bash
sudo apt install -y python3-torch sqlite3 tcpdump openssh-server
python -c "import torch, sklearn; print(torch.__version__, sklearn.__version__)"
```

Les versions d'origine sont documentées dans `results/environment_soc.txt`. `requirements.txt` donne les dépendances ML pour un environnement Python compatible ; le PyTorch CPU installé via APT est distinct.

### 2. Générer les fichiers de travail

Sur SOC-01 :

```bash
cd ~/ai-cyberdefense-lab
python scripts/prepare_demo_data.py --role soc
python soc/prepare_data.py
python soc/train_blue.py
python soc/train_mlp.py
```

Sur RED-01 :

```bash
cd ~/ai-cyberdefense-lab
python scripts/prepare_demo_data.py --role redteam
python redteam/scenarios/prepare_scenarios.py
python redteam/assistant/assistant.py
```

Le script de préparation vérifie les empreintes des entrées incluses. Il initialise les répertoires de travail ignorés par Git. Les labels des scénarios restent sur Kali pour l'évaluation et ne sont pas transmis au collecteur. La source synthétique a été publiée pour la reproductibilité ; ce n'est donc pas un test de détection aveugle au sens d'une compétition externe.

### 3. Initialiser et lancer le collecteur

Sur le SOC :

```bash
cd ~/ai-cyberdefense-lab/soc
umask 077
mkdir -p config
test -s config/collector.token || python -c "import secrets; print(secrets.token_hex(32))" > config/collector.token
chmod 600 config/collector.token
python services/collector.py
```

Le collecteur utilise le Random Forest localement entraîné. Depuis RED-01, dans le réseau privé, copier le jeton généré par le SOC via SSH (adapter le nom du compte si nécessaire) :

```bash
cd ~/ai-cyberdefense-lab/redteam
scp -p -o BindAddress=192.168.56.2 adminlab@192.168.56.20:ai-cyberdefense-lab/soc/config/collector.token config/
chmod 600 config/collector.token
curl --noproxy '*' --interface eth1 http://192.168.56.20:18081/health
python scenarios/replay_sender.py --run-id lab-run-001
```

La retransmission du même `run_id` vérifie la déduplication ; `--check-rejections` exerce les contrôles d'entrée sans jeton et sur un protocole invalide. Ces tests sont limités au collecteur du laboratoire. Le jeton est un secret de laboratoire uniquement et HTTP n'est pas chiffré : aucun vrai secret ni système de production.

### 4. Ouvrir le dashboard

Sur SOC-01, dans un autre terminal, activer le venv et lancer :

```bash
cd ~/ai-cyberdefense-lab
source .venv/bin/activate
python soc/dashboard/server.py
```

Depuis le poste d'administration connecté au même réseau privé, établir un tunnel SSH :

```bash
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 adminlab@192.168.56.20
```

Ouvrir `http://127.0.0.1:8765`. Sélectionner l'exécution, générer les recommandations, inspecter les détails, approuver ou rejeter avec justification. Le dashboard réutilise la base SQLite et les méthodes du module SOAR. Si le réseau Host-only n'est pas joignable depuis l'hôte, configurer son adaptateur VMnet avant la démonstration, sans exposer le dashboard à Internet.

### 5. Évaluer indépendamment les prédictions

Pour le rejeu hors ligne, transmettre les fichiers *observations* (pas la vérité terrain) depuis Kali :

```bash
cd ~/ai-cyberdefense-lab/redteam
scp -o BindAddress=192.168.56.2 scenarios/S01_observations.csv scenarios/S02_observations.csv adminlab@192.168.56.20:ai-cyberdefense-lab/soc/datasets/replay/
```

Sur Debian, `python soc/detect_replay.py` depuis le dépôt. Sur Kali, récupérer `soc/results/blue_replay_predictions.csv` dans `redteam/results/`, puis exécuter `python redteam/scenarios/evaluate_blue.py` depuis le dépôt. Les résultats peuvent être transférés au SOC après évaluation (agrégats uniquement).

### 6. Expériences complémentaires

Sur SOC-01, à la racine du dépôt :

```bash
python soc/robustness.py
python soc/robustness_replay.py
python soc/qlearning_soc.py
```

Récupérer `robustness_replay_predictions.csv` côté Kali et lancer `redteam/scenarios/evaluate_robustness.py`. La défense par augmentation est comparée au modèle initial ; elle n'est pas activée automatiquement.

Pour NSL-KDD, obtenir licitement les fichiers `KDDTrain+.arff` et `KDDTest+.arff` auprès d'une source autorisée, puis les placer dans `soc/datasets/nsl_kdd/` (les copies de cours ne sont pas redistribuées ici). Dans `soc/`, exécuter `python -m cyberlab.benchmark`. Le test officiel et le sous-ensemble strict sont reportés distinctement. Le benchmark ne remplace pas le modèle du SOC.

TensorFlow reste dans un environnement distinct :

```bash
cd ~/ai-cyberdefense-lab
python3 -m venv .venv-tf
source .venv-tf/bin/activate
python -m pip install -r requirements-tensorflow.txt
python soc/tensorflow_demo.py
```

## Contrôles et limites

- Détection = classification de télémétrie synthétique. Ce n'est pas un IDS temps réel ni une mesure d'efficacité d'attaques réelles.
- Le résultat HTTP 200/401 et le PCAP préliminaire de 20 paquets prouvent uniquement l'échange réseau avec un service fictif. Le PCAP et les journaux bruts ne sont pas redistribués.
- La variation de mesure testée est indépendante des prédictions ; elle ne constitue pas une attaque adversariale ciblée. L'équivalence pédagogique de cette expérience pour le module E du cahier des charges reste à faire valider.
- La liaison inter-VM Host-only est vérifiée. La dernière expérimentation complètement isolée n'a pas été réalisée : les routes NAT étaient encore présentes et l'accès SSH Host-only depuis Windows était indisponible.
- Le collecteur `http.server` est un prototype pédagogique, sans TLS. Le dashboard est limité au loopback et comporte des contrôles d'origine et de requête ; aucun composant n'est conçu pour la production.
- Aucun modèle sérialisé, jeton, base de données opérationnelle, compte réel, capture réseau ou document de cours n'est inclus.

Voir [les fiches de scénarios](docs/FICHES_SCENARIOS.md) et [la matrice de conformité](docs/VALIDATION.md).

## Tests locaux

```bash
python -m unittest discover -s soc/dashboard -p 'test_*.py' -v
```

Ces tests utilisent une base temporaire et un double SOAR. L'intégration avec le SOAR réel a également été vérifiée pendant les deux exécutions VMware. Une nouvelle installation nécessite de réentraîner les modèles à partir des données incluses.

## Références

- [Scikit-learn : prévention des fuites de données](https://scikit-learn.org/stable/common_pitfalls.html)
- [PyTorch](https://pytorch.org/)
- [TensorFlow / Keras](https://www.tensorflow.org/)
- [NSL-KDD — Canadian Institute for Cybersecurity](https://www.unb.ca/cic/datasets/nsl.html)
- [Documentation Python : http.server](https://docs.python.org/3/library/http.server.html)

Projet académique réalisé dans un laboratoire personnel, à des fins d'apprentissage et d'évaluation défensive.

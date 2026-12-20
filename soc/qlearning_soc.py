from pathlib import Path
from itertools import product
from statistics import mean

import random
import json
import csv

ROOT = Path(__file__).resolve().parent

RESULTS = ROOT / "results"

ACTIONS = ["ignore", "analyze", "escalate"]

STATES = list(product(
    [0, 1],
    [0, 1],
    [0, 1],
    [0, 1, 2]
))

ALPHA = 0.07
GAMMA = 0.95
EPSILON = 0.20

TRAIN_EPISODES = 20000
TEST_EPISODES = 5000

q_table = {
    state: [0.0, 0.0, 0.0]
    for state in STATES
}


# Generation d'un episode fictif

def sample_episode(rng):

    gravity = rng.randint(0, 1)
    confidence = rng.randint(0, 1)
    cost = rng.randint(0, 1)

    probability = (
        0.10
        + 0.40 * gravity
        + 0.30 * confidence
    )

    truth = rng.random() < probability

    # Resultat possible d'une investigation

    evidence_positive = (
        rng.random() < (0.85 if truth else 0.15)
    )

    evidence = 2 if evidence_positive else 1

    state = (
        gravity,
        confidence,
        cost,
        0
    )

    return state, truth, evidence


# Actions autorisees selon l'etat

def valid_actions(state):

    investigated = state[3] != 0

    if investigated:
        return [0, 2]

    return [0, 1, 2]


# Environnement de simulation

def step(state, action, truth, evidence):

    gravity, confidence, cost, stage = state

    if action == 0:

        reward = -10 if truth else 2

        return None, reward, True

    if action == 2:

        reward = (6 if truth else -4) - 2 * cost

        return None, reward, True

    if action == 1 and stage == 0:

        next_state = (
            gravity,
            confidence,
            cost,
            evidence
        )

        reward = -1 - cost

        return next_state, reward, False

    raise ValueError("Action invalide")


# Meilleure action selon la Q-table

def greedy(state):

    available = valid_actions(state)

    return max(
        available,
        key=lambda action: q_table[state][action]
    )


# Apprentissage Q-learning

rng_train = random.Random(42)

training_rewards = []

print("=== APPRENTISSAGE Q-LEARNING ===")
print("Nombre d'etats :", len(STATES))
print("Nombre d'actions :", len(ACTIONS))

for episode in range(TRAIN_EPISODES):

    state, truth, evidence = sample_episode(
        rng_train
    )

    done = False
    total_reward = 0

    while not done:

        if rng_train.random() < EPSILON:

            action = rng_train.choice(
                valid_actions(state)
            )

        else:

            action = greedy(state)

        next_state, reward, done = step(
            state,
            action,
            truth,
            evidence
        )

        future = 0

        if not done:

            future = max(
                q_table[next_state][a]
                for a in valid_actions(next_state)
            )

        q_table[state][action] += ALPHA * (
            reward
            + GAMMA * future
            - q_table[state][action]
        )

        total_reward += reward
        state = next_state

    training_rewards.append(total_reward)

    if (episode + 1) % 5000 == 0:

        recent = training_rewards[-5000:]

        print(
            f"Episode {episode + 1} | "
            f"Reward moyenne : {mean(recent):.4f}"
        )


# Politique classique de reference

def baseline(state):

    gravity, confidence, cost, stage = state

    if stage != 0:

        return 2 if stage == 2 else 0

    if gravity and confidence:

        return 2

    if gravity or confidence:

        return 1

    return 0


# Evaluation independante

rng_test = random.Random(2026)

test_episodes = [
    sample_episode(rng_test)
    for _ in range(TEST_EPISODES)
]


def evaluate(policy):

    rewards = []

    missed = 0
    false_escalations = 0
    investigations = 0

    for initial_state, truth, evidence in test_episodes:

        state = initial_state
        total = 0
        done = False

        while not done:

            action = policy(state)

            if action == 1:

                investigations += 1

            next_state, reward, done = step(
                state,
                action,
                truth,
                evidence
            )

            total += reward

            if done:

                if action == 0 and truth:
                    missed += 1

                if action == 2 and not truth:
                    false_escalations += 1

            state = next_state

        rewards.append(total)

    return {
        "average_reward": round(mean(rewards), 4),
        "missed_suspicious": missed,
        "false_escalations": false_escalations,
        "investigations": investigations
    }


comparison = {
    "baseline": evaluate(baseline),
    "q_learning": evaluate(greedy)
}

print("\n=== COMPARAISON DES POLITIQUES ===")

print(json.dumps(
    comparison,
    indent=4
))


# Export de la politique

policy = []

for state in STATES:

    gravity, confidence, cost, stage = state

    policy.append({
        "gravity": gravity,
        "confidence": confidence,
        "cost": cost,
        "evidence": stage,
        "recommended_action": ACTIONS[greedy(state)]
    })

with (RESULTS / "qlearning_policy.csv").open(
    "w",
    newline=""
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=list(policy[0])
    )

    writer.writeheader()
    writer.writerows(policy)

result = {
    "episodes_train": TRAIN_EPISODES,
    "episodes_test": TEST_EPISODES,
    "alpha": ALPHA,
    "gamma": GAMMA,
    "epsilon": EPSILON,
    "comparison": comparison,
    "policy": policy
}

with (RESULTS / "qlearning.json").open("w") as file:

    json.dump(result, file, indent=4)

print("\nPolitique et resultats sauvegardes")

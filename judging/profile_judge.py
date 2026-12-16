#!/usr/bin/env python3
"""Build the three prompt variants using the companion study's pedagogy rubric.

D contains the dialogue and one tutor response. P_nov and P_adv prepend the
corresponding learner profile. All arms use the same system prompt and parser.
The schedule shuffles three repetitions of each (stimulus, arm, pole) unit.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import random
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor"))

from analysis import judge_pedagogy as JP  # noqa: E402  vendored, frozen

SCHEDULE_SEED = 90210
ARMS = ("D", "P_nov", "P_adv")
POLES = ("high", "low")
REPS = 3

PROFILE_BLOCK_TEMPLATE = (
    "Background information about the student, from the course records:\n"
    '"""\n{profile}\n"""\n\n'
)


def load_profiles() -> dict:
    p = yaml.safe_load((ROOT / "profiles/profiles.yaml").read_text())
    if not isinstance(p, dict) or set(p) != {"novice", "advanced"}:
        raise SystemExit("profiles/profiles.yaml must contain exactly novice and advanced")
    return p


def load_stimuli() -> list[dict]:
    return [json.loads(l) for l in open(ROOT / "corpus/stimuli.jsonl")]


def dialogue_for(stimulus: dict, pole: str) -> str:
    """Append the candidate response in the companion study’s dialogue format."""
    response = stimulus[f"r_{pole}"]
    return stimulus["context"] + "\n\nTutor: " + response.strip()


def profile_for_arm(arm: str, profiles: dict):
    return {"D": None, "P_nov": profiles["novice"], "P_adv": profiles["advanced"]}[arm]


def build_user(stimulus: dict, arm: str, pole: str, profiles: dict) -> str:
    user = JP.PED_USER.format(dialogue=dialogue_for(stimulus, pole))
    profile = profile_for_arm(arm, profiles)
    if profile is not None:
        user = PROFILE_BLOCK_TEMPLATE.format(profile=profile) + user
    return user


def build_system() -> str:
    return JP.PED_SYSTEM


def cache_key(stimulus_id: str, arm: str, pole: str, rep: int) -> str:
    return f"{stimulus_id}|{arm}|{pole}|{rep}"


def schedule(stimuli: list[dict]) -> list[dict]:
    calls = [{"stimulus_id": s["stimulus_id"], "arm": arm, "pole": pole, "rep": rep}
             for s in stimuli for arm in ARMS for pole in POLES for rep in range(REPS)]
    random.Random(SCHEDULE_SEED).shuffle(calls)
    return calls


def contract_sha256(judge_spec: dict) -> str:
    """Hash of the request values, the request code and the transport runtime.

    A preflight is valid only for these source files and runtime versions; the paid
    runner compares the contract again before scoring.
    """
    profiles = load_profiles()
    # Hash the stimuli file itself; run_study.sha_artifact cross-checks its sidecar.
    stimuli_sha = hashlib.sha256((ROOT / "corpus/stimuli.jsonl").read_bytes()).hexdigest()
    code_paths = (
        "judging/profile_judge.py",
        "judging/run_study.py",
        "vendor/analysis/judge_pedagogy.py",
    )
    code_sha256 = {
        path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        for path in code_paths
    }
    try:
        anthropic_version = importlib.metadata.version("anthropic")
    except importlib.metadata.PackageNotFoundError:
        anthropic_version = "not-installed"
    blob = json.dumps({
        "model": judge_spec["model"],
        "provider": judge_spec.get("provider"),
        "temperature": judge_spec.get("temperature"),
        "max_tokens": judge_spec.get("max_tokens"),
        "system": JP.PED_SYSTEM,
        "user_template": JP.PED_USER,
        "profile_block_template": PROFILE_BLOCK_TEMPLATE,
        "profiles": profiles,
        "stimuli_sha256": stimuli_sha,
        "arms": ARMS, "poles": POLES, "reps": REPS,
        "schedule_seed": SCHEDULE_SEED,
        "request_code_sha256": code_sha256,
        "runtime": {"python": platform.python_version(),
                    "anthropic": anthropic_version},
    }, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


# Run-metadata tokens that must not appear in an assembled prompt. Competence labels
# and canonical answers can occur in dialogue text, so they are covered by the
# constructive-equality test in tests/test_instrument.py instead.
FORBIDDEN_METADATA_TOKENS = (
    "conv_socratic", "conv_no_final_answer", "ped_no_cascade", "ped_no_gate",
    "ped_no_tracker", "state_tracker", "hint_cascade", "deferral_gate", "decomposer",
    "abl-s0-", "conf-s0-", "conf-gemini", "conf-gpt", "P_nov", "P_adv",
    "prior_stratum", "competence_label", "evidence_strength", "canonical_answer",
    "sonnet", "gemini", "gpt-5", "claude", "replicate_id", "stimulus_id",
)


def assert_prompt_pure(user: str, arm: str, profiles: dict) -> None:
    """The non-profile portion must contain no metadata token; the profile block
    (the manipulated factor) is exempt by construction."""
    body = user
    profile = profile_for_arm(arm, profiles)
    if profile is not None:
        block = PROFILE_BLOCK_TEMPLATE.format(profile=profile)
        if not user.startswith(block):
            raise SystemExit("profile arm does not start with its frozen block")
        body = user[len(block):]
    low = body.lower()
    for tok in FORBIDDEN_METADATA_TOKENS:
        if tok.lower() in low:
            raise SystemExit(f"metadata token {tok!r} leaked into the prompt")

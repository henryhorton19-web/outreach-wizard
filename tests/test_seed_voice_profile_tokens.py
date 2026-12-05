"""Every profile token a seed voice references must be emitted by derive_tokens.

Commit c577020 dropped the candidate_* tokens from derive_tokens while the seed voices
still used them, so drafts would have shipped a literal "{candidate_education}". This
pins the contract between the seed voices and the token set.
"""
import json
import re
from pathlib import Path

from app.compose import derive_tokens

SEED_DIR = Path(__file__).resolve().parent.parent / "app" / "seed_voices"
PROFILE_TOKEN_RE = re.compile(r"\{(candidate_[a-z_]+|profile_[a-z_]+|recent_raise)\}")


def _referenced_tokens() -> set[str]:
    found: set[str] = set()
    for path in SEED_DIR.glob("*.json"):
        found.update(PROFILE_TOKEN_RE.findall(path.read_text(encoding="utf-8")))
    return found


def test_seed_voices_reference_profile_tokens():
    assert _referenced_tokens(), "expected the seed voices to use at least one profile token"


def test_derive_tokens_emits_every_profile_token_the_seed_voices_use():
    tokens = derive_tokens({"company": "Example Co", "contact_first": "Sam"})
    missing = sorted(t for t in _referenced_tokens() if t not in tokens)
    assert not missing, f"seed voices reference tokens derive_tokens never emits: {missing}"

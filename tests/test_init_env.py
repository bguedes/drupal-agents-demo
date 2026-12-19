"""Préparation du .env : secrets générés localement, jamais écrasés, jamais dans le code."""
import re

from scripts import init_env as ie


def test_creates_env_from_example_with_all_secrets(tmp_path):
    example = tmp_path / ".env.example"
    example.write_text("LLM_MODEL=qwen2.5-14b-instruct\n# LANGFUSE_PUBLIC_KEY=pk-lf-...\n", encoding="utf-8")
    env = tmp_path / ".env"
    added = ie.init_env(env, example)
    assert set(added) == set(ie.GENERATED)
    text = env.read_text(encoding="utf-8")
    assert text.startswith("LLM_MODEL=qwen2.5-14b-instruct\n")
    values = dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))
    assert re.fullmatch(r"pk-lf-[0-9a-f-]{36}", values["LANGFUSE_PUBLIC_KEY"])
    assert re.fullmatch(r"sk-lf-[0-9a-f-]{36}", values["LANGFUSE_SECRET_KEY"])
    assert re.fullmatch(r"[0-9a-f]{64}", values["LANGFUSE_ENCRYPTION_KEY"])
    assert re.fullmatch(r"[0-9a-f]{32}", values["LANGFUSE_POSTGRES_PASSWORD"])


def test_never_overwrites_existing_values_and_is_idempotent(tmp_path):
    env = tmp_path / ".env"
    env.write_text('LANGFUSE_PUBLIC_KEY="pk-lf-existante"\nAPI_ADMIN_TOKEN=jeton', encoding="utf-8")  # sans \n final
    added = ie.init_env(env, tmp_path / "absent.example")
    assert "LANGFUSE_PUBLIC_KEY" not in added and "API_ADMIN_TOKEN" not in added
    text = env.read_text(encoding="utf-8")
    assert text.startswith('LANGFUSE_PUBLIC_KEY="pk-lf-existante"\nAPI_ADMIN_TOKEN=jeton\n')
    assert ie.init_env(env, tmp_path / "absent.example") == []  # deuxième passage : rien à ajouter
    assert env.read_text(encoding="utf-8") == text


def test_empty_or_commented_values_count_as_missing():
    assert ie.defined_keys("A=\nB=''\n# C=x\nD=valeur\n") == {"D"}


def test_secrets_differ_between_runs():
    assert ie.missing_secrets("")["LANGFUSE_SALT"] != ie.missing_secrets("")["LANGFUSE_SALT"]

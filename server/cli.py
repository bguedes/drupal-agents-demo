"""Démo en ligne de commande.

    python -m server.cli                 # conversation, mode citoyen
    python -m server.cli --editorial     # conversation, copilote éditorial
    python -m server.cli "Quels sont les horaires de la piscine ?"
"""
import argparse
import uuid

from langchain_core.messages import AIMessage, ToolMessage

from .agents.graph import build_graph, run_turn
from .agents.guardrails import GuardrailNotice, guardrails_of
from .core.guardrail_names import NEWER_NEWS


def trace(node, item):
    if isinstance(item, str):
        print(f"  ↳ [{node}] route = {item}")
    elif isinstance(item, GuardrailNotice):
        print(f"  ↳ [{node}] garde-fou {item.name} : {item.details}")
    elif isinstance(item, AIMessage):
        for name in guardrails_of(item):
            print(f"  ↳ [{node}] garde-fou {name}")
        for c in item.tool_calls:
            print(f"  ↳ [{node}] appelle {c['name']}({c['args']})")
    elif isinstance(item, ToolMessage):
        print(f"  ↳ [{node}] résultat {item.name} : {item.content[:120].replace(chr(10), ' ')}…")
        for name in guardrails_of(item):
            print(f"  ↳ [{node}] garde-fou {name} : {', '.join(item.artifact[NEWER_NEWS])}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("question", nargs="?")
    p.add_argument("--editorial", action="store_true")
    a = p.parse_args()
    mode = "editorial" if a.editorial else "citoyen"
    graph, thread = build_graph(), uuid.uuid4().hex
    questions = [a.question] if a.question else None
    print(f"Mode {mode}. Ctrl+C pour quitter.")
    try:
        while True:
            q = questions.pop(0) if questions else (None if a.question else input("\nVous > ").strip())
            if not q:
                break
            print(f"\nAssistant >\n{run_turn(graph, q, mode, thread, on_event=trace)}")
    except (KeyboardInterrupt, EOFError):
        print("\nAu revoir.")


if __name__ == "__main__":
    main()

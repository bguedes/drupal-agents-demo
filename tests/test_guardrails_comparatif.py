"""Garde-fous ajoutés après le comparatif de modèles (Qwen2.5 14B, Ministral 3 14B, Gemma 4 12B) :

- telephone_corrige : Gemma 4 a répondu « contactez la mairie au 01 30 00 00 » (numéro tronqué) ;
- date_corrigee : Gemma 4 a filtré « depuis octobre » avec updated_after="2024-10-01", en décembre 2026 ;
- bloc_outil_retire : Qwen2.5 a ajouté à sa réponse un faux <tool_response> avec des tarifs inexistants ;
- liens_retires : Gemma 4 a écrit « (http://localhost:8/seniors/navette) », URL abîmée entre parenthèses simples.
"""
from datetime import date

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from server.agents import graph as G, guardrails as R
from server.api import chat_stream
from server.core import config
from server.knowledge import nodes
from server.tools import site_checks


# ---------- telephone_corrige ----------

def test_site_phone_numbers_are_known():
    assert site_checks.known_phones()["0130000000"] == "01 30 00 00 00"


@pytest.mark.parametrize("text, expected, changed", [
    ("Appelez le 01 30 00 00 00.", "Appelez le 01 30 00 00 00.", False),
    ("Appelez le 01.30.00.00.00.", "Appelez le 01.30.00.00.00.", False),
    # tronqué, et 8 numéros du site commencent ainsi : l'accueil de la mairie, qui oriente vers tous les services
    ("Contactez la mairie au 01 30 00 00.", "Contactez la mairie au 01 30 00 00 00.", True),
    ("Pour la collecte : 01 30 00 00.", "Pour la collecte : 01 30 00 00 00 (accueil de la mairie).", True),
    ("Appelez le 01 99 88 77 66.", f"Appelez le {site_checks.PHONE_REMOVED}.", True),
    ("Tranche C : 3,80 euros, quotient de 1 500 euros, le 2026-01-05.", None, False),
])
def test_sanitize_phones(text, expected, changed):
    out, changes = site_checks.sanitize_phones(text)
    assert out == (expected or text) and bool(changes) is changed


def test_truncated_phone_matching_one_number_is_completed(monkeypatch):
    monkeypatch.setattr(site_checks, "known_phones", lambda: {"0130000000": "01 30 00 00 00",
                                                         "0145000000": "01 45 00 00 00"})
    out, changes = site_checks.sanitize_phones("Mairie : 01 30 00 00.")
    assert out == "Mairie : 01 30 00 00 00." and changes == ["01 30 00 00 -> 01 30 00 00 00"]


def test_ambiguous_phone_without_the_switchboard_is_removed(monkeypatch):
    monkeypatch.setattr(site_checks, "known_phones", lambda: {"0145000010": "01 45 00 00 10", "0145000020": "01 45 00 00 20"})
    assert site_checks.sanitize_phones("Tél. 01 45 00 00.")[0] == f"Tél. {site_checks.PHONE_REMOVED}."


# ---------- date_corrigee ----------

@pytest.mark.parametrize("question, expected", [
    ("Quelles sont les actualités publiées depuis octobre ?", "2026-10-01"),
    ("Les actualités depuis le 15 décembre", "2026-12-15"),
    ("Quoi de neuf depuis le 1er janvier ?", "2026-01-01"),
    ("Actualités publiées en mars", "2026-03-01"),
    ("Actualités depuis octobre 2025", None),  # l'année est donnée : rien à corriger
    ("Horaires de la piscine", None),
])
def test_since_month(monkeypatch, question, expected):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 21))
    assert R.since_month(question) == expected


def test_month_date_is_corrected_only_for_date_filters(monkeypatch):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 21))
    msg = AIMessage("", tool_calls=[
        {"name": "query_content", "id": "q1", "args": {"content_type": "article", "updated_after": "2024-10-01"}},
        {"name": "get_agenda", "id": "a1", "args": {"start_date": "2027-01-01"}}])
    fixed = R.correct_month_dates(msg, "Quelles sont les actualités publiées depuis octobre ?")
    assert fixed.tool_calls[0]["args"]["updated_after"] == "2026-10-01"
    assert fixed.tool_calls[1]["args"] == {"start_date": "2027-01-01"}
    assert fixed.response_metadata["dates_corrigees"] == ["updated_after=2024-10-01 -> 2026-10-01"]
    right = AIMessage("", tool_calls=[{"name": "query_content", "id": "q1", "args": {"updated_after": "2026-10-01"}}])
    assert R.correct_month_dates(right, "Actualités depuis octobre ?") is right


# ---------- bloc_outil_retire ----------

def test_fake_tool_response_is_removed():
    msg = AIMessage("Il faut corriger la FAQ.\n\n---\n\n<tool_response>\nConstat (calculé) : 2 contenu(s)…\n"
                    "La carte résident coûte 20 euros pour une année.\n</tool_response>")
    out = R.strip_tool_blocks(msg)
    assert out.content == "Il faut corriger la FAQ."
    assert out.response_metadata["blocs_outil_retires"][0].startswith("<tool_response> Constat")
    assert R.guardrails_of(out) == [R.GUARDRAIL_BLOCK]


def test_unclosed_tool_block_and_stray_tags_are_removed():
    out = R.strip_tool_blocks(AIMessage("Réponse.</tool_call>\n<tool_response>\n{\"faux\": 1}"))
    assert out.content == "Réponse."


def test_answer_without_tool_block_is_untouched():
    msg = AIMessage("Réponse ordinaire, avec une balise <b>HTML</b>.")
    assert R.strip_tool_blocks(msg) is msg and "blocs_outil_retires" not in msg.response_metadata


# ---------- liens_retires : URL entre parenthèses simples ----------

def test_broken_url_in_plain_parentheses_is_removed():
    out, removed = site_checks.sanitize_links("Navette seniors (http://localhost:8/seniors/navette) : 9 mois")
    assert removed == ["http://localhost:8/seniors/navette"] and out == "Navette seniors : 9 mois"


def test_markdown_link_target_is_still_checked_once():
    url = sorted(site_checks.known_urls())[0]
    out, removed = site_checks.sanitize_links(f"[Page]({url}) et [Inventée](http://localhost:8081/inventee)")
    assert out == f"[Page]({url}) et Inventée" and removed == ["http://localhost:8081/inventee"]


# ---------- de bout en bout ----------

class TruncatedPhoneLLM:
    """Agent Info simulé : cherche dans le site, puis donne un numéro tronqué et une URL abîmée (comme Gemma 4)."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "info"}')
        if isinstance(messages[-1], ToolMessage):
            return AIMessage("Le nom du maire n'est pas sur le site. Contactez la mairie au 01 30 00 00 "
                             "(http://localhost:8/mairie).")
        return AIMessage("", tool_calls=[{"name": "search_site", "id": "s1", "args": {"query": "nom du maire"}}])


def test_citizen_answer_phone_and_link_are_checked(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: TruncatedPhoneLLM())
    seen = []
    result = G.run_turn_traced(G.build_graph(), "Quel est le nom du maire ?", "citoyen", "tel",
                               on_event=lambda n, i: seen.append(i))
    assert "01 30 00 00 00" in result.answer and site_checks.PHONE_REMOVED not in result.answer
    assert "localhost:8/" not in result.answer
    names = [e.name for m in seen for n, e in chat_stream.step_events("agent_info", m) if n == "guardrail"]
    assert "telephone_corrige" in names and "liens_retires" in names


class OldYearLLM:
    """Agent Info simulé : filtre « depuis octobre » sur la mauvaise année (comme Gemma 4)."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "info"}')
        if isinstance(messages[-1], ToolMessage):
            return AIMessage("Voici les actualités.")
        return AIMessage("", tool_calls=[{"name": "query_content", "id": "q1",
                                          "args": {"content_type": "article", "updated_after": "2024-10-01"}}])


def test_month_date_is_corrected_before_the_tool_runs(monkeypatch):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 21))
    monkeypatch.setattr(G, "llm", lambda: OldYearLLM())
    seen = []
    G.run_turn_traced(G.build_graph(), "Quelles sont les actualités publiées depuis octobre ?", "citoyen", "mois",
                      on_event=lambda n, i: seen.append(i))
    calls = [c for m in seen if isinstance(m, AIMessage) for c in m.tool_calls]
    assert calls[0]["args"]["updated_after"] == "2026-10-01"
    result = next(m for m in seen if isinstance(m, ToolMessage))
    assert "2025-" not in result.content  # les actualités de 2025 ne sont plus ramenées
    names = [e.name for m in seen for n, e in chat_stream.step_events("agent_info", m) if n == "guardrail"]
    assert "date_corrigee" in names


# ---------- lien_repare ----------

def _real(path):
    return next(u for u in site_checks.known_urls() if u.endswith(path))


def test_damaged_host_is_repaired_from_the_path():
    """Constaté avec Gemma 4 : « localhost:8081 » recopié en « localhost:801 » dans une longue liste."""
    real = _real("/faq/delai-passeport")
    out, repaired = site_checks.repair_links("Passeport (FAQ, http://localhost:801/faq/delai-passeport) : 35 mois")
    assert out == f"Passeport (FAQ, {real}) : 35 mois" and repaired == [f"http://localhost:801/faq/delai-passeport -> {real}"]


def test_markdown_target_and_trailing_slash_are_repaired():
    real = _real("/sport/piscine")
    out, repaired = site_checks.repair_links("[Piscine](http://exemple.test/sport/piscine/).")
    assert out == f"[Piscine]({real})." and len(repaired) == 1


@pytest.mark.parametrize("text", [
    "Voir http://localhost:801/faq/page-inventee.",  # chemin inconnu : laissé au retrait
    "Voir http://localhost:801/ pour le site.",       # pas de chemin : rien à deviner
])
def test_unknown_path_is_not_repaired(text):
    assert site_checks.repair_links(text) == (text, [])


def test_valid_links_are_untouched():
    real = _real("/demarches/pacs")
    assert site_checks.repair_links(f"[PACS]({real}) et {real}.") == (f"[PACS]({real}) et {real}.", [])


@pytest.mark.parametrize("mark", ["`", "**"])
def test_links_between_markdown_marks(mark):
    """Constaté avec Gemma 4 : une URL réelle entre accents graves était retirée (« ` (Actualité) »)."""
    real = next(n.url for n in nodes.all_nodes() if n.url.endswith("/faq/delai-passeport"))
    text = f"* {mark}{real}{mark} (FAQ)"
    assert site_checks.repair_links(text) == (text, [])
    assert site_checks.sanitize_links(text) == (text, [])
    broken = f"* {mark}http://localhost:801/faq/delai-passeport{mark} (FAQ)"
    assert site_checks.repair_links(broken)[0] == text
    # Une URL inventée est toujours retirée, avec les marques qu'elle laisse vides
    invented = "http://localhost:8081/inventee"
    assert site_checks.sanitize_links(f"Page {mark}{invented}{mark} (FAQ)") == ("Page  (FAQ)", [invented])


class DamagedHostLLM:
    """Copilote simulé : liste les contenus en abîmant l'hôte de la 2e URL et en inventant la 3e."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(f"- PACS ({_real('/demarches/pacs')})\n- Passeport (http://localhost:801/faq/delai-passeport)\n"
                             "- Inventé (http://localhost:801/faq/inventee)")
        return AIMessage("", tool_calls=[{"name": "list_stale_content", "id": "l1", "args": {}}])


def test_editorial_answer_links_are_repaired_then_checked(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: DamagedHostLLM())
    seen = []
    result = G.run_turn_traced(G.build_graph(), "Quels contenus sont obsolètes ?", "editorial", "liens",
                               on_event=lambda n, i: seen.append(i))
    assert _real("/faq/delai-passeport") in result.answer and "localhost:801" not in result.answer
    assert "- Inventé" in result.answer and "/faq/inventee" not in result.answer
    names = [e.name for m in seen for n, e in chat_stream.step_events("agent_editorial", m) if n == "guardrail"]
    assert "lien_repare" in names and "liens_retires" in names

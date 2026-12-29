"""Garde-fou « actualite_plus_recente » : search_site ajoute, après une page, les actualités plus récentes sur
le même sujet (au moins deux étiquettes de taxonomie communes).

Constaté avec Qwen2.5 14B : la page des tarifs de la cantine (2024) sort en tête ; l'actualité des tarifs 2026,
courte, est classée au-delà des 6 premiers résultats et la réponse donne les anciens tarifs (défaut volontaire n°2).
"""
from langchain_core.messages import AIMessage, ToolMessage

from server.agents import guardrails as R
from server.api import chat_stream
from server.tools import catalog as tools

NEWS = "/actualites/nouveaux-tarifs-cantine-2026"


def hit(url: str, bundle: str = "page") -> dict:
    return {"url": url, "bundle": bundle, "changed": "2024-08-26", "text": "...", "title": "t"}


def page_url(fragment: str) -> str:
    return next(n.url for n in tools._nodes() if fragment in n.url)


def test_cantine_page_brings_newer_news():
    found = tools.newer_news([hit(page_url("restauration-scolaire"))])
    assert [n.url.endswith(NEWS) for _, n in found] == [True]


def test_single_shared_tag_is_not_enough():
    # la piscine et l'actualité du stationnement n'ont en commun que « tarifs »
    urls = [n.url for _, n in tools.newer_news([hit(page_url("/sport/piscine"))])]
    assert not any("stationnement" in u or "cantine" in u for u in urls)


def test_news_already_in_results_is_not_added_twice():
    news_url = page_url(NEWS)
    assert tools.newer_news([hit(page_url("restauration-scolaire")), hit(news_url, "article")]) == []


def test_only_pages_trigger_and_older_news_is_ignored():
    assert tools.newer_news([hit(page_url(NEWS), "article")]) == []
    news = next(n for n in tools._nodes() if n.url.endswith(NEWS))
    page = next(n for n in tools._nodes() if "restauration-scolaire" in n.url)
    assert news.changed > page.changed  # la règle repose sur cette date


def test_search_site_inserts_news_after_page_and_marks_trace():
    msg = tools.search_site.invoke({"type": "tool_call", "id": "s1", "name": "search_site",
                                    "args": {"query": "tarifs de la restauration scolaire, quotient familial"}})
    assert isinstance(msg, ToolMessage)
    text, added = msg.content, msg.artifact[tools.NEWER_NEWS]
    if any(NEWS in u for u in added):  # ajoutée par le garde-fou (et non déjà trouvée par la recherche)
        assert text.index("restauration-scolaire") < text.index("Actualité plus récente sur le même sujet")
        assert R.guardrails_of(msg) == [R.GUARDRAIL_NEWER]
        events = [e for name, e in chat_stream.step_events("outils_info", msg) if name == "guardrail"]
        assert events[0].name == "actualite_plus_recente" and events[0].details == added
    assert NEWS in text  # dans tous les cas, l'actualité est lue


def test_number_of_added_news_is_capped():
    pages = [hit(n.url) for n in tools._nodes() if n.bundle == "page"]
    assert len(tools.newer_news(pages)) == tools.MAX_NEWER_NEWS


def test_plain_invoke_returns_text():
    assert isinstance(tools.search_site.invoke({"query": "cantine"}), str)


def test_no_news_no_guardrail():
    msg = ToolMessage("x", tool_call_id="1", name="search_site", artifact={tools.NEWER_NEWS: []})
    assert R.guardrails_of(msg) == [] and R.guardrails_of(AIMessage("ok")) == []

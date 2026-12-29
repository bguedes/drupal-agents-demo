"""Liens et téléphones d'une réponse, vérifiés sur les contenus réels du site (appelé par les middlewares des agents)."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..core import config
from ..knowledge.nodes import all_nodes


def known_urls() -> set[str]:
    return {n.url.rstrip("/") for n in all_nodes()} | {config.SITE_URL.rstrip("/")}


def _url_path(url: str) -> str:
    return urlsplit(url).path.rstrip("/")


def repair_links(text: str) -> tuple[str, list[str]]:
    """Répare les liens abîmés par le modèle : une URL inconnue dont le chemin (« /faq/delai-passeport »)
    correspond à une seule page réelle du site est remplacée par l'URL de cette page. Le reste est laissé à
    sanitize_links, qui retire les liens inconnus. Constaté avec Gemma 4 sur une liste de 21 contenus :
    « localhost:8081 » recopié en « localhost:801 » à partir de la 3e ligne, 23 liens perdus."""
    by_path: dict[str, list[str]] = {}
    for url in known_urls():
        if path := _url_path(url):
            by_path.setdefault(path, []).append(url)
    allowed, repaired = known_urls(), []

    def fix(m):
        url = m.group(0).rstrip(".,;:!?»")
        if url.rstrip("/") in allowed:
            return m.group(0)
        candidates = by_path.get(_url_path(url), [])
        if len(candidates) != 1:
            return m.group(0)
        repaired.append(f"{url} -> {candidates[0]}")
        return candidates[0] + m.group(0)[len(url):]

    # « ` » et « * » exclus : marques Markdown autour de l'URL (`http://...`, **http://...**)
    return re.sub(r"https?://[^\s<>\]()`*]+", fix, text), repaired


def sanitize_links(text: str) -> tuple[str, list[str]]:
    """Retire les liens inventés par le modèle : seuls les liens vers des contenus réels du site sont gardés.
    Un lien Markdown inconnu devient son libellé ; une URL nue inconnue est supprimée."""
    allowed, removed = known_urls(), []

    def md(m):
        url = m.group(2).strip()
        if url.rstrip("/") in allowed:
            return m.group(0)
        removed.append(url)
        return m.group(1)

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", md, text)

    def bare(m):
        url = m.group(0).rstrip(".,;:!?»)")
        if url.rstrip("/") in allowed:
            return m.group(0)
        removed.append(url)
        return m.group(0)[len(url):]

    # URL nue, y compris entre parenthèses simples « Titre (http://...) » ; seule la cible d'un lien Markdown
    # « ](http://...) », déjà vérifiée, est ignorée. Constaté avec Gemma 4 : « (http://localhost:8/seniors/navette) »
    # « ` » et « * » ne font pas partie de l'URL : ce sont des marques Markdown (`http://...`, **http://...**)
    text = re.sub(r"(?<!\]\()https?://[^\s<>\]`*]+", bare, text)
    if removed:
        text = re.sub(r"(?<!`)``(?!`)|(?<!\*)\*{4}(?!\*)", "", text)  # marques vidées par une URL retirée
        text = re.sub(r" ?\(\s*\)", "", text)  # parenthèses vidées par une URL retirée
    return text, removed


# Numéro de téléphone français : « 01 30 00 00 00 », « 01.30.00.00.00 », « 0130000000 », ou tronqué (« 01 30 00 00 »)
PHONE = re.compile(r"(?<![\d.,])0[1-9](?:[ .-]?\d{2}){3,4}(?![\d,])")
PHONE_REMOVED = "(numéro non vérifié retiré : voir la page Contact du site)"
SWITCHBOARD = "0130000000"  # accueil de la mairie, qui oriente vers tous les services


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def known_phones() -> dict[str, str]:
    """Numéros de téléphone présents dans les contenus du site : chiffres -> forme affichée sur le site."""
    return {_digits(m.group(0)): m.group(0) for n in all_nodes() for m in PHONE.finditer(n.text)
            if len(_digits(m.group(0))) == 10}


def sanitize_phones(text: str) -> tuple[str, list[str]]:
    """Vérifie chaque numéro de téléphone de la réponse contre ceux du site. Un numéro tronqué qui ne peut
    correspondre qu'à un seul numéro du site est complété ; s'il peut en désigner plusieurs, dont l'accueil de la
    mairie, c'est l'accueil qui est donné, en le disant. Un numéro inconnu est retiré. Constaté avec Gemma 4 :
    « contactez la mairie au 01 30 00 00 » au lieu de 01 30 00 00 00."""
    known, changes = known_phones(), []

    def check(m):
        found = _digits(m.group(0))
        if found in known:
            return m.group(0)
        candidates = [d for d in known if d.startswith(found)]
        if len(candidates) == 1:
            replacement = known[candidates[0]]
        elif SWITCHBOARD in candidates:
            named = "mairie" in text[max(0, m.start() - 40):m.start()].lower()
            replacement = known[SWITCHBOARD] + ("" if named else " (accueil de la mairie)")
        else:
            replacement = PHONE_REMOVED
        changes.append(f"{m.group(0)} -> {replacement}")
        return replacement

    return PHONE.sub(check, text), changes

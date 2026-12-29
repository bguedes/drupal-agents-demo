"""Outils de l'agent Démarches : demandes des usagers dans un CRM simulé (type Salesforce Service Cloud)."""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime

from langchain_core.tools import tool
from pydantic import TypeAdapter, ValidationError

from ..core import config
from ..core.schemas import Demande
from ..knowledge.nodes import plain
from . import schemas as S

log = logging.getLogger("valmont.tools")

# Plusieurs tours peuvent tourner en parallèle (API) : lecture, numérotation et écriture du CRM sous verrou
_crm_lock = threading.Lock()


_demandes = TypeAdapter(list[Demande])


class CrmFileError(RuntimeError):
    """Le fichier du CRM ne respecte plus le format attendu : on s'arrête au lieu de l'écraser."""


def load_crm() -> list[Demande]:
    """Demandes du CRM, chacune validée par le modèle Demande."""
    path = config.CRM_FILE
    if not path.exists():  # premier lancement : on part de l'historique fictif
        path = config.DATA_DIR / "seed" / "crm_demandes.json"
        if not path.exists():
            return []
    try:
        return _demandes.validate_json(path.read_bytes())
    except ValidationError as exc:
        log.error("Fichier CRM invalide (%s) : %s", path, exc)
        raise CrmFileError(f"Fichier CRM invalide : {path}") from exc


@tool(args_schema=S.CreateRequestArgs)
def create_request(category: str, description: str, citizen_name: str, citizen_email: str) -> str:
    """Crée une demande citoyenne dans le CRM de la ville et renvoie son numéro de suivi.
    N'appeler qu'après avoir obtenu le nom et l'adresse e-mail de l'usager. Les arguments (catégorie parmi une
    liste fermée, e-mail valide) sont vérifiés par le schéma avant l'appel."""
    delai = "24 heures" if any(w in plain(description) for w in ("danger", "urgent", "securite")) else "15 jours"
    with _crm_lock:
        demandes = load_crm()
        numero = f"VLM-{config.TODAY.year}-{len(demandes) + 1:04d}"
        demandes.append(Demande(numero=numero, categorie=category, description=description, nom=citizen_name,
                                email=citizen_email, statut="Nouvelle",
                                cree_le=datetime.now().replace(microsecond=0), delai_cible=delai))
        config.CRM_FILE.parent.mkdir(parents=True, exist_ok=True)
        # Écriture atomique : un fichier à moitié écrit ne doit jamais être relu
        tmp = config.CRM_FILE.with_suffix(".tmp")
        tmp.write_bytes(_demandes.dump_json(demandes, indent=2))
        os.replace(tmp, config.CRM_FILE)
    return f"Demande créée : numéro {numero}, catégorie {category}, délai de traitement cible {delai}."


@tool(args_schema=S.RequestStatusArgs)
def get_request_status(request_number: str) -> str:
    """Donne le statut d'une demande citoyenne à partir de son numéro (ex. VLM-2026-0001)."""
    for d in load_crm():
        if d.numero == request_number:  # déjà normalisé par le schéma (majuscules, sans espaces)
            return (f"Demande {d.numero} ({d.categorie}) : statut « {d.statut} », "
                    f"créée le {d.cree_le.date().isoformat()}, délai cible {d.delai_cible}.")
    return "Aucune demande trouvée avec ce numéro."

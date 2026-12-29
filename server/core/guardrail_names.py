"""Noms des garde-fous, partagés par les règles (agents), les outils et la traçabilité.

Ils sont dans le socle pour que les outils et Langfuse puissent nommer un garde-fou sans dépendre des agents."""

# Noms des garde-fous dans la trace (SSE, ligne de commande, Langfuse)
GUARDRAIL_FALLBACK = "recherche_de_repli"
GUARDRAIL_LINKS = "liens_retires"
GUARDRAIL_ROUTE = "routage_de_secours"
GUARDRAIL_EMAIL = "email_non_fourni"
GUARDRAIL_FILTER = "filtre_non_demande"
GUARDRAIL_NEWER = "actualite_plus_recente"
GUARDRAIL_REPAIRED = "appel_outil_repare"
GUARDRAIL_UNSOURCED = "donnee_non_sourcee"
GUARDRAIL_PHONE = "telephone_corrige"
GUARDRAIL_DATE = "date_corrigee"
GUARDRAIL_BLOCK = "bloc_outil_retire"
GUARDRAIL_LINK_REPAIRED = "lien_repare"

# Garde-fous qui complètent une recherche sans corriger le modèle : pas de niveau WARNING dans Langfuse
INFO_GUARDRAILS = frozenset({GUARDRAIL_NEWER})

NEWER_NEWS = "actualites_plus_recentes"  # clé de l'artefact de search_site et de get_opening_hours

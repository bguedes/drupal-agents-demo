"""Génère un export JSON:API fictif d'un site Drupal municipal : « Ville de Valmont-sur-Seine ».

Le contenu contient volontairement quelques incohérences et pages obsolètes,
que le copilote éditorial doit savoir détecter :
  1. Horaires du samedi : la page « Contacter la mairie » dit 9h-12h, la page « État civil » dit fermé.
  2. Tarifs cantine : la page « Restauration scolaire » affiche les tarifs 2024, une actualité annonce ceux de 2026.
  3. Encombrants : la page « Déchets » parle du 1er mardi du mois, une actualité annonce la collecte sur rendez-vous.
  4. Délai passeport : la FAQ dit 2 semaines, la page démarche dit 6 à 8 semaines.
  5. Page « Inscriptions scolaires » restée sur l'année 2023-2024 (non mise à jour depuis 2023).
  6 à 9 : voir scripts/content_extra.py.

Usage : python scripts/generate_fixtures.py
  -> data/jsonapi/node--{page,article,faq,evenement,publication}.json  (format JSON:API, importé dans Drupal, lu sans Docker)
  -> data/csv/{page,article,faq,evenement,publication}.csv             (pour un import dans un vrai Drupal : Feeds, Migrate...)
  -> data/seed/crm_demandes.json                 (historique de demandes du CRM simulé)
"""
import csv
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_agenda import EVENTS, PUBLICATIONS  # noqa: E402
from content_extra import ARTICLES_EXTRA, CRM_SEED, FAQ_EXTRA, PAGES_EXTRA  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "jsonapi"
BASE = "https://www.valmont-sur-seine.fr"

def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, seed))

PAGES = [
    dict(nid=1, alias="/mairie/contact", title="Contacter la mairie", service="Accueil",
         changed="2026-09-02", tags=["mairie", "horaires", "contact"],
         meta="Horaires, adresse et contacts de la mairie de Valmont-sur-Seine.",
         horaires="Lundi au vendredi : 8h30-12h et 13h30-17h30. Samedi : 9h-12h.",
         body="""<p>La mairie de Valmont-sur-Seine vous accueille au 1 place de la République, 78990 Valmont-sur-Seine.</p>
<p>Téléphone : 01 30 00 00 00. Courriel : contact@valmont-sur-seine.fr.</p>
<h2>Horaires d'ouverture</h2><p>Du lundi au vendredi de 8h30 à 12h et de 13h30 à 17h30. Le samedi de 9h à 12h, uniquement pour l'état civil et les retraits de titres d'identité.</p>
<p>La mairie est accessible aux personnes à mobilité réduite. Un parking gratuit de 40 places se trouve derrière l'hôtel de ville.</p>"""),
    dict(nid=2, alias="/demarches/etat-civil", title="État civil : actes de naissance, mariage et décès", service="État civil",
         changed="2025-03-14", tags=["état civil", "actes", "horaires"],
         meta="",
         horaires="Lundi au vendredi : 8h30-12h et 13h30-17h30. Samedi : fermé.",
         body="""<p>Le service état civil délivre les copies et extraits d'actes de naissance, de mariage et de décès pour les événements survenus à Valmont-sur-Seine.</p>
<h2>Comment faire ?</h2><p>La demande est gratuite. Vous pouvez la faire en ligne sur service-public.fr, par courrier, ou au guichet sur présentation d'une pièce d'identité.</p>
<p>Le service est ouvert du lundi au vendredi de 8h30 à 12h et de 13h30 à 17h30. Il est fermé le samedi.</p>
<p>Délai d'envoi par courrier : environ 5 jours ouvrés.</p>"""),
    dict(nid=3, alias="/demarches/carte-identite-passeport", title="Carte d'identité et passeport", service="Titres d'identité",
         changed="2026-04-10", tags=["passeport", "carte d'identité", "rendez-vous"],
         meta="Prendre rendez-vous pour une carte d'identité ou un passeport à Valmont-sur-Seine.",
         horaires="Sur rendez-vous uniquement, du mardi au samedi.",
         body="""<p>Les demandes de carte nationale d'identité et de passeport se font uniquement sur rendez-vous, à prendre en ligne sur le site de la ville ou par téléphone au 01 30 00 00 10.</p>
<h2>Avant le rendez-vous</h2><p>Remplissez une pré-demande sur le site de l'ANTS et munissez-vous du numéro obtenu, d'une photo d'identité de moins de 6 mois, d'un justificatif de domicile de moins d'un an et de votre ancien titre.</p>
<h2>Délais</h2><p>Comptez 6 à 8 semaines entre le rendez-vous et la mise à disposition du titre, davantage avant l'été. Le passeport coûte 86 euros pour un adulte. La carte d'identité est gratuite, sauf en cas de perte ou de vol (25 euros).</p>
<p>Le retrait du titre se fait en mairie, en personne, dans un délai de 3 mois.</p>"""),
    dict(nid=4, alias="/education/restauration-scolaire", title="Restauration scolaire et tarifs de la cantine", service="Éducation",
         changed="2024-08-26", tags=["cantine", "tarifs", "école", "quotient familial"],
         meta="Tarifs et inscription à la cantine des écoles de Valmont-sur-Seine.",
         horaires="",
         body="""<p>Les 5 écoles élémentaires et maternelles de la ville disposent d'un restaurant scolaire. Les repas sont préparés par la cuisine centrale avec 40 % de produits bio ou locaux.</p>
<h2>Tarifs 2024-2025</h2><p>Le prix du repas dépend du quotient familial : tranche A (moins de 600 euros) : 1,10 euro ; tranche B (600 à 1 200 euros) : 2,40 euros ; tranche C (1 200 à 2 000 euros) : 3,60 euros ; tranche D (plus de 2 000 euros) : 4,50 euros.</p>
<h2>Inscription</h2><p>L'inscription se fait sur le Portail Famille avant le 15 juillet. Les menus sont publiés chaque mois sur le site.</p>
<p>Un panier repas est possible en cas d'allergie, sur la base d'un projet d'accueil individualisé (PAI).</p>"""),
    dict(nid=5, alias="/education/inscriptions-scolaires", title="Inscriptions scolaires", service="Éducation",
         changed="2023-02-01", tags=["école", "inscription", "rentrée"],
         meta="",
         horaires="",
         body="""<p>Les inscriptions pour la rentrée scolaire 2023-2024 sont ouvertes du 1er février au 31 mars 2023.</p>
<p>Pièces à fournir : livret de famille, justificatif de domicile de moins de 3 mois, carnet de santé (vaccinations à jour).</p>
<p>Le dossier est à déposer au service Éducation, en mairie, ou par courriel à education@valmont-sur-seine.fr. Un certificat d'inscription vous sera remis, à présenter au directeur de l'école.</p>"""),
    dict(nid=6, alias="/cadre-de-vie/dechets", title="Collecte des déchets et encombrants", service="Propreté",
         changed="2025-01-20", tags=["déchets", "encombrants", "déchetterie", "collecte"],
         meta="Jours de collecte, encombrants et déchetterie à Valmont-sur-Seine.",
         horaires="Déchetterie : du lundi au samedi 9h-12h et 14h-18h, dimanche 9h-12h.",
         body="""<p>Ordures ménagères (bac gris) : collecte le lundi et le jeudi. Emballages et papiers (bac jaune) : le mercredi. Verre : points d'apport volontaire.</p>
<h2>Encombrants</h2><p>Les encombrants sont collectés le premier mardi de chaque mois. Déposez-les sur le trottoir la veille au soir, sans gêner le passage. Maximum 2 m³ par foyer.</p>
<h2>Déchetterie</h2><p>La déchetterie intercommunale, chemin des Prés, est gratuite pour les habitants sur présentation de la carte d'accès. Ouverte du lundi au samedi de 9h à 12h et de 14h à 18h, le dimanche de 9h à 12h.</p>"""),
    dict(nid=7, alias="/demarches/listes-electorales", title="S'inscrire sur les listes électorales", service="Élections",
         changed="2026-01-12", tags=["élections", "vote", "inscription"],
         meta="Comment s'inscrire sur les listes électorales à Valmont-sur-Seine.",
         horaires="",
         body="""<p>L'inscription sur les listes électorales est possible toute l'année. Pour voter à une élection, il faut être inscrit au plus tard le 6e vendredi précédant le scrutin.</p>
<p>Vous pouvez vous inscrire en ligne sur service-public.fr, ou en mairie avec une pièce d'identité et un justificatif de domicile de moins de 3 mois.</p>
<p>Les jeunes recensés à 16 ans sont inscrits automatiquement à 18 ans.</p>"""),
    dict(nid=8, alias="/demarches/urbanisme", title="Urbanisme : permis de construire et déclaration préalable", service="Urbanisme",
         changed="2025-11-05", tags=["urbanisme", "permis de construire", "travaux"],
         meta="Déposer une demande d'autorisation d'urbanisme à Valmont-sur-Seine.",
         horaires="Accueil urbanisme : mardi et jeudi 9h-12h, sur rendez-vous.",
         body="""<p>Les travaux qui modifient l'aspect extérieur d'une construction nécessitent une autorisation : déclaration préalable pour une extension de moins de 20 m², un ravalement ou une clôture ; permis de construire au-delà.</p>
<p>Depuis 2022, les demandes peuvent être déposées en ligne sur le guichet numérique des autorisations d'urbanisme. Délai d'instruction : 1 mois pour une déclaration préalable, 2 mois pour un permis de construire de maison individuelle.</p>
<p>Le plan local d'urbanisme (PLU) est consultable en ligne et en mairie.</p>"""),
    dict(nid=9, alias="/solidarite/ccas", title="CCAS : aides sociales", service="CCAS",
         changed="2026-06-18", tags=["social", "aides", "seniors", "CCAS"],
         meta="Les aides du centre communal d'action sociale de Valmont-sur-Seine.",
         horaires="Lundi, mercredi et vendredi : 9h-12h et 14h-17h.",
         body="""<p>Le centre communal d'action sociale (CCAS) accompagne les habitants en difficulté : aide alimentaire, aide au paiement des factures d'énergie, domiciliation, constitution de dossiers RSA et APA.</p>
<p>Pour les seniors : portage de repas à domicile, téléassistance, colis de fin d'année pour les plus de 70 ans (inscription avant le 31 octobre).</p>
<p>Les rendez-vous se prennent par téléphone au 01 30 00 00 30.</p>"""),
    dict(nid=10, alias="/culture/mediatheque", title="Médiathèque Simone-Veil", service="Culture",
         changed="2026-02-03", tags=["médiathèque", "culture", "horaires"],
         meta="Horaires et inscription à la médiathèque Simone-Veil.",
         horaires="Mardi et vendredi 14h-19h, mercredi et samedi 10h-18h.",
         body="""<p>La médiathèque propose 45 000 documents, des liseuses en prêt et un espace numérique avec accompagnement aux démarches en ligne.</p>
<p>L'inscription est gratuite pour les habitants. Vous pouvez emprunter 10 documents pour 4 semaines.</p>"""),
    dict(nid=11, alias="/sport/piscine", title="Piscine municipale des Tilleuls", service="Sport",
         changed="2026-05-22", tags=["piscine", "sport", "horaires", "tarifs"],
         meta="Horaires et tarifs de la piscine des Tilleuls.",
         horaires="Lundi, mardi, jeudi, vendredi 12h-14h et 17h-20h ; mercredi 10h-19h ; samedi et dimanche 9h-13h.",
         body="""<p>Bassin de 25 mètres et bassin d'apprentissage. Entrée adulte : 4 euros ; enfant et étudiant : 2,50 euros ; carte de 10 entrées : 35 euros.</p>
<p>Des cours de natation pour enfants ont lieu le mercredi après-midi, sur inscription auprès de l'accueil.</p>"""),
    dict(nid=12, alias="/cadre-de-vie/signaler-probleme", title="Signaler un problème sur la voie publique", service="Services techniques",
         changed="2026-03-08", tags=["voirie", "signalement", "éclairage"],
         meta="Signaler un nid-de-poule, un éclairage en panne ou un dépôt sauvage.",
         horaires="",
         body="""<p>Nid-de-poule, éclairage public en panne, dépôt sauvage, tag : signalez-le en ligne via le formulaire de demande, ou par téléphone aux services techniques au 01 30 00 00 40.</p>
<p>Chaque signalement reçoit un numéro de suivi. Les interventions urgentes (danger pour la sécurité) sont traitées sous 24 heures, les autres sous 15 jours.</p>"""),
    dict(nid=13, alias="/vie-associative/location-salles", title="Location de salles municipales", service="Vie associative",
         changed="2025-09-15", tags=["salles", "location", "associations", "fêtes"],
         meta="Louer une salle municipale pour un événement familial ou associatif.",
         horaires="",
         body="""<p>La ville loue trois salles : salle des fêtes (200 personnes), salle Molière (80 personnes) et salle des Lilas (30 personnes).</p>
<p>Tarifs pour un week-end, habitants : salle des fêtes 650 euros, salle Molière 300 euros, salle des Lilas 120 euros. Une caution de 1 000 euros est demandée. Les associations de la ville bénéficient de la gratuité deux fois par an.</p>
<p>La demande doit être faite au moins 2 mois à l'avance.</p>"""),
    dict(nid=14, alias="/petite-enfance/creches", title="Crèches et modes de garde", service="Petite enfance",
         changed="2026-01-30", tags=["crèche", "petite enfance", "garde"],
         meta="Les crèches municipales et le relais petite enfance.",
         horaires="",
         body="""<p>La ville gère deux crèches collectives (60 places) et un relais petite enfance qui informe sur les assistantes maternelles agréées.</p>
<p>Les demandes de place sont examinées en commission d'attribution en mars et en octobre. Le dossier est à déposer à partir du 6e mois de grossesse.</p>"""),
    dict(nid=15, alias="/demarches/recensement-citoyen", title="Recensement citoyen à 16 ans", service="Élections",
         changed="2025-06-02", tags=["recensement", "jeunes", "JDC"],
         meta="",
         horaires="",
         body="""<p>Tout jeune Français doit se faire recenser entre le jour de ses 16 ans et la fin du 3e mois suivant. La démarche se fait en ligne ou en mairie avec une pièce d'identité et le livret de famille.</p>
<p>L'attestation de recensement est demandée pour s'inscrire au permis de conduire et aux examens (baccalauréat).</p>"""),
]

ARTICLES = [
    dict(nid=101, alias="/actualites/nouveaux-tarifs-cantine-2026", title="Nouveaux tarifs de la cantine à partir de janvier 2026",
         changed="2025-12-10", tags=["cantine", "tarifs", "école"],
         meta="Le conseil municipal a voté les nouveaux tarifs de la restauration scolaire.",
         body="""<p>Le conseil municipal du 4 décembre 2025 a voté une nouvelle grille tarifaire pour la restauration scolaire, applicable au 5 janvier 2026.</p>
<p>Tranche A (moins de 600 euros) : 1 euro ; tranche B (600 à 1 200 euros) : 2,30 euros ; tranche C (1 200 à 2 000 euros) : 3,80 euros ; tranche D (plus de 2 000 euros) : 4,90 euros.</p>
<p>Une nouvelle tranche E est créée pour les quotients supérieurs à 3 000 euros : 5,60 euros.</p>"""),
    dict(nid=102, alias="/actualites/encombrants-sur-rendez-vous", title="Encombrants : la collecte passe sur rendez-vous",
         changed="2026-02-15", tags=["encombrants", "déchets", "collecte"],
         meta="",
         body="""<p>À partir du 1er mars 2026, la collecte mensuelle des encombrants est remplacée par une collecte sur rendez-vous.</p>
<p>Prenez rendez-vous en ligne ou au 01 30 00 00 50 : un agent passe chez vous dans un délai de 10 jours. Le service reste gratuit, dans la limite de 2 m³ par passage.</p>"""),
    dict(nid=103, alias="/actualites/fermeture-piscine-vidange", title="Fermeture de la piscine pour vidange",
         changed="2026-11-20", tags=["piscine", "travaux"],
         meta="La piscine des Tilleuls sera fermée du 21 décembre 2026 au 4 janvier 2027.",
         body="""<p>La piscine des Tilleuls sera fermée du 21 décembre 2026 au 4 janvier 2027 inclus pour la vidange annuelle et le remplacement des vestiaires.</p>
<p>Pendant la fermeture, les abonnés peuvent accéder gratuitement à la piscine intercommunale de Montigny.</p>"""),
    dict(nid=104, alias="/actualites/travaux-rue-pasteur", title="Travaux rue Pasteur : circulation alternée",
         changed="2026-10-05", tags=["travaux", "voirie", "circulation"],
         meta="Travaux de réfection de la chaussée rue Pasteur jusqu'au 18 décembre 2026.",
         body="""<p>Des travaux de réfection de la chaussée et de remplacement des réseaux d'eau ont lieu rue Pasteur du 12 octobre au 18 décembre 2026.</p>
<p>La circulation se fait en alternat entre 8h et 17h. La ligne de bus 12 est déviée par l'avenue Jean-Jaurès.</p>"""),
    dict(nid=105, alias="/actualites/marche-de-noel-2026", title="Le marché de Noël revient place de la République",
         changed="2026-11-28", tags=["événement", "noël", "commerces"],
         meta="Marché de Noël du 11 au 14 décembre 2026.",
         body="""<p>Le marché de Noël se tient du 11 au 14 décembre 2026 place de la République : 40 exposants, patinoire pour les enfants et concert de la chorale municipale le samedi à 18h.</p>"""),
]

FAQ = [
    dict(nid=201, alias="/faq/delai-passeport", title="Quel est le délai pour obtenir un passeport ?", changed="2024-01-15",
         tags=["passeport"], body="<p>Le délai moyen est de 2 semaines après le rendez-vous en mairie.</p>"),
    dict(nid=202, alias="/faq/justificatif-domicile", title="Quels justificatifs de domicile sont acceptés ?", changed="2025-05-10",
         tags=["démarches"], body="<p>Facture d'électricité, de gaz, d'eau ou de téléphone fixe, avis d'imposition, quittance de loyer d'un organisme, attestation d'assurance habitation. Le document doit dater de moins d'un an pour les titres d'identité et de moins de 3 mois pour les autres démarches.</p>"),
    dict(nid=203, alias="/faq/acte-naissance-gratuit", title="La demande d'acte de naissance est-elle payante ?", changed="2025-03-14",
         tags=["état civil"], body="<p>Non, la demande d'acte d'état civil est gratuite. Méfiez-vous des sites privés qui facturent ce service.</p>"),
    dict(nid=204, alias="/faq/carte-dechetterie", title="Comment obtenir la carte d'accès à la déchetterie ?", changed="2025-01-20",
         tags=["déchetterie"], body="<p>Faites la demande en ligne avec un justificatif de domicile. La carte est envoyée par courrier sous 15 jours.</p>"),
    dict(nid=205, alias="/faq/portail-famille", title="J'ai oublié mon mot de passe du Portail Famille", changed="2026-03-01",
         tags=["école", "cantine"], body="<p>Cliquez sur « Mot de passe oublié » sur la page de connexion. Si vous n'avez plus accès à votre courriel, contactez le service Éducation au 01 30 00 00 20.</p>"),
    dict(nid=206, alias="/faq/nid-de-poule", title="Combien de temps pour réparer un nid-de-poule ?", changed="2026-03-08",
         tags=["voirie"], body="<p>Les interventions non urgentes sont réalisées sous 15 jours après le signalement.</p>"),
]

PAGES += PAGES_EXTRA
ARTICLES += ARTICLES_EXTRA
FAQ += FAQ_EXTRA


def node(bundle: str, d: dict) -> dict:
    attrs = {
        "drupal_internal__nid": d["nid"],
        "title": d["title"],
        "status": True,
        "langcode": "fr",
        "created": d["changed"] + "T09:00:00+01:00",
        "changed": d["changed"] + "T09:00:00+01:00",
        "path": {"alias": d["alias"], "langcode": "fr"},
        "body": {"value": d["body"], "format": "basic_html", "summary": ""},
        "field_tags": d.get("tags", []),
    }
    if bundle == "page":
        attrs["field_service"] = d["service"]
        attrs["field_horaires"] = d.get("horaires", "")
    if bundle in ("page", "article", "evenement", "publication"):
        attrs["field_meta_description"] = d.get("meta", "")
    if bundle == "evenement":  # champs date Drupal « date seule » : AAAA-MM-JJ en JSON:API
        attrs["field_date_debut"] = d["start"]
        attrs["field_date_fin"] = d.get("end") or None
        attrs["field_lieu"] = d["place"]
        attrs["field_categorie"] = d["category"]
    if bundle == "publication":
        attrs["field_numero"] = d["number"]
        attrs["field_periode"] = d["period"]
        attrs["field_date_parution"] = d["published"]
    return {
        "type": f"node--{bundle}",
        "id": uid(BASE + d["alias"]),
        "attributes": attrs,
        "links": {"self": {"href": f"{BASE}/jsonapi/node/{bundle}/{uid(BASE + d['alias'])}"}},
    }

CSV_COLUMNS = ["nid", "uuid", "title", "alias", "changed", "service", "horaires", "tags", "meta", "body"]
# Colonnes propres à certains types (clé du dictionnaire source -> colonne CSV)
CSV_EXTRA = {
    "evenement": {"start": "date_debut", "end": "date_fin", "place": "lieu", "category": "categorie"},
    "publication": {"number": "numero", "period": "periode", "published": "date_parution"},
}
BUNDLES = (("page", PAGES), ("article", ARTICLES), ("faq", FAQ), ("evenement", EVENTS), ("publication", PUBLICATIONS))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (DATA / "csv").mkdir(exist_ok=True)
    (DATA / "seed").mkdir(exist_ok=True)
    for bundle, items in BUNDLES:
        doc = {"jsonapi": {"version": "1.0"}, "data": [node(bundle, d) for d in items],
               "links": {"self": {"href": f"{BASE}/jsonapi/node/{bundle}"}}}
        (OUT / f"node--{bundle}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        with open(DATA / "csv" / f"{bundle}.csv", "w", newline="", encoding="utf-8") as f:
            extra = CSV_EXTRA.get(bundle, {})
            w = csv.DictWriter(f, fieldnames=CSV_COLUMNS + list(extra.values()))
            w.writeheader()
            for d in items:
                w.writerow({"nid": d["nid"], "uuid": uid(BASE + d["alias"]), "title": d["title"], "alias": d["alias"],
                            "changed": d["changed"], "service": d.get("service", ""), "horaires": d.get("horaires", ""),
                            "tags": "|".join(d.get("tags", [])), "meta": d.get("meta", ""), "body": d["body"],
                            **{col: d.get(key, "") for key, col in extra.items()}})
        print(f"{bundle}: {len(items)} contenus")
    (DATA / "seed" / "crm_demandes.json").write_text(json.dumps(CRM_SEED, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(f"CRM : {len(CRM_SEED)} demandes d'historique")

if __name__ == "__main__":
    main()

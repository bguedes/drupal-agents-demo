"""Contenus supplémentaires du site fictif de Valmont-sur-Seine (importés par generate_fixtures.py).

Défauts volontaires supplémentaires :
  6. Accueil de loisirs : la page donne le 15 janvier comme date limite d'inscription pour les vacances d'hiver,
     une actualité annonce le 9 janvier 2027.
  7. Conservatoire : la page affiche 180 euros par an, la FAQ 150 euros.
  8. Stationnement résident : la page affiche 15 euros par mois, une actualité annonce 20 euros au 1er janvier 2027.
  9. Page « PACS » non mise à jour depuis 2022, sans meta description.
"""

PAGES_EXTRA = [
    dict(nid=16, alias="/demarches/mariage", title="Se marier à Valmont-sur-Seine", service="État civil",
         changed="2026-02-20", tags=["mariage", "état civil", "cérémonie"],
         meta="Constituer un dossier de mariage et réserver une date de cérémonie en mairie.",
         horaires="",
         body="""<p>Le mariage peut être célébré à Valmont-sur-Seine si l'un des futurs époux ou l'un de leurs parents y a son domicile ou sa résidence.</p>
<h2>Le dossier</h2><p>Retirez le dossier en mairie ou téléchargez-le sur le site. Il doit être déposé complet au moins 2 mois avant la date souhaitée, en présence des deux futurs époux. Pièces : pièces d'identité, justificatifs de domicile, copies intégrales d'actes de naissance de moins de 3 mois, informations sur les témoins (2 à 4).</p>
<h2>Les cérémonies</h2><p>Les mariages sont célébrés le vendredi après-midi et le samedi, dans la salle des mariages de l'hôtel de ville (60 places).</p>"""),
    dict(nid=17, alias="/demarches/pacs", title="Conclure un PACS", service="État civil",
         changed="2022-05-03", tags=["PACS", "état civil"],
         meta="",
         horaires="",
         body="""<p>Depuis le 1er novembre 2017, le pacte civil de solidarité (PACS) s'enregistre en mairie et non plus au tribunal.</p>
<p>Les partenaires prennent rendez-vous avec le service état civil, puis se présentent ensemble avec la convention de PACS signée, la déclaration conjointe (formulaire cerfa n° 15725), leurs pièces d'identité et leurs actes de naissance de moins de 3 mois.</p>
<p>Pour toute question, le service est joignable en 2022 au 01 30 00 00 11.</p>"""),
    dict(nid=18, alias="/demarches/cimetiere", title="Cimetière communal et concessions", service="Cimetière",
         changed="2025-10-02", tags=["cimetière", "concessions", "funéraire"],
         meta="Horaires du cimetière et tarifs des concessions funéraires.",
         horaires="Du 1er avril au 31 octobre : 8h-19h. Du 1er novembre au 31 mars : 8h30-17h30.",
         body="""<p>Le cimetière communal se trouve route de Montigny. Il dispose d'un columbarium et d'un jardin du souvenir.</p>
<h2>Concessions</h2><p>Tarifs : concession de 15 ans 250 euros, de 30 ans 520 euros, de 50 ans 900 euros. Case de columbarium pour 15 ans : 400 euros.</p>
<p>Le renouvellement d'une concession arrivée à échéance peut être demandé dans les 2 ans qui suivent.</p>"""),
    dict(nid=19, alias="/cadre-de-vie/stationnement-residents", title="Stationnement : la carte résident", service="Stationnement",
         changed="2025-04-11", tags=["stationnement", "carte résident", "tarifs"],
         meta="Obtenir une carte de stationnement résident en centre-ville.",
         horaires="",
         body="""<p>Le stationnement est payant en centre-ville du lundi au samedi de 9h à 19h. Les habitants des zones payantes peuvent obtenir une carte résident.</p>
<h2>Tarifs</h2><p>Carte résident : 15 euros par mois, ou 150 euros par an. Elle permet de stationner sans limite de durée dans la zone de son domicile.</p>
<p>La demande se fait en ligne avec la carte grise du véhicule et un justificatif de domicile de moins de 3 mois. Une seule carte par foyer.</p>"""),
    dict(nid=20, alias="/vie-municipale/conseil-municipal", title="Le conseil municipal", service="Vie municipale",
         changed="2026-09-30", tags=["conseil municipal", "élus", "délibérations"],
         meta="Composition, séances et délibérations du conseil municipal.",
         horaires="",
         body="""<p>Le conseil municipal compte 33 élus. Il se réunit au moins une fois par trimestre, en séance publique, dans la salle du conseil de l'hôtel de ville.</p>
<p>Les séances sont retransmises en direct sur le site de la ville. Les délibérations et les comptes rendus sont publiés en ligne dans un délai d'une semaine.</p>
<p>Prochaines séances : 17 décembre 2026 (vote du budget 2027), 11 mars 2027.</p>"""),
    dict(nid=21, alias="/securite/police-municipale", title="Police municipale et objets trouvés", service="Police municipale",
         changed="2026-04-22", tags=["police municipale", "objets trouvés", "sécurité"],
         meta="Contacter la police municipale, déclarer ou récupérer un objet trouvé.",
         horaires="Du lundi au samedi de 8h à 20h. Accueil du public : du lundi au vendredi de 9h à 12h et de 14h à 17h.",
         body="""<p>La police municipale veille à la tranquillité publique, au respect du stationnement et à la sécurité aux abords des écoles. Téléphone : 01 30 00 00 17. En cas d'urgence, composez le 17.</p>
<h2>Objets trouvés</h2><p>Les objets trouvés sur la voie publique sont conservés un an au poste de police municipale, 4 rue des Écoles. Présentez une pièce d'identité pour récupérer un objet.</p>
<h2>Opération tranquillité vacances</h2><p>Pendant vos absences, la police municipale peut surveiller votre domicile. Inscription en ligne au moins 3 jours avant le départ.</p>"""),
    dict(nid=22, alias="/enfance/accueil-de-loisirs", title="Accueil de loisirs : mercredis et vacances", service="Enfance",
         changed="2025-09-01", tags=["loisirs", "vacances", "enfants", "inscription"],
         meta="Inscrire son enfant à l'accueil de loisirs le mercredi et pendant les vacances.",
         horaires="Mercredis et vacances scolaires : 7h30-18h30.",
         body="""<p>Deux accueils de loisirs reçoivent les enfants de 3 à 11 ans le mercredi et pendant les vacances scolaires : Les Lucioles (maternelle) et Le Grand Chêne (élémentaire).</p>
<h2>Inscriptions</h2><p>Les inscriptions se font sur le Portail Famille. Pour les vacances d'hiver, elles sont ouvertes jusqu'au 15 janvier. Pour les vacances de printemps, jusqu'au 15 mars.</p>
<h2>Tarifs</h2><p>Le prix de la journée dépend du quotient familial, de 3 euros à 18 euros, repas et goûter compris.</p>"""),
    dict(nid=23, alias="/culture/conservatoire", title="Conservatoire de musique et de danse", service="Culture",
         changed="2025-06-15", tags=["conservatoire", "musique", "danse", "tarifs"],
         meta="Cours de musique et de danse au conservatoire municipal.",
         horaires="Du lundi au vendredi de 14h à 21h, le samedi de 9h à 17h.",
         body="""<p>Le conservatoire accueille 450 élèves à partir de 5 ans : éveil musical, 18 instruments, chorales, danse classique et contemporaine.</p>
<h2>Tarifs</h2><p>Pour les habitants : 180 euros par an pour un cursus complet (formation musicale et instrument), 120 euros pour la danse. Réduction de 20 % à partir du deuxième enfant inscrit.</p>
<p>Les inscriptions des nouveaux élèves ont lieu en juin, dans la limite des places disponibles.</p>"""),
    dict(nid=24, alias="/solidarite/logement-social", title="Demande de logement social", service="Logement",
         changed="2026-05-05", tags=["logement", "social", "HLM"],
         meta="Déposer ou renouveler une demande de logement social.",
         horaires="Permanence logement : mardi et jeudi de 9h à 12h, sur rendez-vous.",
         body="""<p>La demande de logement social se fait en ligne sur le portail national de la demande de logement social, ou au service Logement de la mairie. Un numéro unique d'enregistrement vous est attribué.</p>
<p>La demande est valable un an et doit être renouvelée chaque année, à la date anniversaire. Sans renouvellement, elle est radiée.</p>
<p>Le service Logement vous aide à constituer votre dossier lors de ses permanences.</p>"""),
    dict(nid=25, alias="/vie-associative/subventions", title="Subventions aux associations", service="Vie associative",
         changed="2026-10-01", tags=["associations", "subventions"],
         meta="Demander une subvention municipale pour son association.",
         horaires="",
         body="""<p>La ville soutient les 140 associations valmontaises par des subventions, le prêt de salles et de matériel.</p>
<p>Les demandes de subvention pour l'année 2027 sont à déposer en ligne avant le 31 janvier 2027, avec le bilan de l'année écoulée, le budget prévisionnel et les statuts à jour.</p>"""),
    dict(nid=26, alias="/cadre-de-vie/jardins-familiaux", title="Jardins familiaux", service="Espaces verts",
         changed="2024-03-18", tags=["jardins", "espaces verts", "nature"],
         meta="",
         horaires="",
         body="""<p>La ville met à disposition 48 parcelles de jardins familiaux de 100 m², rue des Vergers. Chaque parcelle dispose d'un abri et d'un accès à l'eau.</p>
<p>Loyer annuel : 60 euros. La liste d'attente compte environ 2 ans. Inscription auprès du service Espaces verts.</p>"""),
    dict(nid=27, alias="/emploi/offres", title="Travailler pour la ville", service="Ressources humaines",
         changed="2026-11-15", tags=["emploi", "recrutement", "stages"],
         meta="Offres d'emploi, stages et jobs d'été à la mairie de Valmont-sur-Seine.",
         horaires="",
         body="""<p>La ville emploie 420 agents dans 60 métiers. Les offres d'emploi sont publiées sur le site et sur la plateforme Place de l'emploi public.</p>
<p>Jobs d'été : les candidatures pour l'été 2027 sont ouvertes jusqu'au 28 février 2027, à partir de 18 ans. Stages : candidature spontanée auprès du service Ressources humaines.</p>"""),
    dict(nid=28, alias="/seniors/navette", title="Navette seniors", service="CCAS",
         changed="2026-03-25", tags=["seniors", "transport", "CCAS"],
         meta="Une navette gratuite pour les plus de 65 ans.",
         horaires="Mardi et vendredi matin, de 9h à 12h.",
         body="""<p>Une navette gratuite conduit les habitants de plus de 65 ans au marché, au centre commercial et aux équipements municipaux, le mardi et le vendredi matin.</p>
<p>Réservation obligatoire la veille avant 16h auprès du CCAS, au 01 30 00 00 30.</p>"""),
]

ARTICLES_EXTRA = [
    dict(nid=106, alias="/actualites/inscriptions-vacances-hiver-2027", title="Vacances d'hiver : inscriptions à l'accueil de loisirs",
         changed="2026-12-01", tags=["loisirs", "vacances", "inscription"],
         meta="Inscriptions à l'accueil de loisirs pour les vacances d'hiver 2027 jusqu'au 9 janvier.",
         body="""<p>Les inscriptions à l'accueil de loisirs pour les vacances d'hiver (du 13 au 24 février 2027) sont ouvertes sur le Portail Famille jusqu'au 9 janvier 2027.</p>
<p>Au programme : sortie à la patinoire, ateliers cirque et un séjour neige de 5 jours pour les 8-11 ans (24 places).</p>"""),
    dict(nid=107, alias="/actualites/tarif-carte-resident-2027", title="Stationnement : nouveau tarif de la carte résident au 1er janvier 2027",
         changed="2026-11-05", tags=["stationnement", "carte résident", "tarifs"],
         meta="",
         body="""<p>Par délibération du 24 octobre 2026, le tarif de la carte résident passe à 20 euros par mois, ou 200 euros par an, à compter du 1er janvier 2027.</p>
<p>Les cartes annuelles achetées avant cette date restent valables jusqu'à leur échéance.</p>"""),
    dict(nid=108, alias="/actualites/budget-participatif-2027", title="Budget participatif : votez pour vos projets préférés",
         changed="2026-11-10", tags=["budget participatif", "démocratie locale"],
         meta="Votez jusqu'au 20 décembre 2026 pour les projets du budget participatif.",
         body="""<p>Les habitants ont déposé 64 projets pour le budget participatif 2027, doté de 300 000 euros. Après étude, 22 projets sont soumis au vote.</p>
<p>Le vote est ouvert en ligne et en mairie jusqu'au 20 décembre 2026, à partir de 16 ans. Chaque habitant peut voter pour 3 projets.</p>"""),
    dict(nid=109, alias="/actualites/plan-grand-froid", title="Plan grand froid : le CCAS se mobilise",
         changed="2026-12-03", tags=["seniors", "CCAS", "solidarité", "hiver"],
         meta="Inscrivez-vous sur le registre des personnes fragiles.",
         body="""<p>Pendant l'hiver, le CCAS contacte régulièrement les personnes âgées ou isolées inscrites sur le registre des personnes fragiles.</p>
<p>L'inscription est gratuite et confidentielle, au 01 30 00 00 30. Un proche peut faire la démarche avec l'accord de la personne.</p>"""),
    dict(nid=110, alias="/actualites/coupure-eau-quartier-gare", title="Coupure d'eau programmée quartier de la Gare",
         changed="2026-12-08", tags=["travaux", "eau", "réseaux"],
         meta="Coupure d'eau le 17 décembre 2026 de 8h à 14h.",
         body="""<p>En raison de travaux sur le réseau, l'eau sera coupée le jeudi 17 décembre 2026 de 8h à 14h dans les rues de la Gare, Victor-Hugo et des Peupliers.</p>
<p>Des bouteilles d'eau seront distribuées aux personnes âgées inscrites au CCAS.</p>"""),
    dict(nid=111, alias="/actualites/recensement-population-2027", title="Recensement de la population 2027",
         changed="2026-12-05", tags=["recensement", "INSEE"],
         meta="Le recensement de la population a lieu du 21 janvier au 27 février 2027.",
         body="""<p>Le recensement de la population se déroule du 21 janvier au 27 février 2027 auprès d'un échantillon de foyers. Les foyers concernés reçoivent un courrier.</p>
<p>Les agents recenseurs portent une carte officielle signée par le maire. Vous pouvez répondre en ligne avec les codes qu'ils vous remettent.</p>"""),
    dict(nid=112, alias="/actualites/nouvelle-piste-cyclable", title="Une nouvelle piste cyclable avenue Jean-Jaurès",
         changed="2026-09-12", tags=["vélo", "mobilité", "travaux"],
         meta="1,8 km de piste cyclable sécurisée entre la gare et le lycée.",
         body="""<p>Une piste cyclable bidirectionnelle de 1,8 km relie désormais la gare au lycée Condorcet par l'avenue Jean-Jaurès.</p>
<p>40 nouveaux arceaux de stationnement vélo ont été installés près de la gare.</p>"""),
]

FAQ_EXTRA = [
    dict(nid=207, alias="/faq/tarif-conservatoire", title="Combien coûte l'inscription au conservatoire ?", changed="2024-09-02",
         tags=["conservatoire", "tarifs"], body="<p>Pour les habitants, le cursus complet coûte 150 euros par an. La danse coûte 120 euros par an.</p>"),
    dict(nid=208, alias="/faq/objet-perdu", title="J'ai perdu un objet dans la rue, que faire ?", changed="2026-04-22",
         tags=["objets trouvés", "police municipale"], body="<p>Contactez la police municipale au 01 30 00 00 17 ou passez au poste, 4 rue des Écoles, avec une pièce d'identité. Les objets sont conservés un an.</p>"),
    dict(nid=209, alias="/faq/delai-mariage", title="Combien de temps à l'avance déposer un dossier de mariage ?", changed="2026-02-20",
         tags=["mariage"], body="<p>Le dossier complet doit être déposé au moins 2 mois avant la date de la cérémonie. Les dates du printemps et de l'été sont réservées très tôt : anticipez de 6 mois à un an.</p>"),
    dict(nid=210, alias="/faq/renouveler-logement-social", title="Comment renouveler ma demande de logement social ?", changed="2026-05-05",
         tags=["logement"], body="<p>Le renouvellement se fait en ligne sur le portail national, un mois avant la date anniversaire de votre demande. Vous recevez un rappel par courriel.</p>"),
    dict(nid=211, alias="/faq/stationnement-visiteur", title="Mes visiteurs peuvent-ils stationner avec ma carte résident ?", changed="2025-04-11",
         tags=["stationnement"], body="<p>Non, la carte résident est attachée à un véhicule. Vos visiteurs paient le stationnement horaire à l'horodateur ou par application mobile.</p>"),
    dict(nid=212, alias="/faq/salle-gratuite-association", title="Mon association peut-elle obtenir une salle gratuitement ?", changed="2025-09-15",
         tags=["associations", "salles"], body="<p>Oui, les associations de la ville bénéficient de la gratuité deux fois par an. Faites la demande au moins 2 mois à l'avance.</p>"),
    dict(nid=213, alias="/faq/voter-budget-participatif", title="Qui peut voter au budget participatif ?", changed="2026-11-10",
         tags=["budget participatif"], body="<p>Tous les habitants de Valmont-sur-Seine à partir de 16 ans, sans condition de nationalité.</p>"),
    dict(nid=214, alias="/faq/encombrants-rdv", title="Comment me débarrasser d'un meuble ou d'un électroménager ?", changed="2026-03-02",
         tags=["encombrants", "déchets"], body="<p>Prenez rendez-vous pour la collecte des encombrants en ligne ou au 01 30 00 00 50, ou déposez-le gratuitement à la déchetterie avec votre carte d'accès.</p>"),
]

# Historique du CRM simulé : demandes déjà traitées ou en cours (pour tester le suivi de demande)
CRM_SEED = [
    {"numero": "VLM-2026-0001", "categorie": "voirie", "description": "Nid-de-poule profond devant le 8 avenue Jean-Jaurès",
     "nom": "Claire Martin", "email": "claire.martin@example.com", "statut": "Clôturée", "cree_le": "2026-09-14T10:12:00", "delai_cible": "15 jours"},
    {"numero": "VLM-2026-0002", "categorie": "proprete", "description": "Dépôt sauvage de cartons rue des Peupliers",
     "nom": "Karim Benali", "email": "k.benali@example.com", "statut": "Clôturée", "cree_le": "2026-10-02T08:45:00", "delai_cible": "15 jours"},
    {"numero": "VLM-2026-0003", "categorie": "voirie", "description": "Lampadaire clignotant à l'angle rue Pasteur et rue de la Gare",
     "nom": "Sophie Durand", "email": "sophie.durand@example.com", "statut": "En cours", "cree_le": "2026-11-20T18:30:00", "delai_cible": "15 jours"},
    {"numero": "VLM-2026-0004", "categorie": "encombrants", "description": "Rendez-vous pour l'enlèvement d'un canapé et d'un matelas, 3 rue des Vergers",
     "nom": "Lucas Petit", "email": "lucas.petit@example.com", "statut": "Planifiée le 18/12/2026", "cree_le": "2026-12-04T09:05:00", "delai_cible": "15 jours"},
    {"numero": "VLM-2026-0005", "categorie": "voirie", "description": "Plaque d'égout descellée et dangereuse devant l'école Jules-Ferry",
     "nom": "Nathalie Roux", "email": "n.roux@example.com", "statut": "Clôturée", "cree_le": "2026-12-07T07:50:00", "delai_cible": "24 heures"},
    {"numero": "VLM-2026-0006", "categorie": "education", "description": "Erreur de facturation de la cantine sur le Portail Famille en novembre",
     "nom": "Thomas Leroy", "email": "thomas.leroy@example.com", "statut": "En attente de l'usager", "cree_le": "2026-12-09T14:20:00", "delai_cible": "15 jours"},
]

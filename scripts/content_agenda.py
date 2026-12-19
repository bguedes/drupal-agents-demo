"""Agenda et publications du site fictif de Valmont-sur-Seine (importés par generate_fixtures.py).

- EVENTS       -> type Drupal « evenement »   : date de début, date de fin (optionnelle), lieu, catégorie
- PUBLICATIONS -> type Drupal « publication » : numéro, période couverte, date de parution

Le Téléthon (décembre 2026) est volontairement passé : il ne doit plus apparaître dans l'agenda à venir.
"""

EVENTS = [
    dict(nid=301, alias="/agenda/concert-noel-conservatoire", title="Concert de Noël des élèves du conservatoire",
         changed="2026-11-30", start="2026-12-20", end="", place="Église Saint-Martin", category="Concert",
         tags=["concert", "conservatoire", "noël"],
         meta="Concert de Noël des élèves du conservatoire, dimanche 20 décembre 2026 à 17h, église Saint-Martin.",
         body="""<p>Les élèves et les professeurs du conservatoire municipal donnent leur concert de Noël le dimanche 20 décembre 2026 à 17h, en l'église Saint-Martin.</p>
<p>Au programme : chants de Noël du monde entier, ensemble de cordes et chorale des enfants.</p>
<p>Entrée libre dans la limite des places disponibles. Durée : environ 1h15.</p>"""),
    dict(nid=302, alias="/agenda/voeux-du-maire-2027", title="Cérémonie des vœux du maire à la population",
         changed="2026-12-01", start="2027-01-09", end="", place="Salle des fêtes", category="Vie municipale",
         tags=["conseil municipal", "vœux"],
         meta="Vœux du maire aux habitants le samedi 9 janvier 2027 à 18h30, salle des fêtes.",
         body="""<p>Le maire et le conseil municipal présentent leurs vœux aux habitants le samedi 9 janvier 2027 à 18h30, à la salle des fêtes.</p>
<p>La cérémonie est ouverte à tous, sans inscription. Elle sera suivie d'un moment convivial.</p>"""),
    dict(nid=303, alias="/agenda/nuit-de-la-lecture-2027", title="Nuit de la lecture : contes, jeux et lectures à voix haute",
         changed="2026-12-08", start="2027-01-17", end="", place="Médiathèque Simone-Veil", category="Lecture",
         tags=["médiathèque", "culture", "lecture"],
         meta="",
         body="""<p>La médiathèque Simone-Veil reste ouverte de 16h à 22h le dimanche 17 janvier 2027 pour la Nuit de la lecture.</p>
<p>Heure du conte pour les 3-6 ans à 16h30, jeux de société en famille, lectures à voix haute par les bibliothécaires et scène ouverte à 20h.</p>
<p>Gratuit, sans réservation, sauf pour l'heure du conte (inscription à l'accueil de la médiathèque).</p>"""),
    dict(nid=304, alias="/agenda/conseil-municipal-11-mars-2027", title="Séance publique du conseil municipal",
         changed="2026-12-18", start="2027-03-11", end="", place="Hôtel de ville, salle du conseil", category="Démocratie locale",
         tags=["conseil municipal", "associations"],
         meta="Conseil municipal du jeudi 11 mars 2027 à 19h : subventions aux associations et budget participatif.",
         body="""<p>Le conseil municipal se réunit le jeudi 11 mars 2027 à 19h, en salle du conseil de l'hôtel de ville.</p>
<p>À l'ordre du jour : attribution des subventions aux associations, résultats du budget participatif, point d'étape sur les travaux de l'école Jules-Ferry.</p>
<p>La séance est publique. Elle est aussi retransmise en direct sur le site de la ville.</p>"""),
    dict(nid=305, alias="/agenda/exposition-la-seine-au-fil-des-saisons", title="Exposition photo « La Seine au fil des saisons »",
         changed="2026-12-10", start="2027-02-01", end="2027-02-28", place="Hall de l'hôtel de ville", category="Exposition",
         tags=["exposition", "culture", "photo"],
         meta="Exposition des photographes amateurs du club photo de Valmont, du 1er au 28 février 2027.",
         body="""<p>Le club photo de Valmont expose 40 tirages consacrés aux bords de Seine, du 1er au 28 février 2027, dans le hall de l'hôtel de ville.</p>
<p>Visible aux horaires d'ouverture de la mairie. Entrée libre.</p>"""),
    dict(nid=306, alias="/agenda/telethon-2026", title="Téléthon 2026 : défis sportifs et animations",
         changed="2026-11-15", start="2026-12-05", end="2026-12-06", place="Gymnase des Tilleuls", category="Solidarité",
         tags=["solidarité", "sport", "associations"],
         meta="Téléthon les 5 et 6 décembre 2026 au gymnase des Tilleuls.",
         body="""<p>Les associations de la ville se mobilisent pour le Téléthon les samedi 5 et dimanche 6 décembre 2026 au gymnase des Tilleuls : relais de natation, tournoi de basket, vente de crêpes.</p>
<p>Tous les bénéfices sont reversés à l'AFM-Téléthon.</p>"""),
]

PUBLICATIONS = [
    dict(nid=401, alias="/publications/valmont-le-mag-58", title="Valmont le Mag n°58", changed="2026-12-01",
         number=58, period="Décembre 2026 – Janvier 2027", published="2026-12-01",
         tags=["magazine", "budget", "budget participatif"],
         meta="Au sommaire : le budget 2027 expliqué, les lauréats du budget participatif, le dossier « bien vieillir à Valmont » et l'agenda des fêtes de fin d'année.",
         body="""<p>Au sommaire de ce numéro :</p>
<h2>Budget 2027 : ce qui change</h2><p>Les grandes lignes du budget voté par le conseil municipal le 17 décembre : rénovation de l'école Jules-Ferry, extension de la piste cyclable des bords de Seine, pas de hausse des taux d'imposition.</p>
<h2>Budget participatif</h2><p>Les projets lauréats de l'édition 2027 et le calendrier de leur réalisation.</p>
<h2>Dossier : bien vieillir à Valmont</h2><p>Portage de repas, téléassistance, ateliers mémoire : les services du CCAS pour les seniors.</p>
<h2>Agenda</h2><p>Les rendez-vous des fêtes de fin d'année et du mois de janvier.</p>"""),
    dict(nid=402, alias="/publications/valmont-le-mag-57", title="Valmont le Mag n°57", changed="2026-10-01",
         number=57, period="Octobre – Novembre 2026", published="2026-10-01",
         tags=["magazine", "travaux", "école"],
         meta="Au sommaire : le bilan des travaux de l'été dans les écoles, la rentrée en chiffres et le portrait des nouveaux commerçants du centre-ville.",
         body="""<p>Au sommaire de ce numéro :</p>
<h2>Travaux de l'été</h2><p>Le bilan des chantiers réalisés dans les écoles pendant les vacances.</p>
<h2>La rentrée en chiffres</h2><p>Effectifs, nouvelles classes et accueil périscolaire.</p>
<h2>Commerces</h2><p>Portrait des nouveaux commerçants du centre-ville.</p>"""),
    dict(nid=403, alias="/publications/valmont-le-mag-56", title="Valmont le Mag n°56", changed="2026-08-01",
         number=56, period="Août – Septembre 2026", published="2026-08-01",
         tags=["magazine", "associations", "sport"],
         meta="Au sommaire : le forum des associations, la nouvelle saison sportive et les inscriptions au conservatoire.",
         body="""<p>Au sommaire de ce numéro :</p>
<h2>Forum des associations</h2><p>Le programme du forum du 5 septembre et la liste des associations présentes.</p>
<h2>Sport</h2><p>La nouvelle saison sportive et les créneaux de la piscine des Tilleuls.</p>
<h2>Conservatoire</h2><p>Les inscriptions et les nouveaux cours de l'année.</p>"""),
]

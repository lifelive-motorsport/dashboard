// Journal des nouveautés affiché sur la page d'accueil (les plus récentes en premier). À compléter à chaque ajout important de section ou de fonctionnalité.
const CHANGELOG = [
  {date: 'Décembre 2026', title: 'Coût annualisé au prorata de présence', tag: 'Gérer', items: [
    'Coûts du personnel : la vue « Coût annualisé » tient compte des dates d’entrée et de sortie : une personne présente 8 mois sur 12 compte pour 8/12, y compris si elle est sortie. Les taux journalier et mensuel restent inchangés.',
    'Import de la paie : le bouton « Reprendre seulement les dates d’entrée » ne touche ni montants ni PDF.',
  ]},
  {date: 'Décembre 2026', title: 'Date d’entrée lue sur la fiche de paie', tag: 'Gérer', items: [
    'À l’import de la paie, la date d’entrée imprimée sur chaque fiche est reprise dans la fiche de la personne ; une date différente est signalée dans l’aperçu avant d’être remplacée.',
  ]},
  {date: 'Décembre 2026', title: 'Dates d’entrée et de sortie des collaborateurs', tag: 'Gérer', items: [
    'Coûts du personnel › Données source : la fiche de chaque personne a maintenant une date d’entrée et une date de sortie, qui servent à exclure le mois incomplet de la moyenne de référence ; une note rappelle que les coûts journalier et mensuel sont des taux et que le coût réel d’une personne sortie est la somme de ses fiches.',
  ]},
  {date: 'Décembre 2026', title: 'Fiche de paie déposée sur une ligne : montants lus', tag: 'Gérer', items: [
    'Le PDF de paie déposé sur la ligne d’une fiche est maintenant lu : brut, cotisations patronales et net remplissent la fiche si elle est vide ; une fiche déjà remplie n’est jamais écrasée.',
  ]},
  {date: 'Décembre 2026', title: 'Brut de référence tiré des fiches de paie', tag: 'Gérer', items: [
    'Le brut mensuel de référence et les cotisations patronales d’un salarié sont maintenant la moyenne de ses fiches de salaire de l’année en cours : le champ n’est plus saisissable (sauf brut provisoire sans fiche), donc plus d’écart possible avec les cotisations ni effet d’un mois creux ; le mois d’entrée ou de sortie incomplet est exclu de la moyenne.',
  ]},
  {date: 'Décembre 2026', title: 'Indépendants : facture d’une année précédente écartée', tag: 'Gérer', items: [
    'Une facture d’honoraires d’une année précédente encodée tardivement (ex. rémunération de janvier 2025 comptabilisée en avril 2026) n’est plus reprise dans les totaux, les mois d’activité ni le coût de l’année : elle reste visible, barrée, avec un avertissement.',
  ]},
  {date: 'Décembre 2026', title: 'Contrôle de la paie : détail des écritures Odoo', tag: 'Gérer', items: [
    'Les écritures de paie sont rattachées au mois indiqué dans leur référence Odoo (« Rémunérations 08/26 »), plus à leur date comptable : une paie d’août comptabilisée en septembre est comparée à août.',
    'Les régularisations trimestrielles de l’ONSS (« ONSS 3T26 ») sont réparties sur les trois mois du trimestre au prorata des cotisations patronales.',
    'Sous le tableau « Contrôle avec la comptabilité », le détail des écritures Odoo de rémunération (pièce avec lien, journal, libellé, compte, montant) mois par mois, avec les fiches saisies du mois : les mois en écart s’ouvrent d’eux-mêmes.',
  ]},
  {date: 'Décembre 2026', title: 'Import de la paie du secrétariat social', tag: 'Gérer', items: [
    'Coûts du personnel › Données source › « Importer la paie (PDF) » : on dépose le PDF de paie (ou le ZIP du secrétariat), Logbook lit le brut, les cotisations patronales et le net de chaque personne, reconnaît les noms et propose un aperçu.',
    'Contrôle avec la feuille comptable du secrétariat (comptes 620 / 621 et gérant 618), puis la page de chaque personne est jointe comme PDF de sa fiche ; salaire, pécule de vacances ou prime de fin d’année au choix.',
  ]},
  {date: 'Décembre 2026', title: 'Pécule de vacances et prime de fin d’année', tag: 'Gérer', items: [
    'Coûts du personnel › Données source : on peut ajouter, pour un même mois, une fiche de pécule de vacances et une fiche de prime de fin d’année en plus du salaire (avec leur PDF).',
    'Elles comptent dans le coût réel et dans le contrôle comptable, mais ne faussent plus le brut de référence ni les coûts annualisés.',
  ]},
  {date: 'Décembre 2026', title: 'Récapitulatif des contrôles Odoo : abonnés, jour et heure', tag: 'Gérer', items: [
    'L’e-mail hebdomadaire devient une synthèse : anomalies ouvertes, évolution sur 7 jours et taux de correction par catégorie (avec la semaine précédente), chaque catégorie renvoie vers Logbook.',
    'Le Super User choisit les abonnés, le jour et l’heure d’envoi (jeudi 08 h par défaut) dans Administrer › Équipage.',
  ]},
  {date: 'Décembre 2026', title: 'Coûts du personnel, frais généraux et véhicules dans « Gérer »', tag: 'Gérer', items: [
    'Les trois sections quittent les tableaux de bord et rejoignent le chapitre « Gérer » ; les cases déjà cochées pour les catégories sont conservées.',
    'Une catégorie qui a coché une page de « Coûts du personnel » lit désormais les coûts du personnel et la marge nette (lecture seule) ; la modification et les fiches de paie restent aux administrateurs.',
  ]},
  {date: 'Décembre 2026', title: 'Contrôle de la saisie Odoo', tag: 'Administrer', items: [
    'Chaque nuit, Logbook relit les lignes analytiques d’Odoo et repère les erreurs d’encodage : compte comptable, axe BU et véhicule qui ne désignent pas la même BU, ligne sans BU.',
    'Contrôle des factures clients et fournisseurs : comptes OLD ou inhabituels, TVA incohérente (taux, services / marchandises, pays), totaux qui ne correspondent pas.',
    'Nouveau chapitre « Gérer » avec la page « Contrôles Odoo » : le Super User peut la cocher pour une catégorie d’utilisateurs (Administrer › Équipage), par exemple l’Office Manager. Récapitulatif hebdomadaire par e-mail ; une erreur corrigée dans Odoo disparaît seule.',
  ]},
  {date: 'Novembre 2026', title: 'XC vs CARS : couleurs des BU, événements et ETP', tag: 'Piloter', items: [
    'Les jauges du CA et de la marge brute reprennent les couleurs de chaque BU (XC, Modern Rally, Historic Rally, Historic Racing) selon leur contribution.',
    'Nouveau bloc « Activité et ressources » : nombre d’événements de la période et ETP imputés, XC face à CARS, avec leur répartition par BU.',
  ]},
  {date: 'Novembre 2026', title: 'Analyse de la situation', tag: 'Piloter', items: [
    'Nouvelle page « Vue d’ensemble › Analyse » : à chaque ouverture, une synthèse calculée sur les chiffres du moment : tendance générale, tendance par BU et points d’attention (marges, créances et dettes, trésorerie, concentration clients, marge nette).',
    'La comparaison avec 2025 porte sur le CA de la société ; la tendance par BU compare les 3 derniers mois aux 3 mois précédents.',
    'Chiffre d’affaires : le « non ventilé » des créances clients se détaille facture par facture.',
  ]},
  {date: 'Octobre 2026', title: 'Stock de pneus', tag: 'Opérer', items: [
    'Nouvelle page « Pneus » : les trains de pneus de chaque voiture (référence, marque, modèle, dimensions, gomme, état, limites de vie).',
    'On indique le train utilisé quand on associe une voiture à un roulage ou à l’import Al Kamel : kilomètres, tours et cycles de chauffe du train se calculent tout seuls, avec alerte en fin de vie.',
    'Le run report reprend les trains utilisés pendant l’épreuve avec leur kilométrage.',
  ]},
  {date: 'Octobre 2026', title: 'Run reports', tag: 'Opérer', items: [
    'Nouvelle page « Run reports » : pour chaque épreuve et chaque voiture, synthèse par jour, détail par run (chronométrage Al Kamel, rangs sur le plateau, graphique des temps au tour) et saisie de l’ingénieur (objectifs, setup, pressions, observations, retour pilote, pneus, actions).',
    'Feuille A4 aux couleurs de Lifelive en français ou en anglais ; une fois validé, le rapport apparaît dans l’onglet « Rapports » de l’accès client (sans la rubrique logistique, interne).',
  ]},
  {date: 'Octobre 2026', title: 'Roulage Al Kamel', tag: 'Opérer', items: [
    'Roulages › « Roulage Al Kamel » : on dépose les PDF du chronométreur (classements, analyse des secteurs) ; un roulage est créé par session (essais, qualifications, course) avec temps, tours, meilleurs secteurs, vitesse de pointe et météo.',
    'On choisit quelles voitures (numéros de course) importer et la voiture du Garage correspondante ; la longueur du circuit est estimée d’après le classement de course.',
    'Les sessions non chronométrées (essais de la veille, shakedown) s’ajoutent à la main dans le même écran. Le run report client viendra ensuite.',
  ]},
  {date: 'Octobre 2026', title: 'Congés et Absences séparés', tag: 'Consigner', items: [
    'Deux pages : « Congés » (à demander et faire approuver : congés payés, compensation, extra-légal, récupération, congé sans solde non rémunéré) et « Absences » (à déclarer : maladie, congé de circonstance, autre absence justifiée).',
    'Une absence est effective dès sa déclaration ; le responsable en prend acte. Son motif n’est visible que de la personne, de son responsable et du Super User : le Planning et le Cockpit n’affichent que « Absent(e) ».',
    'Le Cockpit rejoint le chapitre Opérer, en premier.',
  ]},
  {date: 'Octobre 2026', title: 'Maintenances à prévoir dans les jobs', tag: 'Opérer', items: [
    'Dans un job d’atelier (bouton Formulaires), les maintenances de la voiture en alerte dans le Garage sont listées : « Ajouter à la liste du job » crée la ligne à cocher ; une fois faite et confirmée, le Garage se met à jour.',
    'Menu : « Consommables » passe au-dessus de « Roulages », et le chapitre « Consigner » passe après « Opérer ».',
  ]},
  {date: 'Octobre 2026', title: 'Atelier, Modèles et Historique', tag: 'Opérer', items: [
    '« Pointages » devient « Atelier » (chapitre Opérer). Nouvelle section « Modèles » pour le chef d’atelier, l’ingénieur / coordinateur et le Super User : modèles de jobs, modèles de formulaires (modifiables, duplicables) et modèles d’architecture voiture.',
    'Le « Magasin de pièces » affiche maintenant toutes les pièces d’une voiture choisie, avec leur fonction, leurs kilomètres et leur état.',
    'Administrer › Historique : relevé des modifications des données sensibles sur 30 jours, avec restauration de l’état d’avant par le Super User.',
  ]},
  {date: 'Octobre 2026', title: 'Jobs et Garage : mises à jour proposées', tag: 'Opérer', items: [
    'Les lignes de liste cochées (vidanges) et les révisions de boîte ou de pont validées proposent une maintenance sur la pièce de la voiture ; le chef d’atelier, l’ingénieur / coordinateur ou le Super User confirme.',
    'Chaque pièce du Garage et du Magasin de pièces peut recevoir une « fonction » (moteur, boîte, pont…) qui sert de lien avec les jobs ; rien n’est jamais enregistré ni remplacé sans confirmation.',
    'Nouveau rôle d’atelier « Ingénieur / Coordinateur » (Planifier › Ressources › Staff interne).',
  ]},
  {date: 'Octobre 2026', title: 'Formulaires techniques : mesure d’embrayage, boîte, pont et setup', tag: 'Consigner', items: [
    'Demandes de setup (rallye, circuit) et relevés de setup / setdown : suspension, géométrie, pesée avec calcul du centrage, de la pesée à vide et du poids sans essence ; feuille PDF pour le pilote.',
    'Révisions de boîte de vitesses (M3, Z4 GT3, avec différentiel) et de pont arrière : chaque élément est OK ou NOK avec un commentaire, plus la demande de réglage ; validation par le chef d’atelier et feuille PDF.',
    'Dans un job d’atelier, bouton « Formulaires » : mesure d’embrayage 4 ou 6 patins (épaisseurs des disques, conicité des plateaux), saisie sur tablette ou téléphone.',
    'Calcul automatique de l’usure, de l’usure aux 1 000 km et du kilométrage restant estimé ; le chef d’atelier valide, puis le formulaire est verrouillé.',
    'Feuille imprimable aux couleurs de Lifelive, à enregistrer en PDF.',
    'Liée à l’embrayage du Garage : le contrôle s’y enregistre à la validation, avec une courbe d’usure (📉) ; « À remplacer » reste une proposition.',
  ]},
  {date: 'Octobre 2026', title: 'Accès clients', tag: 'Administrer', items: [
    'Administrer › Accès clients : on crée un client avec ses adresses e-mail et ses voitures du Garage ; il se connecte par un lien reçu par e-mail (valable 15 minutes, à usage unique).',
    'Accès clients : « 👁 Voir comme ce client » ouvre son espace en aperçu (2 h, lecture seule) ; dans Pointages, le chef d’atelier peut « Masquer pour le client » le texte d’une intervention.',
    'Le client consulte, en lecture seule, ses voitures, leurs documents et roulages, et les jobs avec leurs pointages validés (sans nom de mécanicien ni coût) ; journal des connexions pour le Super User.']},
  {date: 'Octobre 2026', title: 'Opérer : Garage, Magasin de pièces et Roulages', tag: 'Opérer', items: [
    'Garage : fiche de chaque voiture (photo, BU, compte Odoo, identité : châssis, moteur, boîte, livrée, n° de course), pièces avec compteurs calculés depuis les roulages et alertes aux seuils.',
    'Magasin de pièces : modèles d’architecture (11 ensembles fixes, sous-ensembles, composants) avec, pour chacun, contrôle, vidange, révisions 1 et 2 et remplacement ; modèle de départ Toyota GR Yaris Rally2 ; un modèle s’assigne à une voiture depuis sa fiche.',
    'Roulages : une sortie se crée une fois, puis on y associe les voitures avec leurs tours, spéciales ou kilomètres ; circuits enregistrés avec la longueur du tour.']},
  {date: 'Octobre 2026', title: 'Documents et validités des voitures', tag: 'Opérer', items: [
    'Certificat de conformité, assurance, contrôle technique, passeports FIA et ASN, réservoir, extincteur, harnais, siège, arceau, transpondeur : date limite, note et fichiers (PDF, photos) avec aperçu.',
    'Alerte sur la fiche et sur l’accueil (Super User et chef d’atelier de la BU) à quelques semaines de l’échéance, et e-mail la veille de l’expiration.']},
  {date: 'Octobre 2026', title: 'Cockpit : écran mural', tag: 'Piloter', items: [
    'Calendrier de 5 semaines des événements (couleur de la BU, jours fériés, absents du jour, immobilisation des véhicules) et vue Atelier (jobs ouverts, présence, indicateurs de la semaine), filtrable par BU, en plein écran.',
    'Un compte « Kiosque » ouvre directement cet écran.']},
  {date: 'Octobre 2026', title: 'Pointages, listes de contrôle et congés', tag: 'Consigner', items: [
    'Pointages par job (atelier, événement, tâche de fond) avec photos et mémos vocaux transcrits, listes de contrôle par modèle, validation par le chef d’atelier, rappels par e-mail ; sous-menu Jobs (jobs et modèles de jobs) à côté de Ma semaine et Équipe.',
    'Congés : demandes, justificatifs, validation par le chef d’atelier ou le Managing Director, création dans l’agenda Google et prise en compte dans les alertes de pointage.']},
  {date: 'Octobre 2026', title: 'Planning, événements et ressources', tag: 'Planifier', items: [
    'Planning par ressource ou en calendrier, semaine ou mois ; événements créés dans les agendas Google des BU (transport avec plage horaire, lieu et kilomètres) ; calendrier maison à semaine du lundi.',
    'Ressources : staff interne (BU de ressource indépendante de l’imputation des coûts), staff externe et véhicules.']},
  {date: 'Octobre 2026', title: 'Menu en 5 chapitres', tag: 'Application', items: [
    'Piloter (Tableaux de bord, Cockpit), Planifier (Planning, Événements, Ressources), Consigner (Pointages, Congés), Opérer (Garage, Magasin de pièces, Roulages, Consommables), Administrer (Équipage, Connexions).',
    'Bouton clair / sombre et indicateurs de chargement partout ; picto de l’en-tête pour suggérer une amélioration ou signaler un bug.']},
  {date: 'Octobre 2026', title: 'Filtre BU sur Vue d’ensemble et l’accueil', tag: 'Vue d’ensemble', items: [
    'Filtre à deux niveaux (ALL / XC / CARS, puis Modern Rally, Historic Racing, Historic Rally) sur l’accueil et sur les pages Vue d’ensemble ; le logo prend la couleur de la BU choisie.',
    'Créances et dettes par BU, avec rapprochement exact du total de la société ; jauges qui montrent aussi les marges négatives ; effectifs (ETP) par BU sur l’accueil.']},
  {date: 'Octobre 2026', title: 'Logbook : page d’accueil, nouvelle identité et nouveau menu', tag: 'Application', items: [
    'Nouvelle page d’accueil personnalisée, avec vos indicateurs clés selon vos accès.',
    'L’application devient « Logbook », avec sa charte graphique (couleurs, polices, logo), et le menu regroupe les anciens tableaux de bord sous « Tableaux de bord ».']},
  {date: 'Octobre 2026', title: 'Utilisateurs, catégories et droits d’accès', tag: 'Settings', items: [
    'Settings › Utilisateurs : le Super User crée les utilisateurs et choisit leur rôle (Standard, Administrateur ou catégorie).',
    'Catégories sur mesure : on nomme une catégorie et on coche les sections et sous-sections accessibles ; le serveur n’ouvre rien d’autre.']},
  {date: 'Octobre 2026', title: 'Projections annualisées', tag: 'Vue d’ensemble', items: [
    'Chiffre d’affaires : CA réalisé par mois (XC, CARS), CA espéré à encoder pour les mois à venir, comparaison avec l’année précédente.',
    'Marge brute et marge nette projetées à partir du CA espéré.']},
  {date: 'Octobre 2026', title: 'Contrôle des marges sur produits et sur devis TN11', tag: 'Détail XC', items: [
    'Contrôle des marges s/ produits : prix de vente, coût Odoo et coût réel estimé (achats et transport) des articles à code PIF.',
    'Contrôle des marges s/ TN11 : on dépose un devis PDF ; chaque ligne vendue est comparée à Odoo, avec le détail des nomenclatures et la main-d’œuvre.']},
  {date: 'Octobre 2026', title: 'Marge nette', tag: 'Vue d’ensemble', items: [
    'Nouvel onglet Marge nette (Vue d’ensemble, XC, CARS) avec personnel, véhicules, frais généraux, Shared Services, Management et marketing.',
    'Hypothèses d’imputation visibles et modifiables, avec simulation pour les utilisateurs qui ne sont pas propriétaires des valeurs de référence.']},
  {date: 'Septembre 2026', title: 'Service Vehicles, frais généraux et personnel', tag: 'Gestion', items: [
    'Imputation des frais de véhicules aux BU (carburant, agendas, rapprochement avec la comptabilité).',
    'Frais généraux et coûts de personnel par BU, avec fiches de paie.']},
];

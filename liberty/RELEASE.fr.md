# Liberty Next — Notes de version

## 7.0.136 — 2026-12-21

- **Le rapport d'usage de la licence dit la version de chaque application.** Les applications se mettent à jour une
  par une, en paquets : la version du wheel ne disait plus ce qui tourne. Le rapport `liberty-apps` envoie la plus
  ancienne version parmi les applications installées (NomaLMS montre une mise à jour disponible tant que toutes ne
  sont pas à jour) et, dans un nouveau champ facultatif `applications`, la version de chacune. Un outil de licences qui
  ne connaît pas ce champ l'ignore ; le rapport de NomaUBL ne change pas.

## 7.0.135 — 2026-12-21

- **Une source de paquets illisible le dit.** Une réponse qui n'est pas le JSON demandé (NomaLMS transmettant la
  réponse compressée de GitHub sans dire qu'elle l'est) faisait échouer la route des sources, et Liberty Next →
  Applications ne montrait rien de nouveau, en silence : c'est désormais l'erreur de la source, dans le bandeau, et un
  échec de lecture des sources est dit.
- **Tout mettre à jour prend aussi ce que proposent les sources de paquets.** Le bouton ne comptait que les versions
  conservées dans la bibliothèque : une nouvelle version proposée par une source (0.1.96 par NomaLMS) apparaissait sur
  chaque application, sans *Tout mettre à jour*. Il compte désormais toute application qui attend une mise à jour,
  place les versions des sources dans la bibliothèque (*Récupération des paquets… n / m*), puis ouvre sa fenêtre comme
  avant.
- **Les sources de paquets se lisent plus vite.** Leur route relisait toute la configuration pour chaque paquet listé
  (une source liste chaque version de chaque application) : elle la lit une fois par requête.

## 7.0.134 — 2026-12-21

- **Une application s'installe sur un serveur neuf.** Son import vérifiait que ses bases répondent avant de lancer ses
  tâches d'installation : sur un serveur où sa base n'existait pas encore, il s'arrêtait avant la tâche qui la crée.
  Une base que crée l'une de ses tâches d'installation (`liberty.connectors.provision:j_create_database`) n'est plus
  vérifiée avant.
- **Une application sans tâche d'installation reçoit ses tables à sa première installation.** Son import lance
  désormais ce que lance une mise à jour : ses migrations et les tables dont ses connecteurs déclarent la structure
  (un pool pas encore réglé est passé). L'application de départ de *Démarrer dans VS Code* en est une.
- **`liberty-admin run-install-jobs --app <app>`** lance les tâches d'installation d'une application, comme son
  import (la commande que conseille `liberty-app import` ; l'option n'existait pas).
- **La licence est dite juste dans Liberty Next → Applications.** Une application couverte par une clé sans date de
  fin disait *pas de licence nécessaire* ; elle dit *Dans votre licence*, et la page d'une application libre ne dit
  plus *Dans votre licence*. Une application que la licence ne couvre pas n'est plus proposée à l'installation : le
  panneau dit de demander à Nomana. Un seul libellé partout : *Hors licence*.
- **Les développeurs ont Liberty Next → Applications.** Ils voient le contenu des applications, en exportent une,
  téléchargent son espace de travail ou un nouveau (*Démarrer dans VS Code*), l'ouvrent dans le Studio. Installer,
  mettre à jour, retirer, les sources de paquets et l'historique restent au superutilisateur.
- **« Livré par » dans les éditeurs de pools et de connecteurs.** Le champ `package` (le paquet d'application qui
  livre une pièce partagée) n'était que dans l'éditeur de tâches : il est aussi dans l'étape *Pool* d'un pool, les
  réglages d'un connecteur SQL et l'éditeur d'un connecteur API.
- **Un tableau de bord garde les libellés de ses bases de dates dans les autres langues** quand il est enregistré
  depuis son éditeur (le `l` d'un tableau de bord livré était perdu).
- **Documentation développeur → Impact et le Studio comptent comme utilisée une requête que lit le code d'une
  application**, comme Intégrité et Rechercher les usages.
- **Français.** Les titres de groupe de Rechercher les usages et les catégories d'Intégrité sont traduits. Les textes
  qui renvoyaient encore à *Liberty → Vue d'ensemble* nomment Liberty Next → Applications (le message de la tâche
  d'import, l'aide des sources de paquets, le README de l'espace de travail, le CLAUDE.md et les skills du kit) ; les
  messages nomment *Liberty Next → Administrer → Pools* ; l'aide de la licence parle de plusieurs clés ; *paquets de
  modifications* partout ; *Licence* écrit d'une seule façon en anglais.
- **`liberty-ops backup` garde la bibliothèque de paquets d'une installation sans dossier des applications**
  (`packages/` à côté du dossier de configuration, restaurée avec lui).

## 7.0.133 — 2026-12-21

- **Le journal d'une mise à jour s'ouvre là où l'on clique.** Liberty → Applications → une application → *Historique
  et journaux* : chaque mise à jour a un bouton **Journal**, et son journal s'ouvre juste sous la ligne (avant, il
  s'ouvrait après tout l'historique, hors de vue). Il ne montre que les étapes de cette application (une mise à jour
  de toutes les applications les journalise toutes), avec **Journal complet** pour voir toute l'exécution.

## 7.0.132 — 2026-12-21

- **Une application dit ce qu'elle est dans son propre dossier.** `plugins/<app>/manifest.toml` porte son nom (`id`,
  vérifié par rapport au dossier), son `label` et `l`, si elle est `optional`, et `liberty`, la plus ancienne version de
  Liberty Next sur laquelle elle tourne. C'est la première pièce d'une application livrable comme un seul paquet. Ses
  champs l'emportent sur l'entrée de l'application dans le `applications.toml` de l'éditeur et sur le `liberty` de son
  catalogue, toujours lus quand une application n'a pas de manifeste ou omet un champ.
- **Ajouter une application à un Liberty Next trop ancien est refusé.** La page de l'application disait déjà *nécessite
  Liberty Next x* ; la tâche `liberty-app-add` la refuse désormais, avant de rien écrire, quand ce serveur tourne dans
  une version plus ancienne.
- **Une application voyage en un seul paquet.** Liberty → la page d'une application → **Exporter** la donne en un
  zip : ses propres entités de chaque fichier de configuration (secrets vidés, serveurs de ses connecteurs omis), les
  actions partagées qu'elle appelle, ses tâches et son dossier (code, pages, catalogue, manifeste). Liberty → Vue
  d'ensemble → **Importer une application** vérifie un paquet par rapport à cette installation avant tout changement —
  nouvelle ici ou mise à jour, fichier par fichier ce qui arrive, change, part et ce que cette installation a modifié et
  qui reste — puis la tâche `liberty-app-import` le fusionne avec les règles d'une mise à jour, écrit son dossier,
  recharge et lance ses tâches d'installation. Un paquet ne peut toucher que sa propre application ; le code qu'il
  apporte (Python, pages) n'est installé que si le superutilisateur dit lui faire confiance ; le mot de passe d'un pool
  ne voyage jamais. Le premier paquet d'une application qu'un client a déjà par la livraison est une mise à jour
  ordinaire : la livraison est sa version précédente.
- **`liberty-app`, la ligne de commande d'une application.** `new` (son dossier : manifeste, catalogue, paquet Python,
  pages), `export`, `check` (ce que l'importer ferait, et si chaque fichier se charge et chaque référence tient une
  fois là), `import` (`--dry-run`, `--trust-code`), `pack` (un dossier avec son `config/` en paquet), `build` (ses pages,
  `--check` les vérifie d'abord). Des fichiers seulement : aucune base n'est ouverte.
- **Une nouvelle application est un paquet dès son premier jour.** Liberty → Nouvelle application crée aussi son dossier
  (`plugins/<app>` : manifeste, catalogue, paquet Python, pages) et refuse un nom qu'a déjà un module Python.
- **Le contrat des pages a un seul jeu de types, celui du framework.** `liberty/app_sdk/sdk.d.ts` (contrat version 26)
  décrit chaque champ qu'une page reçoit ; les builds des applications le copient au lieu de garder le leur, et un test
  échoue quand le contrat et ses types divergent.
- **Une installation de développement dit sa propre version.** Elle lisait la version de son dernier `pip install -e`
  (un portable disait 7.0.118 bien après) ; elle lit désormais `pyproject.toml`. Un wheel installé ne change pas.
- **Un import connaît les versions et ce dont une application a besoin.** Un paquet plus ancien que la version installée
  est annoncé *retour arrière* et n'est importé que si c'est confirmé (une case dans la fenêtre, `--allow-older`) ; le
  même numéro de version avec un autre contenu est signalé. Le `requires = ["nomajde>=0.1.90"]` d'un manifeste nomme les
  applications dont elle a besoin : un import ou `liberty-app-add` sans elles est refusé avant toute écriture, et la page
  de l'application les liste sous *Ce dont elle a besoin*, chacune installée ou non, assez récente ou non.
- **La bibliothèque de paquets : chaque version d'une application conservée, pour mettre à jour ou revenir.** Chaque
  paquet importé est conservé dans `<config>/../packages/` (`/apps/packages` dans l'installation Docker : dans le volume,
  dans la sauvegarde) ; un zip déposé là à la main compte aussi. Liberty → Vue d'ensemble montre un paquet conservé
  d'une application non installée sous *Dans la bibliothèque*, et *Mettre à jour en x* sur une application installée
  quand un plus récent est conservé ; la page de l'application liste ses *Versions conservées*, chacune avec Mettre à
  jour ou Revenir — chacune ouvre d'abord la vérification de l'import.
- **Un kit pour construire des applications avec Claude hors des dépôts de Nomana.** `liberty-app kit` écrit dans un
  espace de travail (un dossier de paquets d'applications, suivi par git) son `CLAUDE.md` — l'installation, la boucle
  export → modification → vérification → import → paquet, les règles — et les skills `build-app` (une nouvelle
  application à partir d'un besoin) et `evolve-app` (modifier une application existante), éditions génériques livrées
  dans le wheel : les applications propres d'un client ne demandent aucune clé.
- **Une clé de licence par application.** Une installation peut détenir plusieurs clés de licence (Paramètres → App
  → Clés de licence : une ligne chacune, *Ajouter une clé*), lues comme une seule licence : une application fonctionne
  dès qu'une clé valide la couvre, une clé qui se termine n'arrête donc que les applications qu'elle couvre. Chaque
  clé dit à qui elle est, ce qu'elle couvre et jusqu'à quand ; la page d'une application dit *Dans votre licence,
  jusqu'au…*. Une clé renouvelée (la même licence) remplace, à l'enregistrement, celle qu'elle renouvelle. Le rapport
  d'usage quotidien part sous chaque clé. `liberty-license status` liste chaque clé ; la fonction d'une application en
  ajoute une avec `instance.add_license_key` (nomahub la prend ainsi dans NomaLMS). Une seule clé fonctionne comme
  avant ; `[license] keys` s'ajoute à `[license] key`, chacune chiffrée.
- **Une mise à jour n'échoue plus sur une application que l'installation n'utilise pas.** `liberty-admin migrate` (et
  la mise à jour qui le lance) dit `not-set-up` — et continue — pour une application dont le pool de base n'a pas
  d'adresse, et pour une table déclarée sur un tel pool, au lieu d'une erreur.
- **Une application qui quitte la livraison des applications devient un paquet de l'installation.** Quand une
  livraison ne porte plus une application qu'une installation possède (elle voyage désormais comme son propre paquet),
  la mise à jour la laisse telle quelle — rien de retiré, ses tâches et son code intacts — et en fait un paquet de
  cette installation : gardé dans la bibliothèque à la version dernièrement livrée, noté installé depuis un paquet,
  cette version étant la précédente de son prochain paquet (ce que l'installation a modifié est gardé, comme dans
  toute mise à jour).
- **Un paquet que la licence ne couvre pas est signalé.** La bibliothèque le marque *Hors de votre licence*, et son
  import prévient que l'application reste masquée tant qu'aucune clé ne la couvre.
- **Intégrité : une requête que le code des applications lit est utilisée.** Une requête qu'aucune configuration ne
  nomme mais que le Python ou les pages d'une application appellent par son nom (avec le nom de son connecteur)
  n'est plus signalée inutilisée ; Rechercher les utilisations la liste sous *Code des applications*, et sa
  suppression est protégée de même.
- **Des applications installées et mises à jour depuis git, sans ligne de commande.** Paramètres → App → *Sources de
  paquets* : un dépôt GitHub contenant des paquets (`<app>-<version>.zip`) ou des dossiers d'application
  (`<app>/manifest.toml`, un espace de travail tel que `liberty-app kit` le dispose), lu avec son propre jeton en
  lecture seule (aucun pour un dépôt public) — et, par défaut, *nomana* : les dépôts que les clés de licence de
  l'installation ouvrent, via l'outil de licences (un jeton d'une heure en lecture seule par clé ; rien de conservé).
  Liberty → Vue d'ensemble → *Depuis vos sources de paquets* liste ce qu'elles proposent et qui n'est pas installé ou
  est plus récent ; *Obtenir* le place dans la bibliothèque et ouvre la vérification de l'import — mêmes règles,
  confiance et retour arrière que pour tout paquet. Lu par l'API de GitHub : pas de `git` sur le serveur.
- **La source de paquets *nomana* par NomaLMS, pour un serveur qui n'atteint pas GitHub.** Son réglage *Lire* :
  *tout par NomaLMS* envoie chaque lecture à l'outil de licences (son `/github/…`, licences-management) avec le jeton
  NomaLMS de ce serveur (le pool `nomalms`, où l'enrôlement de nomahub le place) ou les clés de licence — seuls les
  fichiers demandés voyagent, jamais tout le dépôt.
- **Démarrer une application dans VS Code.** Liberty → Vue d'ensemble → *Démarrer dans VS Code* (ou
  `liberty-app new <app> --workspace`) télécharge un espace de travail : une petite application QUI FONCTIONNE, à faire
  grandir — une table créée depuis sa structure, un écran dessus, un menu avec une page et cet écran, une fonction
  Python que la page appelle, un rôle —, les compétences dont Claude Code a besoin, le contrat des pages et un README
  (vérifier, construire, empaqueter sur ce poste avec `pip install liberty-next`). La page d'une application donne de
  même l'application installée (*Espace de travail*), pour la faire évoluer là. Elle revient comme paquet : Importer
  une application, ou une source de paquets.
- **Chaque application mise à jour depuis Liberty → Vue d'ensemble, sa base avec elle.** *Tout mettre à jour* met à
  jour chaque application installée dont un paquet plus récent est gardé, l'une après l'autre — ce dont une
  application a besoin d'abord — : chacune vérifiée, importée comme mise à jour (ce que l'installation a modifié est
  gardé), les migrations de sa base exécutées ; un échec n'arrête pas les autres. Elle s'exécute comme la tâche
  `liberty-app-upgrade-all`, dont le journal dit chaque étape. Chaque application peut toujours être mise à jour seule
  (*Mettre à jour en x*).
- **Un paquet qui met à jour une application exécute ses migrations, jamais plus ses tâches d'installation.** Une
  application déjà installée reçoit ce que `liberty-admin migrate` exécute pour elle (son schéma, ses tables
  déclarées) ; ses tâches d'installation (un chargement de données de référence, le point de départ d'une piste
  d'audit) ne s'exécutent qu'à sa première installation.
- **Ce que plusieurs applications partagent est livré par l'une d'elles.** `package = "<app>"` sur un connecteur, un
  pool ou une tâche dit quel paquet d'application le livre (Paramètres : *Livré par*) ; la licence suit toujours
  `applications`. Une application sans menu propre (une base que d'autres exigent) compte comme installée par ce
  qu'elle livre. Un paquet peut reprendre une pièce qu'aucune application ne possédait ; ce qu'apporte un paquet porté
  par la livraison n'est jamais retiré par celle-ci, et sa version précédente se lit par ses propres clés.
- **La tâche d'installation d'une application crée sa propre base.** L'étape `liberty.connectors.provision:j_create_database`
  crée le compte et la base qu'un pool atteint (PostgreSQL), sans le code d'une autre application.
- **Liberty → Applications : installer, mettre à jour et suivre chaque application sur une seule page.** À gauche,
  les applications groupées — mise à jour en attente, à jour, à installer (la bibliothèque, les sources de paquets, la
  livraison) ; à droite, la page de celle choisie : *Installer* / *Mettre à jour en x* / *Revenir*, ses repères
  (installée, proposée et d'où, licence, ce dont elle a besoin, les migrations de sa base) et quatre onglets — *À
  propos* (sa description, ce qu'elle fait, ses images, ce qu'elle contient), *Ce qui change* (la vérification de
  l'import avant que rien ne s'exécute), *Versions* (celles gardées) et *Historique et journaux* (chaque installation et
  mise à jour, le journal de chaque exécution). *Tout mettre à jour*, *Importer une application* et relire les sources
  de paquets dans son en-tête ; la Vue d'ensemble, plus simple, est consacrée à la construction
  (le Studio, une nouvelle application ou un nouvel écran, les cartes des applications, les étapes) et y mène avec le nombre de
  mises à jour en attente ; *Démarrer dans VS Code*, l'export d'une application, son espace de travail, le Studio et sa
  suppression y ont été déplacés ; la page d'une application ne montre plus que son contenu (*La gérer* ouvre Liberty →
  Applications sur elle). Chaque import de
  paquet figure désormais au journal des mises à jour (qui, de → à, son exécution). Réservé au super-utilisateur.

## 7.0.131 — 2026-12-20

- **Le rapport d'usage de la licence passe par un réseau qui re-signe le HTTPS.** Là où le proxy de l'entreprise
  re-signe les connexions sortantes avec sa propre autorité, le rapport quotidien vers l'outil de licences était refusé
  (*self-signed certificate in certificate chain*) alors que pip et NomaUBL passaient. Le rapport fait désormais
  confiance aux certificats du serveur lui-même, comme pip (le magasin du système : l'autorité de l'entreprise une fois
  ajoutée, les autorités publiques aussi). Là où cette autorité ne peut pas être ajoutée,
  `[license] usage_verify_tls = false` (Paramètres → App → Licence) l'envoie sans vérifier le certificat — ce rapport
  seulement ; il contient la clé de licence.

## 7.0.130 — 2026-12-19

- **L'étape de schéma d'une mise à jour atteint une base Oracle qui exige le chiffrement.** `liberty-admin`
  (`migrate`, `run-install-jobs` — ce que lancent `./liberty upgrade` et `liberty-ops upgrade`) ouvrait ses connexions
  sans `[app] oracle_thick` : sur une base Oracle qui exige le chiffrement réseau natif (NNE), la connexion légère était
  refusée (DPY-3001) et l'étape de l'application disait *erreur*, alors que le serveur — en mode thick — fonctionnait.
  Il charge désormais les connecteurs exactement comme le serveur (le même `liberty.runtime.load_registry` : clé
  maîtresse, licence, dictionnaire, langue, mode thick).
- **L'export d'une grille se réimporte quand le libellé d'une colonne codée est son nom.** L'export écrit une colonne
  codée deux fois — « Actif (ID) » avec le code, « Actif » avec sa description —, et l'import lisait la seconde aussi
  comme le nom de la colonne : la description remplaçait le code et chaque ligne était refusée (*« Oui » n'est pas une
  valeur autorisée*). La colonne de description est désormais laissée de côté, le code lu dans « (ID) », comme pour
  toute autre colonne codée.
- **Un enregistrement qui vient d'être ajouté est connu des listes des autres écrans.** Une liste de valeurs (les codes
  qu'un champ peut prendre) était lue une fois et gardée toute la session : une application ajoutée sur un écran était
  refusée par l'import ou le choix d'un autre (*« ROOL » n'est pas une valeur valide*) jusqu'au rechargement de la
  page. Une écriture par une requête d'un connecteur oublie désormais les listes lues de ce connecteur ; la prochaine
  vérification ou le prochain choix les relit.

## 7.0.129 — 2026-12-19

- **Ce que les pages des applications réécrivaient chacune, désormais partagé (contrat de page version 26).**
  - `sdk.fill` / `sdk.when` / `sdk.num` : les valeurs d'une phrase (`fill('{n} lignes', { n: 3 })`), un moment à la
    façon du lecteur (aujourd'hui 14:22, cette année 3 déc. 14:22, sinon 3 déc. 2025), un nombre à la façon du lecteur
    (1 234 / 1,234, « — » quand il n'y en a pas).
  - `ui.Beside` : une liste (une grille) avec le panneau de l'élément choisi à côté, la liste prenant toute la largeur
    quand rien n'est choisi ; le panneau passe sous la liste sur une fenêtre étroite.
  - `ui.Finding` avec `head` / `actions` : un constat expliqué en détail — sa ligne de titre (un code, un nom, des
    étiquettes), ses boutons au bout de cette ligne, le corps dessous, sur toute la largeur. Sans eux, un constat reste
    la ligne qu'il était.
  - `ui.FigureTile` accepte le ton `neutral` (sans couleur : le bord de la carte), comme une étiquette et un constat.
- **Une application vendue avec une autre est débloquée par la licence de celle-ci.** Un connecteur sous licence qui
  porte le nom de son application peut dire `licensed_with = ["<application>"]` (Connecteurs → Paramètres, *Sous
  licence avec* ; de même dans l'éditeur d'un connecteur API) : une clé de licence qui couvre l'une de ces applications
  débloque aussi celle-ci — son menu, ses pages, fonctions, tâches et rôles, et ses parties (`applications`). Une clé
  qui la nomme la débloque toujours. Jamais pour nomasx1 / nomajde / nomadoc, débloquées par leur seul nom. Les
  *Applications disponibles* de la vue d'ensemble la disent couverte de la même façon.
- **Les tables d'une application complétées aussi sur Oracle et SQL Server.** Une colonne ajoutée au modèle d'une table
  d'une application ou du framework est ajoutée à la table en place à l'installation ou à la mise à jour suivante
  (`schema_sync`) : sur Oracle et SQL Server l'instruction disait `ADD COLUMN`, qu'ils refusent (ORA-00904 "COLUMN":
  invalid identifier) — elle dit désormais `ADD` sur ces deux bases, `ADD COLUMN` sur PostgreSQL, SQLite et les autres.

## 7.0.128 — 2026-12-17

- **Le choix vide d'un champ d'invite se lit aussi champ fermé.** Un champ avec `empty_label` (*Toutes les sociétés*)
  ne l'affichait qu'une fois sa liste ouverte ; fermé et vide, il disait *Choisir…*. Il dit désormais ce que vaut un
  champ vide à cet endroit. La description propre d'une liste reste dans la liste seulement.
- **Les dates d'un tableau de bord dans la langue du lecteur.** Les bases de date d'une période (`basis` : *Date
  d'émission*, *Date de mise à jour*…) prennent un `l` (`l.fr = "Date d'émission"`), comme les choix d'un filtre ; le
  sélecteur et l'export les disent dans la langue du lecteur.
- **Les rapports d'une application dans la langue du lecteur.** Un rapport (`ReportDef`) et ses paramètres prennent
  un `l` : `l.fr = { title = "…", description = "…" }` sur le rapport, `l.fr = { label = "…", description = "…" }` sur
  un paramètre, `l.fr = "…"` sur un choix fixe. La page Rapports, ses paramètres et la couverture du PDF les disent
  dans la langue du lecteur.
- **Interfaces : l'environnement d'un aperçu ou d'une exécution.** Le bouton **{ }** d'une condition ou d'une requête
  propose `#ENVIRONMENT.<connecteur>#` pour chaque connecteur sur plusieurs pools, à côté des dates de l'exécution. Une
  interface qui en nomme un affiche un *Environnement* à côté d'*Aperçu* et *Exécuter* : l'aperçu et l'exécution se
  font sur l'environnement choisi (celui des connecteurs à défaut), la confirmation le nomme, et le repère affiché est
  celui de cet environnement. Jusqu'ici la page s'exécutait toujours sur le pool propre des connecteurs.
  `GET /admin/interfaces/environments` liste ces connecteurs.

## 7.0.127 — 2026-12-17

- **Les tests et leurs résultats s'ouvrent à qui détient un droit sur les tests.** Les pages *Tests* et *Résultats des
  tests* de Liberty Next, ouvertes depuis le menu d'une application, affichaient « Superutilisateur requis » à qui ne
  construit pas, alors que le serveur répond à `tests:view` (lecture), `tests:run` (exécution) et `tests:edit`
  (écriture) : elles s'ouvrent désormais pour ces droits — un lecteur voit les résultats et les cas, un développeur les
  écrit toujours. Une autre page refusée à qui ne construit pas dit qu'elle est réservée à un développeur ou un
  superutilisateur (celles d'Administrer : à un superutilisateur).
- **L'action d'un écran qui ne fait que lire est accordée en lecture.** Une fonction appelée par une action d'écran
  (`call_plugin`) que son module déclare en lecture seule (`READ_ONLY`, comme pour la page d'une application) est
  désormais accordée par un droit de lecture sur l'entrée de menu (`menu:<app>:<id>`), et plus seulement par lecture et
  modification : un lecteur peut télécharger, prévisualiser ou ouvrir ce qu'un écran propose. Les autres fonctions de
  l'écran demandent toujours lecture et modification.

## 7.0.126 — 2026-12-17

- **Une page dit quand elle lit.** Le rafraîchissement d'une page (`sdk.ui.Refresh`), pendant que la page lit (`busy`),
  fait tourner son icône et dit « Lecture… » à côté de l'heure de la réponse affichée, au lieu de seulement griser le
  bouton : une longue lecture lancée par *Relire* se voit tourner.
- **Un tableau d'un PDF tient dans la page.** Un long nom en casse mixte dans une cellule (une fonction métier JD Edwards
  comme `SelectSalesOrderLinesGroupByItem`) se coupe entre ses mots : sa colonne se resserre au lieu de repousser les
  dernières colonnes au-delà de la marge droite ; un nombre (une cellule alignée à droite : `828 436`) reste sur une ligne.

## 7.0.125 — 2026-12-15

- **Un champ de saisie d'action dit ce que signifie son choix vide.** `empty_label` (et `empty_label_l` par langue) sur
  un champ de saisie d'une action : le choix vide de la liste déroulante l'affiche (« Toutes les sociétés ») au lieu
  de la description de la liste, sinon « (aucun) ». Se modifie avec les champs de saisie de l'action.

## 7.0.124 — 2026-12-14

- **Un champ vidé dans un écran enregistré par une fonction lui arrive vide.** La modification d'un écran enregistrée
  par un point d'accès servi par une fonction d'une application n'envoie que les champs que l'utilisateur a changés ;
  un champ vidé était laissé de côté avec ceux qui n'avaient pas changé, la fonction ne distinguait pas « vidé » de
  « non touché ». Il arrive désormais vide ; un champ non envoyé veut toujours dire « inchangé ».

- **Une interface suit l'environnement sur lequel tourne le job.** `#ENVIRONMENT.<connecteur>#`, n'importe où dans une
  interface (une constante, une condition, une requête, un paramètre, *missing_where*), est l'environnement de
  l'exécution — l'*Environnement* du job, celui d'une planification, celui choisi sur la page — quand c'est l'un de ceux
  de ce connecteur, sinon le pool propre du connecteur. Une application qui garde ses lignes par environnement
  synchronise chacun avec la même interface : un job, une planification par environnement. Un delta garde un repère
  par environnement ; la ligne de l'exécution dit l'environnement. L'éditeur de job et *Planifier un job* proposent
  désormais les environnements d'un connecteur API qui a un serveur par environnement (les instances de NomaUBL), pas
  seulement les bases d'un connecteur SQL, et *Exécuter avec des paramètres* choisit l'environnement d'une exécution à la
  main (vide : celui du job) — proposé aussi pour un job d'une seule étape quand l'installation a des environnements.

- **Une liste lue dans un environnement ne sert plus un autre.** Les libellés d'une colonne de codes (une liste du
  dictionnaire) sont gardés pour la session par langue et désormais aussi par environnement : une application qui
  tourne sur plusieurs instances (les statuts de NomaUBL par instance) montrait, après un changement, les libellés du
  premier environnement lu — un code que l'autre n'avait pas restait un code nu. Une liste lue avant que sa source
  ajoute un code demande toujours de recharger la page.

## 7.0.123 — 2026-12-12

- **Une page rouverte pour un autre environnement charge cet environnement.** Changer l'environnement d'une
  application rouvre ses pages ; une page qui lit ses données à l'ouverture les lisait dans l'environnement PRÉCÉDENT
  (le client de l'API n'apprenait le nouveau qu'après le premier appel de la page), les montrait, et un enregistrement
  les écrivait ensuite dans le nouveau — tout un fichier de valeurs UBL par défaut de NomaUBL a été écrit depuis un
  autre environnement. L'environnement est maintenant fixé avant l'ouverture de la page.

## 7.0.122 — 2026-12-11

- **`liberty upgrade` ne signale plus une application non installée comme une erreur de migration.** La livraison
  apporte le plugin de chaque application ; celle dont l'installation n'a pas le connecteur (jamais installée, ou
  désinstallée) faisait afficher à la ligne *migrations* `error: nomademo: no connector or pool named 'nomademo' … — pass
  --target-connector`. `liberty-admin migrate` la liste maintenant comme `not-installed` et continue (code 0) ; un
  connecteur nommé avec `--target-connector` qui n'existe pas reste une erreur.

- **Le schéma d'une grande plateforme se lit d'un coup d'œil.** Une ligne peut dire ce qui y passe (`Link.weight`) :
  elle est dessinée aussi épaisse que sa part de la plus grande de son genre, pâle sous le cinquième, et au-delà de 15
  lignes seules les 8 plus grandes de chaque genre gardent leur libellé — sur la page comme dans le PDF (`line_styles`,
  son jumeau `lineStyles`). `by_host` donne le même schéma avec une carte par hôte : ses instances comptées par genre,
  son pire état, les lignes entre deux hôtes additionnées. `sdk.Diagram` prend `lines="picked"` : aucune ligne tant
  qu'une carte n'est pas choisie, puis les siennes (contrat des pages version 25).

## 7.0.121 — 2026-12-10

- **JD Edwards AIS quand son WebLogic refuse l'authentification HTTP Basic.** Un WebLogic resté à
  `enforce-valid-basic-auth-credentials = true` répond à chaque appel Basic par sa propre page *401 Unauthorized*
  avant qu'AIS ne le voie. Un connecteur API peut maintenant se connecter de l'autre façon documentée par AIS —
  l'utilisateur et le mot de passe dans le corps de `/tokenrequest` — et envoyer le jeton obtenu dans l'en-tête propre
  à AIS : `auth_type = "oauth2"` avec deux nouveaux réglages (éditeur API → Authentification) :
  - **Jeton envoyé dans** (`auth_token_header`) : l'en-tête qui porte le jeton, le jeton seul (AIS : `jde-AIS-Auth`) ;
    vide, il reste `Authorization: Bearer`.
  - **Se reconnecter sur** (`auth_token_refresh_on`, 401 par défaut) : les réponses qui signifient que le jeton a pris
    fin — AIS répond 444 pour une session terminée — le connecteur se reconnecte et refait l'appel une fois.

  Une connexion sert tous les appels (ceux qui partent ensemble l'attendent) ; les points d'accès ne changent pas. La
  session propre à une exécution (`session_start` / `session_end`) est ouverte et fermée **sans** le jeton du
  connecteur : AIS rend la session du jeton qu'on lui envoie, et la déconnexion de l'exécution l'aurait fermée pour
  tous les autres appels. Vérifié sur l'AIS de démonstration (9.2.26) : dix appels en parallèle sur une session, la
  session d'une exécution à côté, un jeton expiré remplacé.
- **Test d'un connecteur API en `oauth2`** : le point d'accès choisi est maintenant appelé après la connexion (l'onglet
  Test s'arrêtait au jeton) ; une connexion refusée dit ce que le serveur a répondu (statut et message) — aussi sur un
  appel, qui n'est plus envoyé sans jeton. Le corps JSON de la demande de jeton garde un guillemet d'un mot de passe
  dans sa chaîne.
- `APIConnector.start_session()` / `end_session()` : une session propre au connecteur pour le code d'une application qui
  garde un état sur le serveur au fil de plusieurs appels (les enchaînements de formulaires JDE de nomajde).

## 7.0.120 — 2026-12-09

- **Une colonne d'écran affichée dans la fiche mais pas dans la grille** (`form_only`) : hors de la liste par défaut —
  le menu Colonnes de la grille la propose toujours — et modifiée dans son onglet. `hidden` masque une colonne dans
  les deux, ce qui laissait vides les onglets des écrans qui s'en servaient pour un détail.
- **Une colonne `pairs` qui contient les paramètres du point d'accès d'un autre connecteur** : `params_of` nomme une
  colonne dont la valeur peut être `connecteur.point_d_accès` (`ais_connection.jde_invoice_entry`) — la fiche d'une
  application qui nomme l'appel qu'un autre connecteur fait a un champ libellé par paramètre de cet appel.

- **Un service qu'une application exécute par son nom.** Fait pour les intégrations ERP de nomaubl, utilisable par
  toute application.
  - Une entrée d'un service peut être **obligatoire** (une case dans le Studio) : une exécution sans valeur pour elle
    — et sans défaut — est refusée avant toute étape, en la nommant. Un point d'accès qui expose le service la déclare
    obligatoire aussi.
  - Un service peut porter des **étiquettes** (les *Étiquettes* du Studio : `erp`…) : une application liste les
    services d'une étiquette (`liberty.screens.actions.services_tagged`) et en exécute un par son nom (`run_service` :
    comme un point d'accès servi par un service l'exécute — le droit de l'appelant à demander l'exécution est la
    barrière, le périmètre de données s'applique toujours ; un job : sans restriction).
  - Une colonne `pairs` dont `params_of` nomme un service au lieu d'un point d'accès montre un champ libellé par entrée
    du service (son rôle dessous, les obligatoires marquées).
  - **Des listes de lignes.** Une entrée d'un service peut être une liste (*Champs de chaque ligne* dans le Studio :
    `AG, RMK`…) — une étape la passe telle quelle à un point d'accès (une liste ou un dictionnaire n'est plus changé en
    texte). Un paramètre de point d'accès peut être *Une liste de lignes* (`type = "rows"`) : son corps JSON répète
    `{{#NOM}}…{{/NOM}}` une fois par ligne, les champs de la ligne comme variables dedans (un champ absent : vide), les
    copies séparées par des virgules — la grille d'un écran JD Edwards remplie de plusieurs lignes en un appel ;
    `{{#NOM:first}}` / `{{#NOM:rest}}` écrivent la première ligne à part des autres (une grille qui s'ouvre avec une
    ligne : modifiée, les autres ajoutées). Une colonne `pairs` montre les champs d'une entrée liste sous la forme
    `NOM.CHAMP`.
  - **Des noms à insérer, dits en mots.** Le `insert_names` d'une colonne peut nommer une **énumération** du
    dictionnaire (chaque valeur avec son libellé dans la langue de l'utilisateur) comme une liste ; sur une colonne
    `pairs`, il propose un sélecteur *Insérer une valeur* qui met `{nom}` au curseur du dernier champ saisi.

- Une entrée de menu peut afficher l'icône **pourcentage** (`icon = "percent"` : taux et taxes).

- **La page d'une application peut ouvrir une route à sa propre place** (contrat des pages version 24) :
  `sdk.useOpen()(chemin, { replace: true })` ferme l'onglet de la page — une page ouverte par-dessus une autre : cette
  ouverture — et ouvre la route, comme le bouton Retour. Un formulaire enregistré montre désormais ce qu'il a créé au
  lieu de rester ouvert dans un onglet à part.

- **Une session sur le serveur d'un connecteur API, une pour tout un service.** Pour un serveur qui garde quelque chose
  d'un appel à l'autre — l'AIS de JD Edwards garde l'écran qu'un bouton a ouvert, et l'appel suivant agit dessus.
  - Le connecteur dit comment une session s'ouvre et se ferme (Connecteurs → le connecteur API → Authentification →
    *Session*) : le point d'accès qui l'ouvre (`session_start`, appelé avec le compte du connecteur), où sa réponse la
    donne (`session_field`, AIS : `userInfo.token`), le point d'accès qui la ferme (`session_end`). Un point d'accès qui
    écrit `{{session}}` dans son chemin, son corps, sa requête ou ses en-têtes est fait dans une session.
  - Un service (une action partagée) garde UNE session par connecteur et serveur pour toute son exécution, fermée à sa
    fin — terminée, refusée ou en échec. Un point d'accès appelé seul a une session pour cet appel.
  - Un tel service s'exécute sur le serveur. Depuis le bouton d'un écran, le navigateur, qui appelle étape par étape, le
    confie désormais au serveur (`POST /api/actions/{id}/run`) : chaque étape est contrôlée avec les droits de
    l'utilisateur, comme avant, et ce que les étapes ont lié et retourné continue dans la chaîne de l'écran. Un point
    d'accès servi par le service, l'assistant et l'*Exécuter* du Studio l'exécutaient déjà là.
  - Une étape qui appelle un point d'accès garde ce dont le serveur a averti (`<étape>.warnings`), et une condition peut
    désormais tester si une valeur en **contient** une autre (`contains`, sans tenir compte de la casse) : un écran qui a
    arrêté son OK sur un avertissement et reste affiché est validé de nouveau par un `if`.
  - La session garde, de chaque réponse, ce que l'appel suivant doit renvoyer (`session_keep`, lu comme
    `{{session.<nom>}}` ; AIS : la position de la pile d'écrans, que chaque appel fait avancer) — les étapes d'un
    service n'ont pas à se le passer.
  - Une nouvelle étape, **Arrêter sur une erreur** (`fail`) : l'exécution s'arrête là et échoue avec son message
    (`{INPUT.x}`, `{étape.first_row.col}` remplis) — un contrôle après un `if` (l'écran n'est pas passé au suivant).
  - **Ce qui suit une étape point d'accès, dit sur l'étape** (son panneau : *Rappelé quand*, *Attendu*) : rappelée une
    fois quand une condition est vraie après l'appel (un avertissement a retenu l'écran — `again_when`,
    `again_endpoint` et ses valeurs, la réponse du rappel devenant celle de l'étape), puis ce qui doit être vrai,
    sinon l'exécution s'arrête avec ses mots (`expect`, `expect_message`). `this.` dans leur source est la réponse de
    l'étape (`this.first_row.currentApp`, `this.warnings`). Pareil sur le serveur et dans le navigateur.
  - *Attendu* aussi sur une étape requête et une étape fonction (`this.rows`, `this.first_row.<col>`), *Rappelé
    quand* sur une étape fonction (la même fonction, les mêmes valeurs). Une étape point d'accès garde les noms que
    son point d'accès donne à la réponse (`response_map`) : un contrôle lit `this.mapped.<nom>` — proposé par son
    nom (*form on top*).
- **Le Studio dessine un service de haut en bas.** Ses étapes numérotées l'une sous l'autre ; les contrôles d'une
  étape en lignes sous sa carte, en mots (*Rappel : form on top contient W03B11A → rappelé stack_press*, *Attendu :
  … sinon arrêter …*). Rien n'est ouvert au départ.
  - **Une étape dépliée est dessinée comme ce qui suit son appel** : l'appel, le test du *rappel* avec ses voies
    Oui / Non et le rappel, le test de l'*attendu* avec l'étape suivante sur Oui et l'arrêt sur Non. Un clic sur une
    case ouvre un petit panneau à côté avec ses seuls champs (le champ de la réponse, le test, la valeur ; le point
    d'accès rappelé et ses valeurs ; les mots de l'arrêt) ; *+ Rappelé quand…* / *+ Attendu…* ajoutent ce qui
    manque.
  - Une condition, une boucle ou un groupe se déplie en son flux, de gauche à droite ; sa condition, ou un arrêt à
    l'intérieur, se règle dans le même petit panneau.
  - Un service appelé par celui-ci se déplie en lecture seule, avec *Ouvrir ce service* (son propre éditeur,
    par-dessus).

- **Interfaces : les lignes absentes de la source, parmi celles de l'interface seulement, marquées en date JD Edwards.**
  Build → Interfaces, une fusion qui supprime ou marque les lignes que la source ne donne plus a deux nouveaux
  réglages.
  - **Seulement les lignes où** (`missing_where`) : une condition sur les colonnes de la cible (par ex.
    `origin = 'jde'`) qui désigne les lignes que cette interface apporte. Une table qui contient aussi des lignes
    saisies à la main, ou celles d'une autre source ou d'un autre environnement, les garde ; jusqu'ici toutes les
    lignes de la table étaient comparées.
  - **Ce que contient la marque** (`missing_kind`) : le moment où la ligne a disparu (une date-heure, comme avant) ou
    ce jour en date julienne JD Edwards (`jdedate`), pour une table qui suit les règles de JD Edwards et n'a pas de
    colonne date-heure.
  - La condition est vérifiée : une seule condition, les valeurs écrites dedans, ni instruction, ni commentaire, ni
    `;`, ni paramètre.
  - **Une fusion garde les colonnes que l'interface n'écrit pas.** Elle réécrivait chaque ligne entière : une valeur
    saisie à la main sur une ligne synchronisée (le type de transaction d'un client à côté des colonnes que donne JD
    Edwards) était effacée à chaque exécution. Désormais les colonnes que l'interface écrit sont remplacées, les autres
    gardées ; une nouvelle ligne reçoit pour elles les valeurs par défaut de la table, et une ligne revenue dans la
    source perd toujours sa marque *disparue*.
  - **Concaténer laisse de côté les valeurs vides** (`skip_blank`, une case de la règle) : `GMMCU`, `GMOBJ`, `GMSUB`
    joints par `.` donnent `61100.5200` quand le sous-compte est vide, et non `61100.5200.` — la façon dont JD Edwards
    écrit un compte.

- **Une base dont le pilote travaille en fils d'exécution (Db2, SQL Server, Oracle en mode thick) peut recevoir ses
  tables.** La connexion du framework à une telle base n'avait pas ce qui crée et complète les tables et lit leur
  structure (`run_sync`). Les tables d'une application (`sync_tables`), la table de travail d'une interface et la
  lecture d'un schéma y échouaient ; elles s'y font désormais comme sur PostgreSQL et Oracle.

## 7.0.119 — 2026-12-08

- **Les bibliothèques de l'interface à jour dans leurs versions :** React 19.3, React Router 7.18 (les corrections
  d'un risque CSRF et d'une redirection ouverte), Recharts 3.11, le client Socket.IO 4.8.4 (sa bibliothèque WebSocket
  montée à la version qui corrige deux failles d'épuisement mémoire), Vite 6.4.6 et les outils de construction.
- **Sécurité de l'interface : 22 de ses 26 vulnérabilités connues corrigées**, les 4 restantes dans les seuls outils
  de test (Vitest, jamais dans la page) :
  - **PDF.js 6.5** (la visionneuse PDF des pages des applications) : un PDF malveillant pouvait exécuter du
    JavaScript. PDF.js 6 demande un navigateur récent — Chrome / Edge 125 (mai 2024) ou Safari 18 (septembre 2024) ;
    un plus ancien affiche le PDF comme illisible.
  - **SheetJS 0.20.3**, le lecteur et l'écrivain Excel (import, export, les classeurs des pages), pris sur le site
    de SheetJS : la version npm (0.18.5) n'est plus publiée et avait deux failles (pollution de prototype, une
    expression régulière ralentie par un fichier piégé).
  - **i18next 27 et react-i18next 18** (les textes en anglais et en français) : un déni de service corrigé ; les
    traductions se comportent comme avant.
- **Les outils de l'interface à leurs versions actuelles :** Vite 8 (Rolldown : l'interface se construit en une
  demi-seconde ; les bibliothèques restent séparées, la première page charge les mêmes 440 ko — l'éditeur, les
  graphiques, Excel et Markdown seulement à l'usage), Vitest 5 et jsdom 31 (les 4 dernières vulnérabilités connues
  corrigées : il n'en reste aucune), ESLint 10 et TypeScript 6. TypeScript 7 attend son outil de vérification.
- **Colonnes redimensionnées à la main.** Dans une grille de données, glisser le bord droit d'un en-tête élargit ou
  rétrécit sa colonne (un trait pointillé montre où il tombera). Les colonnes s'ajustent à leur contenu jusque-là ; le
  premier redimensionnement garde chaque autre colonne à la largeur qu'elle avait à l'écran, et la grille défile de
  côté quand elle est plus large que la page. Une vue enregistrée garde les largeurs ; *Colonnes → Largeurs auto*
  rend les colonnes à leur contenu. L'en-tête trie toujours d'un clic et se déplace en le glissant — le bord ne fait
  ni l'un ni l'autre.
- **TanStack Table 9**, la bibliothèque de toutes les grilles (tri, filtres, regroupement, ordre et visibilité des
  colonnes, pages, édition en masse) : les grilles fonctionnent comme avant. Les fonctions qu'utilise une grille sont
  déclarées une fois (`services/gridFeatures.ts`), la page n'emporte qu'elles (+7 ko sur la première page, son nouveau
  magasin d'état) ; les types de la grille sous leur forme habituelle dans `types/table.ts`.
  Mesuré sur une grille de 39 401 lignes (Sécurité → Menus) : un tri en 30–50 ms au lieu de 60–80, une recherche en
  85–105 ms au lieu de 135, moins de mémoire ; le défilement inchangé.
- **Lucide 1** (les icônes : les mêmes, désormais masquées aux lecteurs d'écran par défaut — les boutons gardent
  leur nom) et **Monaco 0.58** (les éditeurs de code et de SQL, sur ses nouveaux imports pris en charge ; son
  morceau, chargé seulement avec un éditeur, fait 2,8 Mo) ; son nettoyeur HTML DOMPurify monté en 3.5 (deux failles
  corrigées) : `npm audit` n'en trouve aucune.
- **Une vérification du code sans avertissement :** sur les 90, les règles d'accès au clavier sont coupées jusqu'au
  chantier clavier (pas une priorité aujourd'hui), le curseur d'une boîte de dialogue dans son premier champ est
  voulu ; chaque liste de dépendances React a été revue — une visionneuse qui gardait la mise en forme du fichier
  précédent, une exécution d'écran qui nommait l'écran précédent, l'enregistrement du formulaire qui lit le
  formulaire du moment, des valeurs calculées une fois au lieu de chaque affichage ; celles voulues disent pourquoi.
  Les 5 de la grille de données, revues avec sa bibliothèque de tableau : il n'en reste aucune.
- **Un rechargement ou un arrêt ne laisse rien d'ouvert :** la purge périodique (notifications, paquets de
  changements, usage de l'IA) et un rechargement de la configuration s'attendent ; les notifications en cours
  d'envoi se terminent (10 s au plus) avant la fermeture des pools ; un traitement lancé à la main est attendu à
  l'arrêt même dans son premier instant.
- **Node 26** (la version long terme actuelle) construit l'interface dans l'image et les contrôles : Node 20 n'est plus
  maintenu depuis avril 2026. Les tests de l'interface tournent sous toutes les versions de Node.
- **FastAPI 0.165.2** (n'importe plus le module de journaux obsolète d'OpenTelemetry : les tests passent sans
  avertissement). Dependabot ne propose plus TypeScript 7 tant que le linter ne le prend pas en charge (sa PR ne
  pouvait qu'échouer).

## 7.0.118 — 2026-12-08

- **Un traitement enregistré dans `jobs.toml` garde le type de ses étapes.** Avec tomlkit 0.15.3, la version
  qu'apporte cette publication, un traitement écrit dans `jobs.toml` (un traitement intégré suspendu ou modifié pour
  la première fois) recevait `type = "StepType.PYTHON"` au lieu de `python`, et le fichier ne se chargeait plus. Les
  énumérations du framework sont désormais écrites par leur valeur, quelle que soit la bibliothèque TOML ; un test y
  veille.
- **Un arrêt attend les traitements en cours.** Quand le serveur s'arrête (une mise à jour, un redémarrage), les
  traitements encore en cours ont 30 secondes pour finir (*Paramètres → App → nomaflow*, `[jobs] shutdown_wait`) ;
  les autres sont annulés et enregistrés aussitôt *Annulé — stopped: server shutdown*, leurs connexions rendues, là où
  ils étaient tués puis trouvés *Échec — abandoned* au démarrage suivant. Aucune exécution planifiée ne démarre
  entre-temps. Les configurations Docker donnent 45 secondes au conteneur pour s'arrêter (`stop_grace_period`,
  `LIBERTY_STOP_GRACE` dans `.env`) : à garder au-dessus de l'attente.
- **Plus rien laissé ouvert.** Un fichier envoyé au serveur — le fichier d'un traitement, les données d'une table,
  un paquet de configuration, un plan ou un runbook de bascule — est fermé dès qu'il est lu, sans attendre le ramasse-
  miettes de Python. Tester un pool annuaire, ou une étape `ldap_sync`, contre un annuaire injoignable ne laisse plus
  sa connexion ouverte. Les dates écrites dans une base SQLite passent par des convertisseurs explicites (le même texte
  qu'avant ; Python 3.12 a déprécié les implicites). La suite de tests tourne sans un avertissement.
- **Dépendances à jour :** les bibliothèques Python (FastAPI 0.165, SQLAlchemy 2.1.10, httpx 0.29, cryptography 51,
  le SDK Anthropic 2.17, oracledb 26.2, python-socketio 5.19…) et les actions GitHub de la publication, qui tournent
  désormais sous Node 24. L'image est construite à partir du nouveau verrou.

## 7.0.117 — 2026-12-08

- **Une publication plus rapide, la même image.** L'image est construite et analysée pendant que les contrôles
  tournent ; seul ce qui ne peut être défait — ses étiquettes de version et `latest`, l'étiquette git, PyPI, la
  publication GitHub — les attend. L'image garde d'une version à l'autre ses bibliothèques système, son client Oracle
  et ses dépendances Python (seuls la mise à jour des paquets système et le framework lui-même sont reconstruits), et
  construit l'interface une fois au lieu d'une fois par architecture. Le contenu de l'image ne change pas : les mêmes
  paquets Python et système, fichier pour fichier. Les tests tournent en parallèle (`pytest -n auto`, pytest-xdist
  dans l'extra `dev`).

## 7.0.116 — 2026-12-08

- **L'audit d'un écran distingue une suppression et garde la ligne entière.** La `delete_query` d'un écran est
  enregistrée comme une suppression quel que soit son SQL : une suppression logique (`UPDATE … SET deleted_at = now()`)
  ne se lit plus comme une modification. Une modification — suppression logique comprise — enregistre la ligne entière
  telle qu'elle est après l'écriture (les colonnes remplies par une expression comme `now()`, et celles que l'instruction
  ne touche pas), comme une suppression l'enregistrait déjà avant. Les valeurs écrites par l'instruction restent
  enregistrées, comme avant, quand la table n'a pas de clé primaire, que la modification change une colonne de la clé
  ou touche plus de 500 lignes.

## 7.0.115 — 2026-12-07

- **nomadoc est toujours soumis à la licence**, comme nomasx1 et nomajde : son connecteur ne se charge qu'avec une clé
  de licence qui le couvre, quoi que dise son indicateur `licensed` sur disque. Les contrôles du framework tournent
  aussi sur une pull request vers `develop`.
- **Sécurité — ce qu'un utilisateur connecté apprend de l'installation.** `GET /api/plugins/callables` donnait à tout
  utilisateur connecté — un client d'une application compris — les fonctions de toutes les applications, leurs
  descriptions et le chemin du code sur le serveur : un développeur (ou un superutilisateur) les reçoit toujours toutes,
  les autres seulement celles qu'ils peuvent exécuter, sans le chemin. `GET /api/license` donnait à tous le nom et
  l'e-mail du titulaire de la licence, l'offre, les applications et l'échéance : ils sont réservés au superutilisateur
  (le tableau de bord technique les montre) ; chacun garde si les applications sous licence tournent et, sinon,
  pourquoi (le bandeau).
- **L'audit d'un écran fonctionne quel que soit le nom que la requête donne à ses valeurs.** La table d'audit
  (`audit_table = "AUD_<table>"`) prenait chaque valeur pour la colonne du même nom : une requête écrite
  `SET type = :TICKET_TYPE … WHERE id = :TICKET_ID_ORIGINAL` faisait échouer son audit, et l'enregistrement avec. L'instruction
  dit maintenant quelle colonne chaque valeur remplit (les colonnes et valeurs d'une insertion, le `SET` d'une mise à jour
  et les clés de son `WHERE`) ; une instruction qu'elle ne sait pas lire garde l'ancienne règle. Une valeur sans colonne
  dans la table d'audit est ignorée (un avertissement dans le journal du serveur) : l'enregistrement n'échoue jamais à
  cause de l'audit. **Une suppression garde la ligne supprimée** — toute la ligne, copiée juste avant qu'elle parte — et
  plus seulement ses clés.
- **`liberty-admin init-db` ne touche plus connectors.toml quand `[connectors] pools_path` contient le pool par défaut.**
  Il ne regardait que connectors.toml : son pool par défaut vide (ou un `${LIBERTY_DB_URL}` non défini), il y écrivait un
  pool par défaut — alors que celui du fichier de pools local est celui qui tourne — puis créait les comptes dans cette
  nouvelle base. `set-default-pool` dit où le pool par défaut est défini et n'écrit rien.

## 7.0.114 — 2026-12-07

- **Enregistrer les connecteurs ne réécrit plus tout le fichier.** L'éditeur reçoit les connecteurs sans leurs valeurs par
  défaut et les renvoie ainsi ; comparé à un fichier qui les écrit (`method = "GET"`, `params = []`…), chacun semblait changé
  et était réécrit — un point d'accès enregistré, des milliers de lignes modifiées. Les connecteurs sont maintenant comparés
  comme la configuration qu'ils décrivent : seul celui qui a vraiment changé est réécrit, le reste du fichier reste tel quel.
- **Authentification unique : un seul compte par personne, et les rôles qu'envoie le fournisseur d'identité.**
  *Administrer → App → OpenID Connect*, tout fournisseur. Une personne qui a déjà un compte Liberty y est désormais
  **liée** à la première connexion au lieu d'en recevoir un second (`nom-2`) : le compte du même nom d'utilisateur — il se connecte
  alors par le SSO seulement : son mot de passe local, s'il en avait un, est retiré (il ne pourrait plus être changé) —, sinon le seul compte dont l'e-mail est l'e-mail vérifié du
  fournisseur (sans tenir compte de la casse ; un e-mail que le fournisseur marque non vérifié n'est pas rapproché). Un
  compte déjà lié à une autre identité, ou deux comptes avec cet e-mail, sont refusés avec la raison — jamais devinés.
  Sinon le compte est créé comme avant (**Créer le compte à la première connexion**, `[oidc] auto_create`, activé par
  défaut ; désactivé : seules les personnes qui ont un compte se connectent) — le nom d'utilisateur depuis la claim du
  nom d'utilisateur, le nom et l'e-mail depuis les leurs, sans mot de passe local —, désormais borné par les
  **domaines de messagerie** pour lesquels un compte peut être créé (`allowed_domains` : une personne hors de ces
  domaines, sans e-mail ou dont le fournisseur marque l'e-mail non vérifié n'en a pas), avec les **rôles donnés à un
  compte créé** (`default_roles`) et ceux qu'associe le fournisseur ; sans aucun, un compte sans rôle peut se connecter
  mais ne voit rien tant qu'un rôle ne lui est pas donné dans Accès. **Les rôles du fournisseur** : `roles_claim` nomme la claim (`groups`, `roles`, une
  claim imbriquée par son chemin à points, `realm_access.roles` ; une liste, ou un texte séparé par des espaces ou des
  virgules), `role_map` associe chaque valeur à des rôles Liberty (l'identifiant d'un groupe Entra ID → `admin`),
  `match_role_names` prend une valeur égale à l'identifiant d'un rôle pour ce rôle. Les rôles sont définis dans
  Liberty, jamais créés depuis un jeton. À chaque connexion, avant que les jetons de la session soient faits, les rôles
  que donne le fournisseur sont ajoutés, ceux qu'il donnait et n'envoie plus sont retirés, les rôles donnés dans
  Liberty restent ; un rôle associé que Liberty n'a pas est ignoré et journalisé une fois ; quand Entra ID laisse les
  groupes hors du jeton (trop nombreux), les rôles restent tels quels. Ce que le fournisseur a donné est gardé sur le
  compte (`idp_roles` : dans auth.toml, ou une colonne que `liberty-admin init-db` ajoute à `ly2_users` — l'image le
  lance à chaque démarrage) ; *Accès → Utilisateurs* marque ces rôles et les comptes d'authentification unique *SSO*.
  Une connexion refusée dit pourquoi sur la page où elle revient, dans la langue de l'utilisateur (ou un 403). Les
  claims du nom d'utilisateur, de l'e-mail, du nom et des attributs lisent aussi une claim imbriquée par son chemin à
  points. Exemples (groupes Entra ID, rôles
  de royaume Keycloak) dans `config/app.toml`.
- **Un utilisateur se duplique, se désactive et se supprime dans Accès.** Le dialogue d'un utilisateur (*Administrer →
  Accès → Utilisateurs*) a trois actions à côté de son nom. **Dupliquer** demande le nom d'utilisateur, le nom
  affiché, l'e-mail et le mot de passe du nouveau compte (aucun : un compte qui se connecte par l'authentification
  unique, comme à l'ajout) et dit ce qui est copié : les rôles (l'accès développeur avec eux), les attributs de
  périmètre (les sociétés…, les comptes sur les serveurs des applications) et le statut de superutilisateur ; pas le
  mot de passe, les jetons ou clients connectés, les vues enregistrées ni les notifications — le nouveau compte est
  actif. **Désactiver** / **Réactiver** : un compte désactivé ne se connecte plus — le mot de passe, OIDC, un jeton de
  rafraîchissement, un jeton personnel (MCP) ou d'API et les clients connectés par la connexion OAuth sont tous refusés
  à leur prochain usage, une session ouverte prend donc fin dans l'heure ; la liste le marque *désactivé* et décocher
  *Afficher les utilisateurs désactivés* les masque. **Supprimer**, une fois confirmé : le compte part avec les clients qu'il a
  connectés ; ses vues enregistrées, ses notifications et les tâches de bascule qui le nomment restent. Refusé pour
  son propre compte et pour le dernier superutilisateur actif (le désactiver ou lui retirer le statut aussi). Routes :
  `POST /admin/access/users/{username}/duplicate`, `DELETE /admin/access/users/{username}` (superutilisateur),
  désactiver / réactiver par `PATCH /admin/access/users/{username}` `is_active` ; `liberty-admin duplicate-user
  <source> <username>`, `disable-user`, `enable-user`, `delete-user`.
- **Un compte supprimé puis recréé sous le même nom est un autre compte.** Chaque nouveau compte reçoit une clé
  propre (`account_key` : un champ de l'utilisateur dans auth.toml, une colonne de `ly2_users` ajoutée au prochain
  démarrage), portée par ses jetons de rafraîchissement, personnels (MCP / API), de réinitialisation du mot de passe
  et OAuth et comparée à leur usage : les jetons d'une personne supprimée sont refusés par le compte recréé sous son
  nom (avec le stockage TOML le nom est le sujet du jeton ; sous SQLite un identifiant peut revenir) — la nouvelle
  personne crée les siens. Les comptes existants restent sans clé, comme leurs jetons : ceux-ci continuent de
  fonctionner tant que le compte n'est pas supprimé.
- **Le runbook Excel d'un plan de bascule, pour qui suit la bascule dans Excel.** Le bouton **Runbook Excel** du plan
  télécharge maintenant un classeur construit par le serveur (c'était une liste de colonnes à plat). La feuille
  *Runbook* : chaque tâche sous sa phase et sa section (lignes de titre, groupées — les boutons 1 2 3 d'Excel la
  replient sur les phases ou les sections), avec son responsable, ses contributeurs, son référent, son application,
  son entité, ce qu'elle attend, sa durée, son début et sa fin prévus (des dates depuis T0, ou `T0+h:mm` tant que T0
  n'est pas fixé ; une tâche avant ou après la fenêtre montre son échéance), si elle est sur le chemin critique (son
  code en rouge), son statut choisi dans une liste, le début et la fin à taper et le temps qu'elle a pris (une formule,
  en rouge au-delà du prévu), ses commentaires et son fichier en lien ; l'en-tête et les deux premières colonnes
  restent visibles, un filtre sur chaque colonne, les lignes faites / en cours / en échec colorées, imprimé en A3
  paysage sur une page de large. La feuille *Synthèse* : les faits du plan (T0, fin, fenêtre, marge, tâches critiques,
  notes) et son avancement par phase, équipe et responsable — des formules sur le Runbook, ce qui y est tapé compte
  aussitôt. Dans la langue de la page, les heures dans le fuseau du lecteur. Route :
  `GET /api/cutover/{app}/plans/{id}/runbook?lang=&tz=` (lecture).
- **Le runbook Excel revient dans le plan une fois rempli.** La page d'un plan a **Importer le runbook** (pour qui
  peut modifier le plan) : le runbook téléchargé avec **Runbook Excel**, rempli dans Excel — statuts choisis dans la
  liste, début et fin tapés, durées, commentaires, responsables, contributeurs, référent, application, entité — est lu
  par le serveur et la boîte de dialogue montre ce qu'il change, tâche par tâche, chaque champ *avant → après*, avant
  que rien ne soit écrit ; **Appliquer** l'écrit en une transaction. Les tâches sont reconnues par leur code ; celles du
  plan que le classeur ne liste pas restent telles quelles, une ligne sans code est ignorée (comptée), un code absent
  du plan est nommé et laissé de côté. Une cellule vide efface la valeur ; une colonne retirée du classeur ne change
  rien. Les heures sont lues dans le fuseau où le runbook a été écrit et gardées en UTC ; une durée en `[h]:mm`, en
  fraction de jour ou tapée (`1:30`, `1 h 30`, des minutes). Un statut hors de la liste, une date ou une durée
  illisible, une tâche deux fois : l'import est refusé, chaque cellule nommée par sa ligne, jusqu'à ce que le classeur
  soit corrigé. Le classeur se décrit lui-même (un marqueur dans sa feuille cachée Listes : `liberty-cutover-runbook`
  v1, l'application, le plan, sa langue, son fuseau, les clés des colonnes) : un en-tête reformulé ou une colonne
  insérée ne fait pas perdre une colonne ; un fichier qui n'est pas un runbook, ou le runbook d'une autre application,
  est refusé ; celui d'un autre plan de l'application n'est appliqué qu'une fois confirmé. Non repris : le code, le
  titre, le type, ce qu'elle attend, les dates prévues, le chemin critique, le temps passé et le fichier. Routes :
  `POST /api/cutover/{app}/plans/{id}/runbook/preview` et `…/runbook/apply` (modification ; le classeur envoyé, champ
  `file`, 10 Mo au plus ; `other=true` pour le runbook d'un autre plan).
- **Un plan de bascule passe sur une autre installation de Liberty.** La page d'un plan a un bouton **Exporter** : le
  plan en fichier (`<nom du plan>.cutover.json`) — sa fenêtre, ses notes, ses phases et ses tâches dans l'ordre du
  plan, chacune avec son équipe, son responsable, son type, ses minutes, ce qu'elle attend, son statut, ses
  commentaires, son échéance ; pas ses exécutions, ni quand ses tâches ont commencé ou fini. La liste des plans a
  **Importer un plan** : le fichier choisi, la boîte dit ce qu'il contient (phases, tâches, responsables) et en fait
  un nouveau plan dans l'application et l'environnement choisis, sous le nom du fichier ou un autre. Ses statuts
  repassent *À faire* par défaut — un plan déplacé sur une autre plateforme repart de zéro ; une case les garde. Le
  fichier est vérifié en entier avant toute écriture et chaque problème est nommé avec sa tâche (phase, type ou statut
  inconnu, une attente d'un code absent du fichier, un code utilisé deux fois, des minutes négatives, un texte trop
  long, une date fausse) ; le fichier d'une autre application est refusé. Routes :
  `GET /api/cutover/{app}/plans/{id}/export` (lecture), `POST /api/cutover/{app}/plans/import` (modification ; le
  fichier envoyé ou en corps JSON, `name`, `reset`).
- **Une tâche de bascule dit l'application qu'elle touche, son référent, ses contributeurs, l'entité et son fichier.**
  Cinq champs facultatifs à côté de l'équipe et du responsable, plus enfouis dans les commentaires : *Application*
  (JDE, Excel…), *Référent* (qui la valide), *Contributeurs* (qui y travaille avec le responsable, séparés par des
  virgules), *Entité* (ALL, une société…) et *Fichier* (un fichier de paramétrage ou un script : un nom, un chemin ou
  un lien — montré comme un lien qui s'ouvre dans un nouvel onglet, sous son nom). La liste des tâches et le tableau
  de l'exécution filtrent sur l'application et l'entité et les montrent sur chaque ligne ; une longue liste de codes
  attendus tient sur une ligne (ses premiers codes et *+n*). Quand une tâche peut commencer, ses contributeurs qui
  sont utilisateurs Liberty sont prévenus comme son responsable (une fois chacun). Le runbook Excel et le fichier d'un
  plan portent les cinq champs (un fichier sans eux s'importe toujours). Un modèle les pose sur une section ou par une
  table en ligne au bout de la ligne d'une tâche :
  `["DBA", 60, "manual", "Backup", "Sauvegarde", {application = "JDE", entity = "ALL"}]`.
- **Un plan de bascule a ses Ressources : les personnes du projet, et qui est prévenu.** Un cinquième onglet,
  **Ressources** : chaque personne du projet avec son organisation, son rôle, son e-mail, son téléphone et
  l'utilisateur Liberty qu'elle est ; la liste dit combien de tâches la nomment (responsable · référent · contributeur)
  et comment elle est prévenue quand une de ses tâches peut commencer — *Liberty + e-mail* (liée à un utilisateur, ou
  son nom est un identifiant), *e-mail seul* (sa propre adresse), *non prévenu*. **Reprendre les noms des tâches
  (n nouveaux)** crée une ressource pour chaque nom que portent les tâches, liée à l'utilisateur Liberty qu'elle est
  (son identifiant, son nom affiché ou son e-mail) ; une personne non liée montre l'utilisateur de même e-mail ou de
  même nom, lié en un clic. Un nom est unique dans le plan quelle que soit sa casse ; renommer une personne la renomme
  dans toutes les tâches du plan (responsable, référent, chaque contributeur) ; retirer une personne que des tâches
  nomment demande confirmation et laisse les textes des tâches tels quels. L'éditeur de tâche choisit le responsable,
  le référent et les contributeurs (des pastilles) parmi les personnes du plan, chacune avec la façon dont elle est
  prévenue ; un nom saisi qui n'en est pas une le devient à l'*Enregistrement* (un plan encore sans ressources propose
  toujours les utilisateurs Liberty). Quand une tâche peut commencer, son responsable et ses contributeurs sont
  prévenus via les ressources : une personne liée à un utilisateur dans la boîte de réception et par e-mail, une
  personne avec un e-mail et sans utilisateur par e-mail seul (une fois chacun). Le fichier d'un plan porte ses
  personnes (l'utilisateur Liberty d'une personne gardé là où l'installation l'a ; un fichier plus ancien s'importe
  comme avant) et le runbook Excel a une feuille *Ressources* après la Synthèse (l'import ne la lit pas). Table
  `ly2_cutover_resource` (créée au démarrage) ; routes `GET|POST /api/cutover/{app}/plans/{id}/resources`,
  `PUT|DELETE …/resources/{rid}` (`force=true` tant que des tâches la nomment), `GET|POST …/resources/from-tasks`
  (lecture pour lister, modification pour écrire).

- **La carte de liens d'un tableau de bord ouvre une page de Liberty sur quelque chose, et une fonction d'une
  application peut donner ses liens.** Un lien peut être une **route** (`route = "/app/nomafile/files?space=3&path=factures"`) :
  un chemin dans Liberty, ouvert dans un onglet comme une entrée de menu — la page lit ce que dit son adresse ; seul
  un chemin depuis la racine de Liberty (jamais `//hôte`, un schéma ou une barre oblique inverse) est accepté, avec un
  libellé. Une carte de liens peut nommer une **fonction** (`callable = "<module>:<fonction>"`, une fonction `j_`
  d'une application) : à l'ouverture du tableau de bord, elle est appelée pour le lecteur et répond `{links: [...]}`
  dans la même forme (menu / route / url, libellé, description, icône, `l.fr`), ajoutés après les liens propres de la
  carte — devenus facultatifs. Qui peut ouvrir le tableau de bord (`dashboard:<id>`, ce que donne son entrée de menu)
  ou exécuter la fonction (`plugin:<module:fonction>`) les lit ; pour tout autre, la carte ne garde que ses propres
  liens. La licence et la liste autorisée s'appliquent comme pour toute fonction ; un lien qui n'en est pas un est
  écarté (journalisé) ; une fonction qui échoue le dit sur sa carte et le reste du tableau de bord se charge ; une carte
  à qui la fonction ne donne aucun lien (et qui n'en a pas en propre) est écartée — pas de carte vide.
  *Paramètres → Tableaux de bord* : l'éditeur de la carte de liens a *Liens donnés par une fonction* (le sélecteur de
  fonction partagé) et *Page de Liberty* pour chaque lien.

## 7.0.113 — 2026-12-07

- **Enregistrer les connecteurs ne réécrit que ce qui a changé.** L'éditeur des connecteurs (et tout ce qui enregistre
  par lui) réécrivait tout `connectors.toml` avec tomli_w : commentaires perdus, mise en page changée, un écart de
  6 000 lignes pour un point d'accès. Il modifie maintenant le fichier avec tomlkit et ne remplace que les connecteurs
  qui diffèrent — les autres, les pools, les commentaires restent tels qu'écrits (~0,3 s sur 600 ko) ; un
  enregistrement qui ne change rien n'écrit rien.
- L'assistant appelle un point d'accès API qui modifie des données dès que ses outils d'écriture sont actifs, comme il
  écrit par un écran : `api_run` propose une carte que l'utilisateur applique (avec la permission `api:` du point
  d'accès), et `list_connectors` lui liste les points d'accès API — sans plus demander `[ai] api_tool`, qui n'ajoute
  plus que `api_call` (lire un point d'accès). Avant, sans `api_tool`, l'assistant disait n'avoir aucun outil pour un
  point d'accès hors d'un écran.
- **Un écran JD Edwards lit les dates que Liberty lui envoie.** La commande client de l'assistant était refusée —
  *Date - Order/Transaction is invalid; Date - Requested is invalid* : le format de date du connecteur AIS était
  vide, la date partait donc en `2026-12-07` alors qu'un écran JDE ne lit une date que dans le format du compte qui
  fait les appels. Un **Format de date** vide est désormais détecté sur le serveur : le nouveau réglage **Format de
  date détecté par** (`date_format_from`) d'un connecteur API nomme la fonction de l'application qui le demande —
  appelée une fois par environnement (par utilisateur quand chaque appel est fait en son nom), conservée jusqu'au
  rechargement suivant, redemandée une minute après un échec. Un format écrit dans le connecteur l'emporte toujours.
  L'éditeur du connecteur indique sous le champ vide ce qui a été détecté (*détecté : MM/dd/yyyy*, redemandé à la
  demande), et l'onglet Test écrit les dates de la même façon.
- **Une date refusée par le serveur est expliquée.** Quand un appel est refusé et que le refus parle d'une date,
  l'erreur ajoute comment chaque date a été envoyée (telle quelle, ou dans quel format, écrit ou détecté) et le
  réglage qui en décide — dans la langue de l'utilisateur. Les outils de l'assistant renvoient ce texte : il
  explique au lieu de réessayer.
- **Plus jamais manqué :** le contrôle d'intégrité signale un point d'accès API ayant une variable date dont le
  connecteur n'écrit ni ne détecte de format de date (*Date format not set*), et l'éditeur du point d'accès le dit
  au-dessus de ses variables.
- **Enregistrer les menus n'écrit plus toutes les valeurs par défaut.** Le constructeur de menus écrivait
  `applications = []`, `screens = []`, `params = {}`, `override = false`, `roles = []` et une table de traductions
  vide dans chaque entrée : le fichier garde désormais ce que dit chaque entrée, comme les autres sections — un menu
  inchangé est réécrit tel qu'il était.
- **Un outil d'assistant d'une application peut modifier quelque chose — par une carte.** Un outil de `ai.toml`
  marqué **writes** (`[ai.<app>.tools.<id>] writes = true`, la case *Modifie quelque chose* dans Liberty Next →
  Logique → IA) a une fonction qui reçoit `apply` : dans la conversation elle est appelée avec `apply = false` pour
  vérifier et dire ce qu'elle ferait, et sa réponse devient une carte (son `summary`, ses `notes`) ; rien n'est fait
  avant que l'utilisateur l'applique — `POST /ai/app-tool` rappelle la fonction avec les arguments de la carte et
  `apply = true`, chaque permission vérifiée de nouveau, la modification gardée dans le relevé d'usage de l'IA. Par
  MCP (modifications permises) c'est fait aussitôt. Proposé seulement quand `[ai] write_tools` est actif et à qui
  détient `ai:write` en plus de la permission de l'outil ; la permission `liberty:develop` en fait un outil de
  développeur, comme les pages de construction. La carte propre d'une fonction (des fichiers à télécharger) passe
  telle quelle ; sa fonction peut recevoir l'état de l'application (`app_state`). Enregistrer `ai.toml` n'écrit plus
  `writes = false` sur chaque outil. Une telle fonction ajoute des points d'accès à un connecteur API comme une
  carte `api_build` appliquée (`liberty.web.admin.assistant.add_endpoints`) ou en remplace un sur place
  (`replace_endpoint` : seul ce point d'accès réécrit dans `connectors.toml`, validé, archivé, puis rechargé) — un
  développeur.

- **La modification d'un point d'accès par l'assistant est faite — et une carte qui ne change rien le dit.**
  L'assistant avait reconstruit `form_P4210_W4210A_add_row` avec une entrée établissement (branch/plant),
  l'utilisateur avait appliqué la carte, et le point d'accès était resté tel quel : la carte de `create_from_server`
  CONSERVAIT un point d'accès du même nom déjà sur le connecteur (`existing_endpoints = "keep"` de l'assistant de
  création), et l'application répondait « appliquée » avec le résumé de la carte. Désormais un point d'accès
  reconstruit qui diffère de celui en place est refusé en disant ce qui changerait, sauf avec
  `replace_existing = true` : la carte le REMPLACE alors (dit sur la carte : variables ajoutées / retirées, corps,
  chemin, libellés). `change_endpoint` change plus que des noms : `set` (chemin, corps, méthode, en-têtes,
  libellés…), `params` (une variable ajoutée ou modifiée), `remove_params`, en plus de `rename_variables` (deux noms
  fusionnés en un) ; appliqué, le point d'accès est remplacé par sa version modifiée dans `connectors.toml` tel qu'il
  est écrit — seul ce point d'accès réécrit par tomlkit, les commentaires, les autres connecteurs et les pools
  inchangés, validé, versionné, rechargé —, et la réponse dit ce qui a changé. Toute carte appliquée par
  `POST /admin/config/apply-proposal` est comparée à la configuration d'avant (les fichiers tels qu'ils se chargent) :
  une carte qui n'a rien changé répond `applied = false`, « Nothing changed — … » avec la raison, la carte l'affiche
  comme non appliquée et l'assistant doit le dire. La route de création dit quels points d'accès elle a ajoutés,
  remplacés ou conservés (`kept_endpoints`, `replaced_endpoints`) et ne réécrit plus `connectors.toml` quand elle les
  conserve tous.
- **L'assistant supprime un point d'accès que rien n'utilise.** `delete_endpoint` propose une carte qui supprime un
  point d'accès d'un connecteur API ; elle est refusée tant que quelque chose l'utilise — ce que trouve *Rechercher
  les utilisations* (un écran qui lit ou enregistre par lui, une action, une liste de valeurs, une règle de
  notification, un guide) et les suites de tests de l'application qui l'appellent —, le refus les listant. Vérifié de
  nouveau quand la carte est appliquée, puis retiré de `connectors.toml` tel qu'il est écrit (versionné d'abord). Un
  outil de développeur (`liberty:develop`) pour qui détient aussi `ai:write`, dans le chat seulement (une carte),
  comme les autres outils de construction.

## 7.0.112 — 2026-12-04

- **Un tableau de bord ou un graphique peut de nouveau être supprimé.** La suppression réécrivait tout le fichier à
  partir de ce qui était chargé, en retirant chaque valeur égale à sa valeur par défaut — le `type` d'un widget avec,
  quand c'était celui de son genre — et le fichier laissé ne se lisait plus : *delete leaves dashboards invalid …
  Unable to extract tag using discriminator 'type'*, rien supprimé. L'entrée part désormais du fichier tel qu'il est
  écrit, les autres restent exactement telles quelles ; dupliquer un tableau de bord ou un graphique fait de même.
  Supprimer un écran n'écrit plus toutes les valeurs par défaut des autres écrans dans screens.toml.
- **Un écran ou une entrée de menu proposés par l'assistant s'appliquent sans toucher au reste.** En appliquer un
  réécrivait tout screens.toml (ou menus.toml) avec chaque valeur par défaut écrite : plus rien de livré ne semblait
  intact ensuite, et la mise à jour suivante ne rafraîchissait aucun écran ni menu de l'application — chacun conservé
  et listé comme modifié localement. L'entrée est désormais ajoutée au fichier tel qu'il est écrit, les autres restent
  exactement telles quelles. Un écran proposé par l'assistant était aussi refusé (*merged screens invalid … id Field
  required*) : il est maintenant vérifié comme le fichier le lit.
- **Une ligne de liaison vide n'est plus enregistrée.** Ajouter dans une liste de liaisons (les arguments d'une
  action, d'une liste de valeurs, le filtre d'un onglet imbriqué) laissait `{param = "", source = ""}` dans le fichier
  quand personne ne la remplissait ; une liaison qui ne nomme aucun paramètre est écartée à la lecture, l'enregistrement
  suivant ne l'écrit plus.
- **La conversation avec l'assistant se lit dans l'ordre du tour :** le pli des outils utilisés est au-dessus de sa
  réponse, plus en dessous.

## 7.0.111 — 2026-12-04

- **Une application peut être retirée même si un rôle prédéfini donne des droits dessus.** Le rôle Développeur
  Liberty (les menus de toutes les applications) ou le rôle d'une autre application qui la nommait refusait le retrait
  (*roles.toml — role_template: liberty_developer (names 'menu:nomaubl:*')*). Un rôle ne fait que donner : ses droits
  sur l'application ne donnent rien tant qu'elle est absente et fonctionnent de nouveau à son retour. Le rôle reste
  désormais tel que livré, parmi ce qui reste, et le retrait se fait.

## 7.0.110 — 2026-12-04

- **Un endpoint exporté pour un autre outil.** Un connecteur API peut déclarer des `exports` : une fonction d'une
  application qui écrit l'un de ses endpoints en fichiers qu'un autre outil importe (nomajde : un endpoint de
  formulaire JD Edwards en orchestration de l'Orchestrator Studio). Dans l'éditeur d'API, un endpoint propose
  **Exporter…** quand son connecteur en a un : la fonction pose d'abord ses questions, puis écrit les fichiers, à
  télécharger un par un ou tous ensemble. L'endpoint est envoyé tel qu'il est édité, enregistré ou non ; Liberty
  n'écrit rien sur le serveur. Les *exports* du connecteur sont listés et édités à côté de ses générateurs. Route
  `POST /admin/config/api/export` (d'un développeur), en deux étapes — options, puis construction ; les fichiers sont
  vérifiés (un chemin relatif, du texte ou du base64, 5 Mo en tout).
- **L'assistant exporte aussi un endpoint.** `export_endpoint` (d'un développeur, dans la conversation) pose les mêmes
  questions et propose les fichiers en carte : *Télécharger* les donne au navigateur, rien d'autre n'est appliqué.
- **Expérimental : les fichiers importés dans l'autre outil depuis Liberty.** Un export peut aussi remettre lui-même
  ses fichiers à l'autre outil, quand son application le sait — activé par connecteur (*Importer aussi dans l'autre
  outil*, à côté de l'export dans l'éditeur d'API ; désactivé par défaut, car l'autre outil peut n'offrir pour cela
  qu'un service non documenté). Exporter… montre alors, après les fichiers, **Vérifier** (comment l'outil lit chaque
  fichier : nouveau, existe déjà, refusé — rien n'est créé) et l'import, proposé seulement quand tous sont nouveaux.
  Étapes `check` / `deliver` de `POST /admin/config/api/export` (refusées tant que `deliver` de l'export est
  désactivé), chaque import écrit dans le journal avec qui l'a demandé.
- **Une carte appliquée pendant que l'assistant écrit encore : il continue.** Appliquée avant la fin du texte du tour,
  le *Appliqué — passe à l'étape suivante* d'une carte était perdu, et l'assistant attendait qu'on lui dise
  *continue* ; il attend maintenant la fin du tour, puis continue (un Arrêt ou une nouvelle conversation l'annule).
- **create_from_server redemande les options pour un formulaire choisi.** Les choix qui suivent une autre réponse (les
  champs du formulaire où un enregistrement est édité) sont ceux du défaut : l'assistant redemande maintenant les
  options avec son propre choix avant de construire, au lieu de construire avec les noms du défaut.
- **L'assistant montre ce qu'il fait.** Pendant qu'il travaille, une carte remplace les « … » : *En cours*, le temps
  écoulé, chaque étape en mots (*Recherche dans le catalogue*, *Lecture des données*, *Préparation d'un écran*…) cochée
  une fois faite, barrée en cas d'échec, celle en cours qui tourne, avec ce qu'elle a reçu à côté ; puis *rédaction de
  la réponse…* ; Arrêter à portée de main. Le détail des appels d'outils reste replié sous la réponse une fois terminée.
- **L'assistant où vous le voulez.** Trois places, choisies depuis son en-tête et gardées par le navigateur :
  **à côté de la page** (par défaut — la page fait de la place au lieu d'être couverte, le bord se tire pour l'élargir),
  **une fenêtre** sur la page (déplacée par son titre, redimensionnée par son coin, réduite en pastille qui dit quand il
  travaille encore — la réponse continue), ou **une page entière** en onglet (`/assistant` : les conversations et notes
  à gauche, la conversation à côté). Entre le côté et la fenêtre, une réponse en cours continue ; la page entière est
  une autre vue, proposée une fois la réponse terminée. Une question envoyée depuis un écran ou une page ouvre
  l'assistant là où il est voulu. Sur un téléphone, il couvre toujours la page.
- **Les questions suggérées, seulement quand elles aident.** Les questions de départ de l'installation ne s'affichent
  que sur une conversation vide ; une fois commencée, les suites proposées par la dernière réponse tiennent sur une
  ligne (*3 suggestion(s) ▸*), dépliée d'un clic. Une ampoule dans l'en-tête de l'assistant les masque toutes, pour qui
  ne pose que ses propres questions — gardé par le navigateur.

## 7.0.109 — 2026-12-04

- **Accès → Rôles, refait pour trouver et lire.** Les rôles sont groupés par l'application qui les fournit (ceux de
  Liberty Next d'abord, les vôtres à la fin), avec une recherche et le nombre de personnes qui détiennent chacun. Le rôle
  s'ouvre à côté : son libellé, une marque *De la livraison · suit chaque mise à jour* sur un rôle prédéfini, Dupliquer
  et **Supprimer** (refusé tant que quelqu'un le détient, en le nommant), et quatre onglets — Menus, Autres accès,
  Périmètre des données, Personnes. Chaque entrée de menu dit en mots *Masqué / Lecture / Lecture et modification* (ou
  *Comme son dossier*, *Par entrée*), et *fonctionne* quand le détenteur du rôle la verra ; dossiers et applications
  s'ouvrent repliés ; une ligne d'aide courte, le reste sous *plus*.
- **Cocher une page suffit.** Un droit de menu sur une page fournie par une application donne maintenant les fonctions
  que la page appelle, lues dans la page construite : en **Lecture**, celles que leur module marque en lecture seule
  (`READ_ONLY = frozenset({...})` dans le module), en **Lecture et modification**, toutes. Une fonction que son module
  ne marque pas demande *Lecture et modification* : une marque oubliée refuse, elle n'expose jamais. Plus de lignes
  `plugin:` à ajouter à la main pour qu'une page fonctionne.
- **Un rôle prédéfini suit la livraison.** Ajouté depuis le catalogue, un rôle garde la référence de ce que la livraison
  donnait à son enregistrement : ce qu'une mise à jour lui ajoute ou lui retire parvient à ceux qui le détiennent, et
  ce que vous avez changé vous-même est conservé. Un rôle ajouté avant dit ce que suivre la livraison ajouterait et
  retirerait, et la suit en un clic (*Suivre la livraison*).
- **Accès → Vérifier un utilisateur.** Choisissez une personne et une application : son menu tel qu'elle le verra,
  chaque entrée disant *fonctionne · lecture*, *fonctionne · lecture et modification*, ou ce qui manque en mots, et
  lequel de ses rôles la donne ; une entrée choisie est expliquée à côté, avec le rôle à ouvrir pour donner plus. La
  réponse est celle du serveur (`GET /admin/access/check`).
- **Un tableau de bord sur un connecteur API est montré à qui son entrée de menu le donne.** Ses widgets étaient
  vérifiés avec des permissions `sql:` même quand ils lisent un point d'accès API (`api:`), si bien qu'un rôle ayant
  l'entrée voyait le tableau refusé ; les graphiques de même.
- **Une autre personne qui se connecte part de sa propre page d'accueil.** Se déconnecter puis se connecter sous un
  autre nom dans le même onglet du navigateur rouvrait les onglets et la page de la personne précédente (un onglet
  Accès disait alors « pas le droit de lire »). Les onglets et la page où revenir sont maintenant à la personne qui
  les a ouverts ; la même personne qui se reconnecte les retrouve.
- **L'assistant construit lui-même un écran sur un serveur API.** Un nouvel outil de construction, `create_from_server`,
  lance les générateurs « Créer depuis… » d'un connecteur API (pour JD Edwards : une application, un formulaire, une
  version d'état, une table, une fonction métier, une orchestration) : il trouve le candidat, dit ce qu'il a trouvé et
  quoi répondre, puis propose les points d'accès, l'écran et son entrée de menu en une seule carte, appliquée par la
  route validée de l'éditeur. Il ne répond plus qu'il faut écrire le connecteur à la main. La recherche des
  connecteurs tient aussi compte du nom du connecteur (« ais orchestration »).
- **Un enregistrement n'échoue plus sur les actions de sélection d'un autre écran.** Les actions sur plusieurs lignes
  (`selection_actions`) perdaient leur type quand les écrans étaient réécrits : un enregistrement qui vérifie tout le
  fichier des écrans — dont l'application de la carte de l'assistant — était refusé (« Unable to extract tag using
  discriminator 'type' »). Toutes les listes d'actions d'un écran le gardent désormais.
- **L'assistant trouve un enregistrement là où un utilisateur le chercherait.** Pour un client par son nom ou un
  article, il cherche d'abord l'écran ou le modèle de l'Explorateur de données du sujet et le lit avec un filtre, au lieu
  de répondre que rien ne permet de le chercher. La recherche des connecteurs trouve aussi une requête par l'écran qui la
  lit (« carnet d'adresses » trouve la requête de l'écran Carnet d'adresses).
- **Une connexion coupée avec Anthropic ne termine plus le tour de l'assistant sur une erreur vide.** Quand la
  connexion tombe avant que la réponse d'une étape ait commencé, l'étape est redemandée (deux fois au plus, après 1 puis
  3 secondes) ; si elle échoue encore, l'erreur dit que la connexion a été coupée, que ce qui a été appliqué le reste,
  et qu'il suffit de redemander — et non plus « ReadError: » seul —, et nomme ce qui se trouve sous le « Connection
  error. » du SDK ; l'échec est aussi dans le journal du serveur (tentatives, taille de la conversation). Une coupure vue seulement à la fermeture du flux (un `SSLWantReadError`
  sous le `ReadError` de httpcore, que httpx n'enveloppe pas à cet endroit) est aussi redemandée, et une réponse arrivée
  en entier est gardée. Sans l'outil API,
  un développeur voit quand même les points d'accès des connecteurs API dans la liste des connecteurs, pour construire
  dessus.
- **L'assistant filtre un point d'accès API sur n'importe laquelle de ses colonnes.** Un filtre sur un des paramètres
  du point d'accès part au serveur comme avant ; un filtre sur une autre colonne (une date de commande sur une liste JDE)
  s'applique aux lignes que le point d'accès a renvoyées — 1 000 au plus —, le résultat le disant et prévenant quand le
  point d'accès a renvoyé son maximum. Il était refusé.
- **Appliquer une carte de l'assistant ne coupe plus la conversation qui l'a proposée.** La carte recharge la
  configuration, ce qui construisait un nouvel assistant et fermait la connexion de l'ancien sous le tour encore en cours
  (« Cannot send a request, as the client has been closed »). Le tour en cours continue maintenant avec le nouvel
  assistant — sa connexion, ses outils sur la configuration rechargée — et l'ancienne connexion est fermée à la fin de
  ce tour.
- **Le format de date d'un serveur API.** Une variable d'un point d'accès peut être une date (« Date » dans l'éditeur
  du point d'accès) et un connecteur API dit comment son serveur lit une date (« Format de date » dans Connexion :
  MM/dd/yyyy, dd.MM.yyyy…) : une date ISO donnée à cette variable (2026-12-04 — ce que donnent l'assistant et les champs
  date de Liberty) est envoyée dans ce format, toute autre valeur telle quelle. JD Edwards refusait les dates de
  commande de l'assistant (« Date - Order/Transaction is invalid »).
- **L'assistant modifie ce qui existe au lieu d'envoyer l'utilisateur dans un éditeur.** Deux outils de construction,
  chacun proposé en carte : `change_screen` modifie une partie d'un écran (le point d'accès par lequel il ajoute,
  modifie ou supprime, des colonnes réglées, ajoutées ou retirées par leur nom ; son formulaire, ses actions et ses
  autres colonnes conservés) et `change_endpoint` renomme les variables d'un point d'accès — chaque `{{ANCIEN}}` de son
  chemin, de son corps et de ses en-têtes avec elle ; deux renommées pareil sont fusionnées. Un écran donne à chaque
  variable la valeur de la colonne du même nom : un point d'accès construit sur un autre formulaire (ALKY du W4210A de
  JD Edwards pour l'AN8 de la liste) est relié à l'écran en deux cartes. Appliqué par les enregistrements validés des
  éditeurs.


## 7.0.108 — 2026-12-02

- **Sécurité — un superutilisateur approuve les étapes de tâche qui atteignent le serveur.** Qui modifie les tâches
  (`nomaflow:edit`) peut toujours enregistrer une tâche comportant une étape `python` (une fonction exécutée dans le
  processus du serveur) ou un `file_load` lisant un `path` / `watch_dir` du serveur hors de la zone de travail des
  tâches (`[jobs] files_dir`) ; la tâche est alors *En attente d'approbation* et ne s'exécute pas — ni à la main,
  ni depuis un menu, l'assistant ou MCP (`job_run`), une autre tâche (`call_job`), comme tâche d'installation d'une
  application, ni sur planification (le déclenchement est enregistré comme une exécution annulée qui dit pourquoi ;
  aucune alerte de déclenchement manqué ou de retard pour elle). Un superutilisateur voit les étapes à approuver —
  leur fonction et leurs arguments, leurs dossiers — et les approuve ; l'approbation porte sur une empreinte de ces
  étapes exactement (type et définition complète, `enabled` exclu) : modifier l'une d'elles demande une nouvelle
  approbation, modifier les autres étapes de la tâche non. Une tâche enregistrée par un superutilisateur est
  approuvée d'emblée ; les tâches livrées par une application (telles que dans la dernière livraison, `.bundled`) et
  les tâches intégrées du framework valent approuvées tant que ces étapes ne sont pas modifiées. Les approbations sont
  dans `ly2_job_approval` sur la base nomaflow, jamais dans `jobs.toml` ; les tâches en place au premier démarrage de
  cette version sont tenues pour approuvées. `GET /admin/jobs/approvals`, `POST /admin/jobs/{id}/approve`
  (superutilisateur, lié à l'empreinte affichée) ; la liste, l'éditeur et la page de tâche de l'utilisateur disent
  l'état (`approval`, `awaiting_approval`), une exécution refusée répond 409 en nommant les étapes ; les
  superutilisateurs reçoivent une notification du portail quand une tâche passe en attente. Page Tâches : une
  étiquette *En attente d'approbation* (liste, éditeur, planification), un filtre d'état, Exécuter désactivé avec la
  raison, *Approuver* pour un superutilisateur dans une fenêtre de confirmation listant les étapes
  (liberty.jobs.approval, services/jobApproval.ts).
- **Sécurité — une étape python n'exécute qu'une fonction d'application.** Son `callable` doit être un module des
  plugins des applications ou l'une des fonctions de tâche du framework (`liberty.kept:j_keep`, celles des tâches
  intégrées, le rafraîchissement du dictionnaire, la purge des versions, les exemples de bascule) — jamais la
  bibliothèque standard (`os:system`, `subprocess`, `shutil`, `builtins`, `importlib`…) ni un paquet installé. Refusé
  à l'enregistrement d'une tâche (une tâche laissée telle quelle sur disque n'est pas revérifiée) et à l'exécution de
  l'étape (liberty.jobs.allowed).
- **Sécurité — `${VAR}` n'est plus envoyé résolu.** `GET /admin/config/jobs/parsed`, `GET
  /admin/jobs/{id}/definition`, la liste des tâches et la page de tâche de l'utilisateur donnent les tâches telles
  que le fichier les écrit : une référence `${VAR}` (une description, un argument d'étape) n'est plus remplie depuis
  l'environnement du serveur (un `${LIBERTY_MASTER_KEY}` affichait la clé). L'éditeur la renvoie telle qu'écrite ; le
  moteur la résout à l'exécution.
- **Sécurité — les surcharges d'exécution pour qui modifie les tâches.** `POST /admin/jobs/{id}/run` n'accepte des
  arguments, des activations d'étape, un niveau de journal, des paramètres non déclarés ou un chemin de fichier que
  d'un superutilisateur ou d'un détenteur de `nomaflow:edit` ; qui ne détient que `job:<id>` l'exécute selon les
  règles de la route utilisateur (les paramètres déclarés dans leurs choix, un fichier seulement depuis les dépôts de
  la tâche) — tout le reste est refusé (403).
- **Sécurité — ce que le serveur remet à une fonction d'application n'est jamais celui de l'appelant.** Les noms du
  framework (`connectors`, `ctx`, `settings`, `changesets`, `instance`, `uploads`, `app_state`, et le `connector`
  propre à un point d'accès) donnés par un appelant — `/api/plugins/run`, `/upload`, `/file`, le `call_plugin` d'un
  écran, un point d'accès servi par une fonction, un outil de l'assistant, les arguments d'une étape de tâche — sont
  refusés (400, quelle que soit la casse), que l'exécution les remette ou non : `params.uploads` faisait passer
  n'importe quel fichier du serveur pour un fichier envoyé (nomafile le copiait dans le dossier de l'appelant). Un
  paramètre qui ne fait que porter le nom et dit une valeur simple (`instance: str`, une instance JD Edwards) reste à
  l'appelant, et l'objet de l'installation ne lui est plus remis (liberty.plugins.invoke.build_kwargs).
- **Sécurité — une fonction dirigée vers un autre connecteur demande le droit sur ce connecteur.** Un appelant qui donne
  à une fonction un autre connecteur que le sien (`connector`, `…_connector`, ou tout paramètre dont la valeur par
  défaut est un connecteur) doit détenir une requête ou un point d'accès de celui-ci (par son nom, un motif ou un droit
  de menu) ; un superutilisateur peut tout (`Principal.may_use_connector` ; les routes de `/api/plugins` et les outils
  d'application de l'assistant).
- **Sécurité — `/api/plugins/file` n'envoie un fichier que si la réponse en nomme un hors de l'installation.** Un `path`
  absolu avec son `filename` (un chemin relatif était lu depuis le dossier du serveur : `config/app.toml`,
  `liberty.db` ; un `{path}` seul est un endroit propre à la fonction), liens suivis, un fichier ordinaire, jamais sous
  la configuration (le dossier d'`app.toml`, ceux des fichiers des connecteurs et des comptes, `LIBERTY_APPS_DIR`, les
  plugins), le dossier d'où le serveur est lancé, le code du framework, `/proc` `/sys` `/dev` — sauf dans le dossier
  temporaire (`servable_file`).
- **Sécurité — les tests d'application n'appellent que les points d'accès permis au testeur.** `/admin/tests/try`,
  `/starter` et l'exécution d'une suite demandent `api:<connecteur>:<point d'accès>` pour chaque appel qu'ils feraient
  (demandé avant de chercher le connecteur) ; `tests:run` lance les tests, il ne donne pas leurs points d'accès.
- **Sécurité — une notification d'action est déclenchée par qui peut lire un écran qui l'envoie.** `POST
  /api/notify/fire` demande un écran dont les actions envoient cette règle (une étape d'enchaînement, une action
  partagée comprise) et que l'appelant peut lire ; un superutilisateur peut tout.
- **Un connecteur API peut ne jamais agir au nom de certains utilisateurs.** À côté de l'en-tête de l'utilisateur
  agissant (connecteur API → Authentification → Utilisateur agissant) : *Jamais nommés : ces rôles*
  (`acting_user_skip_roles`, les rôles Liberty choisis dans Accès, ou saisis) et *Superutilisateurs*
  (`acting_user_skip_superusers`). Les appels de leurs titulaires ne portent pas l'en-tête — le compte du connecteur
  agit — sur chaque point d'accès, y compris un point d'accès marqué `acting_user = true` : l'exclusion l'emporte, pour
  un serveur qui refuse d'agir au nom d'un administrateur (NomaUBL refuse un compte dont le rôle a Paramètres). Les
  autres utilisateurs sont nommés comme avant ; un appel pour personne (une tâche) est inchangé.
  `APIConnector.never_acts_for(roles, is_superuser=…)` donne la même réponse au code d'une application (une tâche qui
  tient les comptes du serveur à jour).
- **Un développeur construit les applications sans être superutilisateur.** Une nouvelle permission,
  `liberty:develop` (Accès → un rôle → Autres accès → *Liberty Next*), ouvre l'espace Liberty Next sans *Administrer* :
  Vue d'ensemble (en lecture), Studio, Nouvelle application (sa base et son pool compris), Interfaces, l'assistant de
  création d'écran et les outils de génération de l'assistant, Connecteurs (requêtes, points d'accès, les tests SQL et
  API, les schémas des pools), Dictionnaire, Écrans, Menus, Actions, Tests (comme `tests:edit`), règles de
  Notifications, matériel IA, Tableaux de bord, Graphiques, modèles de l'Explorer, Modèles de rapport, Intégrité,
  Paquet (construit), Paquets de changements, Versions, la référence développeur, les notes de version, la
  documentation de l'API — et Exploiter en lecture : Résultats des tests, Supervision (la vue en direct, le journal du
  serveur consulté), Bases de données (la liste et les chiffres), Tâches (les modifier reste `nomaflow:edit`, avec
  l'approbation par un superutilisateur des étapes qui atteignent le serveur). Elle n'est donnée que nommément : le `*`
  d'un rôle ne fait pas un développeur. Restent à un superutilisateur : Paramètres de l'application, Pools, Accès,
  Thème, installer ou retirer une application, la sauvegarde ou la suppression d'une base, un niveau de journal changé
  ou le journal exporté, une purge de rétention, l'usage de l'IA, un paquet importé ou un paquet de changements
  appliqué (et ses étapes après application), la promotion vers une autre instance, l'approbation des tâches. Chaque
  route qui était d'un superutilisateur est classée, et une nouvelle doit l'être (`tests/test_developer_access.py` : la
  table des routes, 131 à un développeur, 36 à un superutilisateur) ; la référence développeur indique
  `liberty:develop` sur les routes du développeur. Ce qu'un développeur voit ne porte jamais les secrets du serveur :
  les pools sans leurs mots de passe (ni celui d'une URL), le secret `${VAR}` d'un connecteur d'API sous sa référence,
  l'historique d'app.toml / du fichier des pools / d'auth / du thème / des rôles ni listé, ni lu, ni restauré (un
  connectors.toml qui porte les pools n'est restauré que si la version les laisse tels quels) ; et sa modification ne
  peut pas apporter une nouvelle référence `${VAR}` — la configuration est lue avec elles résolues, une nouvelle
  mettrait l'environnement du serveur (son secret de signature, sa clé maîtresse) là où il la relit : un
  superutilisateur les écrit (`liberty.auth.dependencies.require_developer`, `Developer` ; `Principal.is_developer` ;
  côté interface `services/permissions.canDevelop`, `services/libertyMenu.libertyMenuFor`).
- **Sécurité — les pools de Liberty lui-même sont à un superutilisateur.** Les pools qui portent les magasins du
  framework — les comptes et les rôles, les exécutions et les approbations nomaflow, les paquets de changements, les
  vues enregistrées, la boîte de réception, les réponses gardées, l'usage de l'IA, les plans de bascule, les accès
  OAuth (`pool` de `[auth]` / `[jobs]` / `[changesets]` / `[notify]` et chaque magasin trouvé sur l'installation en
  marche : `liberty.protected.protected_pools`) — ne sont jamais atteints par qui n'est pas superutilisateur : le test
  SQL, la structure d'une table (plan, application, lecture, chargement), une interface (sa source ou sa cible :
  aperçu, colonnes, exécution, enregistrement), les schémas et tables d'un pool, l'analyse du dictionnaire, une entité
  ou un préréglage de l'Explorer, les colonnes d'un rapport, l'assistant de création d'écran et les outils de
  génération de l'assistant les refusent (403), et la page Interfaces ne les liste pas ; un connecteur sur l'un d'eux
  (ses requêtes, ses tables) n'est ni ajouté, ni modifié, ni déplacé vers lui ou ailleurs, ni retiré ; Nouvelle
  application ne s'y crée pas. Le test SQL d'un développeur reste en lecture et écriture sur les pools métier. Chaque
  écriture sous `/admin` par qui n'est pas superutilisateur est vérifiée une fois faite (`ProtectedConfigMiddleware`) :
  un connecteur, une interface ou une entité de l'Explorer (une table lue telle quelle) sur ces pools changé, un pool existant modifié ou retiré, un secret envoyé ailleurs —
  quelle que soit la route qui l'a écrit, chaque fichier de configuration est remis tel qu'il était, le runtime
  reconstruit, et la réponse est un 403. Une étape de tâche qui lit ou écrit l'un d'eux (`sql_query`, `sql_copy`,
  `file_load`, `file_export`, `interface`, `ldap_sync`) demande l'approbation d'un superutilisateur, comme une étape
  `python` (`needs_approval(…, protected=…)`) : un titulaire de `nomaflow:edit` ne peut pas écrire `ly2_user` depuis
  une tâche.
- **Sécurité — un secret ne suit jamais son serveur ailleurs.** Quand qui n'est pas superutilisateur dirige un
  connecteur d'API vers un autre endroit — son `base_url`, son point d'obtention du jeton, un chemin de point d'accès
  absolu, son `server`, celui d'un environnement (`targets`) — les secrets qu'il n'a pas saisis à nouveau sont
  retirés (valeurs `ENC:`, références `${VAR}`, mots de passe, jetons, clés de signature) : il saisit ceux de ce
  serveur ; l'enregistrement dit lesquels (`dropped_secrets`, affiché dans l'éditeur des connecteurs). Un nouveau
  connecteur ou un nouveau pool (Nouvelle application, le test d'un pool) ne prend pas un secret déjà écrit pour un
  autre serveur ; celui d'un pool aux mêmes hôte, port et base reste. Les pools ne sont jamais écrits par
  l'enregistrement des connecteurs d'un développeur (`pools` dedans : 403) — la page Pools est à un superutilisateur
  (`liberty.secrets_guard`).
- **Sécurité — pas de nouveau `${VAR}` non plus pour qui modifie les tâches ou les tests.** La vérification des
  écritures d'un développeur s'applique aux tâches enregistrées par un titulaire de `nomaflow:edit` (et à chaque
  écriture sous nomaflow) et aux suites d'un titulaire de `tests:edit` : une référence à l'environnement du serveur qui
  n'est pas déjà écrite au même endroit est refusée (403), sauf écrite par un superutilisateur.

## 7.0.107 — 2026-12-02

- **Retour sur toute page ouverte depuis une autre.** Une page atteinte depuis une carte de tableau de bord, une ligne,
  un lien ou un bouton affiche *Retour* (il y ramène et ferme l'onglet ouvert), plus seulement celles dont la source
  disait d'où elle venait ; une page ouverte depuis le menu, la barre d'onglets ou une adresse saisie n'en a pas
  (services/opener.ts). Les cartes des applications installées de la Vue d'ensemble ont un lien *À propos* à côté de
  *Studio* (la page de l'application, qui tient maintenant sur un écran) ; les boutons d'une petite carte restent
  petits, une bande de cartes compactes garde sa hauteur ; dans une lecture, *Demander à l'assistant* porte la marque
  de l'assistant.

- **Liberty → Vue d'ensemble : les applications disponibles, chacune avec sa page.** Sous les applications installées,
  une carte par application de la livraison non installée ici — son image, son nom, *Prête à installer* ou *Hors de
  votre licence*, une ligne sur ce à quoi elle sert et sa taille (*12 écrans · 3 tâches*) ; un clic ouvre sa page
  (`/liberty/applications/<app>`, Retour ramène à la Vue d'ensemble) : ses images (← →), ce qu'elle fait, ce qu'elle
  apporte, ce qu'il lui faut (la version de Liberty et la licence vérifiées), ce que fait son installation, ses chiffres —
  écrans, pages, entrées de menu, tableaux de bord, modèles de l'Explorateur, tâches, rôles prédéfinis, procédures de
  l'assistant — comptés depuis la livraison, jamais saisis. *Installer* lance l'ajout qu'avait la Vue d'ensemble (ce
  qu'elle apporte demandé d'abord, la tâche suivie dans sa fenêtre) ; hors de la licence, un *Demander à Nomana*
  inactif. Une application installée a la même page (le « … » de sa carte → *À propos de l'application*) : *L'ouvrir*
  (le Studio) et *Retirer…*, le même retrait ; celle de Liberty (nomaflow) ne se retire pas, et le dit. Une application
  dit ce qu'elle est dans `plugins/<app>/catalog/catalog.toml` (accroche, description, points, besoins, le Liberty qu'il
  lui faut, images avec leur légende ; les autres langues sous `l.<langue>`, comme `environment.toml`), ses images à
  côté — `liberty.app_catalog` ; une application sans catalogue s'affiche quand même, avec une couverture dessinée aux
  couleurs du thème. `GET /admin/applications` donne à chaque ligne son `state`, son `catalog` (accroche, couverture)
  et ses `figures` ; `GET /admin/applications/{app}/catalog` la page, dans la langue de la requête ; `GET
  /admin/applications/{app}/catalog/pictures/{file}` une image que le catalogue liste — png, jpg, webp, de son dossier
  seulement (superutilisateur). La page des notes de version s'ouvre de là sur celles des applications.

- **Les boutons propres d'un tableau de bord, dans sa barre.** Un tableau de bord peut porter des `actions`
  (`[[dashboards.<app>.<id>.actions]]`) : les actions des écrans — une confirmation, une fonction d'extension, un
  message, une tâche suivie dans sa fenêtre — placées avant les exports et exécutées sans ligne (un *Recalculer* qui
  fait recompter ses chiffres à la source) ; chaque carte est relue ensuite. Seuls les boutons que le lecteur peut
  exécuter lui sont envoyés, dans sa langue ; modifiés dans l'éditeur du tableau de bord (*Boutons de sa barre*).

- **Les vues d'un écran comme façons de lire la liste.** Une vue partagée peut fixer des paramètres de la lecture de
  l'écran (`params = { WHOLE_INVOICES = "true" }` à côté de son regroupement, de ses colonnes et de son tri) : la
  choisir relit la liste avec eux — seulement quand une valeur change — et un paramètre fixé par une vue n'est plus
  proposé en saisie. Une vue est nommée par langue (`l`, son nom restant son identité). Un écran peut proposer ses vues
  en boutons à gauche de la barre de la grille, un clic chacune (`views_switch = true`, *Vues* du concepteur d'écran ;
  le menu Vues reste) — *Événements / Par facture*, *Étapes / À plat*.

- **Demander à l'assistant à propos d'une ligne.** Une action d'écran peut interroger l'assistant
  (`type = "ask_assistant"`) : une entrée du menu de ligne comme *Demander à l'assistant* ouvre la conversation et
  envoie une question remplie à partir de la ligne comme un message (`question = "Aide-moi à comprendre cette erreur :
  règle {RULE}, message {MESSAGE}, document {DOC} {DCT}"`, `{INPUT.x}`, la réponse d'une étape précédente, `#POOL#` ;
  par langue dans `question_l`), dans une nouvelle conversation — celle en cours reste dans l'historique — avec le
  contexte de la page comme toute question ; `send = false` la place dans la zone de saisie pour que l'utilisateur la
  complète. La chaîne s'arrête là. Proposée seulement à qui peut converser (`ai:chat`) sur une installation dont
  l'assistant est actif (et a sa clé) — barre d'outils, menu de ligne, plusieurs lignes, boutons d'un onglet de
  formulaire (désormais filtrés aussi selon les permissions, comme la barre d'outils) et carte de tableau de bord ;
  l'exécution d'une action d'écran par l'assistant lui-même (`screen_action`, MCP) la passe, comme réservée au
  navigateur. Pages des applications : `sdk.askAssistant(question, { send })` (contrat des pages, version 23). Une
  exécution nomaflow en échec propose *Demander à l'assistant* à côté de son état, et chaque étape en échec un petit
  bouton à elle : la conversation s'ouvre sur la raison de l'échec de cette étape (sinon de l'exécution), avec la
  tâche, l'exécution, son démarrage, son environnement et la ligne parlante de l'erreur — pour qui peut converser.

- **La réponse la plus grosse d'un point d'accès d'API.** Un point d'accès peut dire la plus grosse réponse qu'il
  accepte (`max_answer_mb`, *Réponse la plus grosse (Mo)* dans l'éditeur du connecteur API, à côté de son délai) :
  au-delà, l'appel échoue en disant sa taille (`ApiResult.too_large`), sans garder le corps — pour une réponse
  transmise entière, comme un fichier qu'une page affiche dans la réponse. Vide : sans limite, comme avant.

- Une case à cocher d'un formulaire ou de la saisie d'une action affiche *Oui* / *Non* à côté, plus *activé* /
  *désactivé* (qui se lisait mal sur une question comme *Dire seulement ce qui serait fait*).

- **Les autres langues se saisissent partout de la même façon.** Les formulaires générés (écrans, actions,
  dictionnaire, menus, Explorateur) n'ont plus d'onglet *Traductions* fait de listes langue / texte : les textes d'un
  enregistrement dans les autres langues forment un seul bloc *Dans les autres langues* sous les textes eux-mêmes,
  dans leur onglet — toutes les langues listées, le texte de la langue de la configuration en grisé dans un champ
  vide — comme le faisaient déjà les éditeurs de menus, de tâches, d'interfaces et de tableaux de bord. Avec plusieurs
  autres langues le bloc est replié au départ, son titre disant combien de textes sont renseignés (*3 sur 8
  renseignés*) ; avec une seule il reste ouvert. Rien ne
  change dans les fichiers (`l`, `description_l`, `message_l`… comme avant).

- **La cloche liste les notifications propres de chaque application à côté de celles de Liberty.** Une seule liste, la
  plus récente en tête : les notifications de Liberty et celles qu'une application garde elle-même (la boîte de
  NomaUBL), chaque ligne marquée de qui elle vient, avec la première ligne de son message, ses repères (la facture
  `doc · dct · kco`) et ce qu'ont fait ses actions (*2 actions exécutées*, *1 action sur 2 en échec* en rouge). Le badge
  compte les non lues de toutes — celles des applications relues toutes les 30 s, chacune dans l'environnement choisi
  pour CETTE application. Un clic marque la notification lue dans son application et ouvre son lien (l'onglet de la
  facture) ; *Tout marquer comme lu* marque celles de Liberty et de chaque application ; ↻ relit ; le pied mène à la
  boîte de Liberty et à celle de chaque application. Une application dont les notifications ne peuvent être lues est
  passée, les autres restent.
- **Sources de notifications** (`[sources.<app>]` dans `notifications.toml`, Liberty Next → Construire → Notifications
  → *Ajouter une source*) : les fonctions de l'application qui listent les notifications de l'utilisateur (`limit`,
  `before`, `lang` → `{items: [{id, subject, body, at, read, link, meta, failed, ran}], unread, next_before}` — chaque
  champ par défaut, un lien gardé seulement quand c'est une route de Liberty), en marquent une lue (`id`) et les
  marquent toutes lues, son libellé par langue et sa boîte. Seule une source dont la licence offre l'application et dont
  l'utilisateur peut appeler la fonction de liste (`plugin:<module>:<fonction>`) est montrée. Routes :
  `GET /api/notifications/sources`, `GET /api/notifications/sources/{app}?limit=&before=`,
  `POST /api/notifications/sources/{app}/read` (`{id}`) et `/read_all`.
- `notifications.toml` est fusionné entité par entité à une mise à jour (`notifications.<règle>` et `sources.<app>`,
  `override` = gardée), au lieu d'être gardé entier une fois présent ; une source suit son application quand elle est
  ajoutée ou retirée.
- Une requête peut nommer son propre environnement (`api.get(chemin, {pool})`, `api.post(chemin, corps, {pool})`),
  au-dessus de celui choisi pour l'application à l'écran.
- **Un écran s'ouvre sur la vue de liste de son application.** `view_from` (concepteur d'écran → Général → *Depuis
  l'application*) : une fonction de l'application donne à la grille sa vue par défaut, comme l'application est
  paramétrée — les colonnes affichées et leur ordre, leurs titres dans la langue du lecteur, largeurs, retour à la
  ligne, alignement, le tri, un plafond de lignes (`{columns: [{name, label, l, hidden, width, wrap, align}], sort:
  {column, dir}, max_rows}`). Elle remplace la vue partagée par défaut ; la vue propre d'un utilisateur l'emporte
  toujours ; les colonnes qu'elle ne nomme pas sont masquées, toujours dans le choix des colonnes. Une fonction en échec
  laisse la vue propre de l'écran, dit discrètement à côté du nombre de lignes.
- **Les actions d'un écran suivent les droits de l'utilisateur dans son application.** `rights_from` donne les droits
  de l'utilisateur (`{rights: [clé, …]}`, gardés une minute par utilisateur et environnement) ; une action qui porte un
  `right`, et ajouter / modifier / supprimer (`add_right`, `edit_right`, `delete_right`), ne sont offerts que s'il est
  accordé — à un superutilisateur aussi — et refusés de même à l'assistant. Des droits illisibles masquent ce qui en
  demande un. `GET /api/screens/{app}/{id}/rights`, et `sdk.rights(écran)` pour une page (contrat des pages version 21).
- **Les formulaires générés des éditeurs parlent français.** Chaque libellé de champ et sa ligne d'aide (pools,
  connecteurs, dictionnaire, menus, écrans, services) a son français à côté de l'anglais dans `liberty/field_labels.py` ;
  `GET /admin/config/schema` répond dans la langue de l'interface. Le texte plus long derrière « plus » reste en anglais.
- Correction : un groupe compté dont plusieurs valeurs sont cochées sur un écran SQL ramène leurs lignes — la grille
  les envoie comme l'une de ces valeurs (`in` : `colonne IN (…)`, chaque valeur liée et typée), là où un `equals` sur
  `a,b` ne ramenait rien ; un écran sur point d'accès le lit de même.
- Correction : le concepteur d'écran enregistre *Un seul enregistrement* (Grille → Vues : `single_record` s'affichait
  sans être écrit).
- Champs qui manquaient aux éditeurs : *Relire toutes les (secondes)* d'un écran (`refresh_seconds`) ; *Délai
  (secondes)* d'un point d'accès ; les actions d'une carte de tableau de bord — les boutons d'une carte chiffre
  (`actions`), le menu des lignes d'une carte liste (`row_actions`), édités avec l'éditeur d'actions du concepteur
  d'écran ; la couleur du thème d'une série de graphique, par son nom (elle suit le thème clair / sombre). Une carte
  lit aussi le point d'accès d'un connecteur API : l'éditeur de carte les propose. Correction : enregistrer une carte
  dans l'éditeur ne gardait ni ses `actions` ni ses `row_actions`.
- Le chiffre d'une page d'application (`sdk.ui.Kpi`) accepte `small` : une carte compacte, comme la carte chiffre
  `compact` d'un tableau de bord (contrat des pages, version 22).
- L'Explorateur de données dans toutes les langues : le libellé et la description d'un modèle, d'une entité, d'une
  analyse ou d'un tableau de bord livré prennent leurs traductions (`l = { fr = "…" }`, `description_l`, comme un écran),
  affichées dans la langue de l'utilisateur — la liste des modèles, les entités du modèle, les analyses et tableaux de
  bord enregistrés, l'export Excel / PDF ; un objet livré porte son nom dans la langue du lecteur tant que personne ne
  l'a modifié (une copie enregistrée par quelqu'un garde son nom ; pas de nouvelle `version` à donner) ; édités dans
  Liberty → Explorateur (le modèle, l'entité, chaque objet livré : *Dans les autres langues*).
- Un seul mot pour une même chose : le `home` d'un connecteur est *Page d'accueil* (*Home page*) dans l'éditeur des
  connecteurs SQL comme dans celui des connecteurs API, avec *Page d'accueil par rôle* ; *Run full now* d'une interface
  est *Tout relire maintenant* (comme le disent ses aides), le résumé d'un écran *un résumé*, le planificateur *n'est pas
  actif* ; un enregistrement de configuration refusé nomme ses champs dans la langue de l'utilisateur
  (`X-Liberty-Lang`).

- **Un connecteur API peut agir au nom de l'utilisateur connecté sur chaque appel.** Nouveau réglage du connecteur
  *Tout appel au nom de l'utilisateur* (`acting_user_all`, connecteur API → Authentification → Utilisateur
  représenté, à côté de l'en-tête) : avec un en-tête d'utilisateur représenté, chaque point d'accès nomme l'utilisateur
  connecté — le serveur applique partout ses droits — et plus seulement ceux marqués *utilisateur représenté*. Un
  point d'accès peut dire non (`acting_user = false`, sa case décochée) : il reste au compte du connecteur (un compte
  tenu à jour par une tâche). Un appel fait pour personne — une tâche planifiée, une vérification du serveur — ne
  porte pas d'en-tête : le compte du connecteur agit. `APIConnector.account_name(username, attributes)` donne le compte
  d'un utilisateur Liberty sur le serveur selon la règle de l'en-tête (l'attribut, sinon son nom Liberty), pour le code
  d'une application.
  Une tâche lancée à la main (*Exécuter*) agit au nom de celui qui l'a lancée, comme avant ; une tâche planifiée, au nom
  du compte du connecteur.
- Un paramètre de tâche qui choisit parmi les bases (`choices_from = "pools:<connecteur>"`) liste aussi les
  environnements d'un connecteur API : son propre pool, puis celui de chaque cible.

## 7.0.106 — 2026-12-02

- **Une interface copie une table en complet ou en delta, et retire ce que la source a supprimé.** *Lignes lues*
  (Liberty Next → Construire → Interfaces) : *Toutes les lignes* comme avant, ou *Les lignes modifiées* — seulement les
  lignes modifiées depuis le début de la dernière exécution réussie de cette interface (son repère, gardé dans
  `ly2_interface_mark` sur le pool du framework), par la colonne qui dit quand une ligne a changé : une date, une date et
  heure, ou une date julienne JD Edwards (CYYJJJ) avec sa colonne heure (HHMMSS — `UPMJ` + `UPMT`), moins un recouvrement
  en minutes. La condition est écrite par le framework avec des paramètres liés uniquement : elle se lit de même sur
  Oracle, SQL Server, Db2, PostgreSQL. Un delta fusionne ou ajoute (jamais ne remplace) ; sa première exécution lit tout ;
  *Exécuter en complet* sur la page, ou `full = true` sur l'étape de job, lit toutes les lignes une fois et pose le repère
  à nouveau ; le résultat dit complet ou delta et depuis quand ; une source API se lit en delta par `{{SINCE}}` dans un
  paramètre (le jour du repère). *Lignes absentes de la source* (une fusion) : **gardées** (par défaut — une source
  purgée, la cible les garde), **supprimées**, ou **marquées supprimées** (`missing = "keep" | "delete" | "flag"` ; la
  marque = une colonne date-heure, `missing_column`, `deleted_at` par défaut, ajoutée quand la cible ne l'a pas, remplie
  du moment où la ligne a disparu et vidée quand elle revient). Les clés lues vont dans une table de travail et les
  lignes dont la clé n'y est pas sont supprimées ou marquées dans la même transaction — rien quand la source n'a donné
  aucune ligne ; un delta les vérifie à ses passages complets seulement (le premier, *Tout relire maintenant*, une étape
  de job marquée complète). Une table source peut se lire par un lien de base de données
  (`#DBLINK.<CLÉ>#` après son nom, les `dblinks` du pool source, choisi à côté de la table), et `{{TODAY}}`,
  `{{TODAY-n}}`, `{{SINCE}}` dans une condition ou une requête sont des paramètres liés. `interfaces.toml` est fusionné
  interface par interface à la mise à jour d'une application (`override = true` : *Conservée aux mises à jour*), comme les
  écrans.
- **Interfaces : l'application d'abord, une recherche, les colonnes cochées.** La page liste les interfaces d'une
  application (choisie comme dans le Studio) avec une case *Trouver une interface…*, chaque ligne disant source → cible
  et comment elle écrit ; une nouvelle interface est créée dans l'application listée. Les colonnes d'une table source
  sont une étape à part dans le flux (SOURCE → **COLONNES** → TRANSFORMATION → CIBLE) : deux listes, les colonnes de la
  table non lues et celles lues, lues dans la base avec leur libellé du dictionnaire (sur un connecteur JD Edwards : la
  colonne sans son préfixe, `ABALPH` → *Alpha Name*) ; un clic en fait passer une de l'autre côté, Toutes / Aucune par
  table, celles d'une table jointe sous son propre titre, une recherche, et *Une expression* pour le rare
  `t.ABAN8 AS PARTY` ; aucune lue = toutes les colonnes. `GET /admin/interfaces/columns` donne le `label` de chaque colonne (`app` = l'application de l'interface).
- **La source d'une interface peut être un point d'accès d'API.** Son type *Un point d'accès d'API* (Liberty Next →
  Construire → Interfaces) lit un point d'accès qui donne des lignes (`rows_field`, son `row_map` appliqué, comme un écran
  le lit) avec les paramètres saisis dans le studio — `{{TODAY}}` / `{{TODAY-7}}` dans une valeur est le jour de
  l'exécution —, toutes les pages quand son serveur pagine (`page_param` + `limit_param`), jusqu'à 100 000 lignes par
  exécution (le résultat dit quand elle s'y est arrêtée). *Un appel pour chaque ligne d'une requête* (un SELECT sur un
  pool) lie les paramètres du point d'accès par nom de colonne et ajoute les colonnes de la ligne aux lignes que l'appel
  renvoie : les lignes, la TVA et le cycle de vie d'une facture portent ses clés. Le reste est celui d'une interface —
  correspondance, ajout / remplacement / fusion / recréation, une transaction, l'aperçu (les premières lignes des
  premiers appels), l'étape de job ; le résultat compte les appels. Les données qu'un client n'expose que par une API
  sont copiées dans des tables sans code.
- **Une page ouverte depuis une ligne de grille parcourt les lignes.** La barre au-dessus dit où elle en est
  (« 3 / 50 », dans l'ordre de la grille — ses filtres et son tri, toutes les pages) avec précédent / suivant, et les
  flèches du clavier aussi (pas pendant une saisie) : une facture ouverte depuis la liste passe à la suivante sans y
  revenir. Tout écran dont la ligne ouvre une page ou un autre écran sur place en profite.
- Une table dans la fenêtre d'un enregistrement montre ce que dit sa lecture à côté de ses lignes (le `message_field`
  d'un point d'accès : « aucune ligne conservée pour cette exécution »), comme un écran au-dessus de sa grille.
- **La page d'un écran pour certaines lignes seulement.** `row_click_route_when` (le concepteur d'écran, sous *Route de
  page* : *The page only when*, les formulaires générés étant en anglais) : la page s'ouvre pour une ligne où les règles tiennent ; toute autre ligne ouvre l'enregistrement
  de l'écran — un événement qui nomme sa facture l'ouvre, un autre qui n'en nomme aucune son détail. Les lignes d'une
  liste de tableau de bord peuvent chacune mener à leur propre endroit : `open_column`, une colonne de la ligne qui
  porte sa route, au-dessus du `open` de la carte (l'éditeur de widget : *Ou chaque ligne ouvre la route de la
  colonne*).
- **Des fichiers vers et depuis les fonctions d'une application (contrat des pages version 20).**
  `POST /api/plugins/upload` remet à une fonction les fichiers qu'une page envoie (plusieurs, un dossier avec ses
  sous-dossiers, chacun avec son chemin dans celui-ci) : écrits d'abord dans un dossier temporaire — au plus
  `[app] upload_max_mb` chacun (1024 par défaut, App → Affichage) —, donnés à la fonction en `uploads` (nom, chemin dans
  le dossier envoyé, emplacement sur le disque, taille, type), le dossier temporaire supprimé après l'appel ; un chemin
  qui tente de sortir de son dossier est refusé. `POST /api/plugins/file` renvoie le fichier qu'une fonction désigne
  (`path`, `filename`, `media_type`, `delete_after` pour un zip qu'elle a fait), à voir dans la page ou à télécharger,
  envoyé de sorte qu'un navigateur ne l'exécute jamais. Les deux passent par le même contrôle que `/api/plugins/run`
  (`plugin:<fonction>`, la licence, la liste autorisée). Pour les pages : `sdk.upload(fn, fichiers, params,
  onProgress, signal)` (la progression des octets envoyés, arrêtée par un `AbortSignal`), `sdk.fetchFile` /
  `sdk.downloadFile`, `sdk.fileKind` / `sdk.sizeText`, et trois composants partagés — `ui.DropZone` (déposer des
  fichiers ou des dossiers sur toute une partie de page, signalé par un contour pendant le survol), `ui.pickFiles` (le
  sélecteur, fichiers ou dossier) et `ui.FileViewer` (un PDF dessiné, une image, un texte — XML, JSON, CSV, un journal,
  du code — dans l'éditeur en lecture seule, XML et JSON mis en forme par défaut, « Tel quel » à un clic ; le reste dit
  qu'il n'a pas d'aperçu). Avec un jeton d'API, un autre système dépose un fichier de la même façon
  (`curl -H "Authorization: Bearer …" -F callable=… -F files=@facture.xml`).
- Les fonctions d'une application peuvent prévenir quelqu'un (`instance.notify` : le portail, un e-mail avec des
  fichiers joints, comme les règles de notification) et lister qui peut l'être (`instance.people()` : les utilisateurs
  actifs avec leurs rôles et s'ils ont un e-mail, et les rôles).
- Les icônes des menus gagnent `download`, `eye`, `folderplus`, `folderup`, `messagesquare`, `harddrive` et `send`.
- Une carte de tableau de bord ne propose que les boutons que son lecteur peut exécuter ; les fonctions d'une étape
  `follow` comptent parmi les permissions dont une action a besoin.
- **Une carte de tableau de bord agit sur ce qu'elle compte.** Une carte chiffre prend des `actions` et une liste des
  `row_actions` : les actions des écrans (une confirmation, une fonction de plugin, une notification…) en boutons sous
  le chiffre ou sur chaque ligne, exécutées avec la ligne de la carte comme contexte — `{COUNT}` dans un libellé
  (« Tout renvoyer ({COUNT}) »), `source = "PID"` dans un paramètre, `visible_when` sur cette ligne ; la carte est relue
  ensuite. Une nouvelle étape d'action, **`follow`**, suit une tâche longue lancée par une étape précédente : une
  fenêtre avec une barre, ce qui est traité / réussi / en échec et la ligne que dit sa fonction d'état, relue toutes
  les quelques secondes jusqu'à la fin de la tâche ; **Annuler** (avec `cancel_callable`, après confirmation) lui
  demande de s'arrêter ; **Continuer en arrière-plan** ferme la fenêtre — la tâche reste suivie, sa carte la montre et
  rouvre la fenêtre, et une notification dit quand elle se termine. Utilisable depuis toute action (la barre d'outils
  ou le menu de ligne d'un écran aussi).
- L'argument d'une fonction de plugin donné sous une autre casse lui parvient (`WHICH` pour `which` : l'éditeur
  d'actions écrit le nom d'un paramètre en majuscules), quand ce nom exact n'est pas déclaré.
- Les cartes à cocher (`TickCards` : les statuts d'une tâche, ses contrôles…) se lisent aussi calmement que les pages
  d'un rôle : une carte cochée le dit par sa case, son cadre n'est plus qu'une nuance plus clair au lieu d'être rempli de bleu.
- **Un jeton pour un autre système qui appelle `/api`.** Un utilisateur qui détient la nouvelle permission
  `token:api` (Accès → un rôle → API, première ligne) crée, dans l'onglet Jetons d'accès de son profil, un jeton *pour
  un autre système* — une interface, un script, le serveur d'un partenaire — envoyé en `Authorization: Bearer …`
  (`POST /auth/tokens` avec `use = api` ; la durée la plus longue est `[auth] api_token_max_days`, 366 par défaut). Il
  n'est accepté que sur les routes `/api/…` — jamais l'administration, `/auth` ou l'assistant — et agit comme le compte
  tel qu'il est à chaque appel : les permissions de ses rôles et son périmètre de données, **jamais en
  super-utilisateur**. Il prend fin à son expiration, quand le compte est désactivé ou perd `token:api`, et quand son
  mot de passe change. Séparé du jeton Claude (MCP) : chacun est refusé là où va l'autre.
- Une action qui ne fait qu'ouvrir une page ou un écran (`open_url`, `navigate`) n'affiche plus « <action> · Terminé »
  au retour sur l'écran.
- **Un concepteur de documents pour les pages des applications (contrat des pages version 19).** `sdk.PdfView`
  dessine un PDF page par page (pdf.js, chargé la première fois qu'une page en dessine un) et pose dessus les zones
  qu'un serveur dit avoir dessinées, cliquées pour en choisir une, la page à la largeur de son cadre ; `ui.DocDesigner`
  est le cadre d'un concepteur — les réglages du document entier dans un bandeau, ses sections dans l'ordre
  d'impression (glissées, ajoutées depuis une palette, retirées), l'aperçu au milieu, les réglages de la section choisie
  à côté ; `ui.BlockTree` la structure d'éléments imbriqués. `sdk.parseRegions` lit les zones d'un serveur (le
  X-Pdf-Regions de NomaUBL). L'appel d'un connecteur API garde désormais les en-têtes de la réponse (`ApiResult.headers`).

- **La référence de l'API depuis le menu Liberty.** Document ouvre la référence de l'API HTTP dans un nouvel onglet :
  pour essayer une route (`/docs`) ou pour la lire (`/redoc`) — ce qu'appelle un programme extérieur.
- **Le choix de l'application en montre davantage.** Il s'ouvre jusqu'à 640 pixels de haut (si la fenêtre le permet),
  toutes les applications d'un coup d'œil ; la liste déroulante partagée prend `panelHeight` pour une liste longue et
  souvent utilisée.

- **Une vue d'édition ou de lecture n'ouvre plus rien d'elle-même.** Un écran présenté en vue d'édition ou de lecture
  ouvrait son premier enregistrement à l'arrivée. Il s'ouvre désormais sans enregistrement choisi (« Choisissez un
  enregistrement, ou ajoutez-en un. » / « Choisissez un enregistrement pour le lire. ») jusqu'à ce que l'utilisateur
  en choisisse un.

- **La page Planning ne dit plus « désactivées » des planifications actives.** Quand le planificateur ne tourne pas
  sur le serveur, les planifications actives n'ont pas de prochaine exécution. Elles sont désormais listées à part
  (« Actives, sans prochaine exécution »), avec un seul message indiquant que le planificateur ne tourne pas, au lieu
  d'être marquées désactivées parmi les planifications coupées. Les listes sont triées sur le nom de la tâche.

- **Une étape écartée d'une exécution volontairement apparaît « Ignorée ».** Une étape non cochée dans *Exécuter avec
  paramètres*, ou coupée pour cette installation, apparaissait « Annulée » avec « skipped: disabled » comme erreur.
  Elle porte désormais une étiquette neutre *Ignorée*, sans texte d'erreur. Ce que l'exécution enregistre ne change pas.

- **L'éditeur de tâche montre les valeurs par défaut de la reprise.** Une tâche qui ne dit que `attempts = 2`
  affichait un délai et des secondes de base vides. Ils affichent désormais *fixed* et *60*, ce que le serveur
  applique, sans être écrits dans la tâche tant qu'on ne les change pas.

- **Un écran SQL ne propose plus `LIBERTY_POOL` en saisie.** Le serveur le remplit avec l'environnement choisi. Comme
  `LIBERTY_LANG`, il n'apparaît plus comme un champ « (null si vide) ».

- **Un écran SQL a pour titre son libellé.** Comme pour un écran qui lit un point d'accès, le titre est le libellé de
  l'écran (dans la langue du lecteur). La description s'affiche dessous seulement quand elle diffère du libellé, et le
  nom technique de la requête n'y apparaît plus. Fini « Users Management / Users Management ».

- **Ouvrir un rôle ne le marque plus comme modifié.** Dans Accès → Rôles, un rôle enregistré sous une forme plus
  ancienne affichait « modifications non enregistrées » (et l'onglet son point) dès son ouverture. Il est désormais
  comparé au rôle tel que l'éditeur l'écrit : seule une vraie modification le marque.

- **L'onglet d'un écran nomme son application.** L'onglet affichait l'identifiant de l'application (`nomasx1`). Comme
  celui d'une page, il affiche désormais le nom que lui donne son menu (`NomaSX1`).

- **Un lien qui donne des valeurs exécute son écran.** Un écran ouvert par un lien qui fixe ses filtres ou ses
  paramètres (les « lignes en conflit » de la page SoD) affiche désormais ses lignes tout de suite, même quand l'écran
  attend *Exécuter* (`auto_load = false`). Ouvert sans valeurs, un tel écran attend toujours *Exécuter*.

- **Une fonction d'application peut prendre un argument typé `Any`.** Une page envoyant une liste de lignes à une
  fonction dont le paramètre est annoté `Any` était refusée (« typing.Any cannot be used with isinstance() », Python
  3.11+) : la valeur est désormais transmise telle quelle.

- **La liste à cocher d'un écran se lit plus calmement.** Une carte cochée d'un champ liste à cocher (les pages d'un
  rôle, ses fonctions) le dit par sa case ; son cadre n'est plus qu'une nuance plus clair au lieu d'être rempli de bleu.

- **`sdk.CodeEditor` compare deux textes (contrat des pages version 18).** `original={texte}` les montre côte à côte,
  l'original à gauche et la valeur à droite, les différences marquées (lecture seule) — la vue de comparaison de Monaco,
  comme les versions de configuration de Liberty.

- **`sdk.CodeEditor` donne son curseur (contrat des pages version 17).** `caretRef={ref}` remet le curseur de l'éditeur
  sous la forme d'un champ texte : `ui.PlaceholderPicker targetRef={ref}` place un nom à l'endroit du curseur dans une
  requête ou un corps JSON, comme dans une zone de texte.

- **Les pages d'une application lisent leurs textes dans ses `locales` (contrat des pages version 16).**
  `sdk.useTexts(section)` donne à une page la section `[<section>]` du fichier `plugins/<app>/locales/<code>.toml` de
  son application dans la langue choisie, chaque texte absent pris en anglais, et redessine la page quand la langue
  change ou que les textes de l'installation arrivent. Une installation qui ajoute une langue ou reformule un texte dans
  son propre dossier `locales` (sous `[apps.<app>.<section>]`) atteint désormais aussi les pages des applications, sans
  reconstruction.
  Une page s'ouvre une fois les textes de l'installation lus (cinq secondes au plus) : elle ne se dessine jamais d'abord
  sans eux.

- **Un autre environnement choisi, les pages ouvertes de l'application relues.** Une application dont les connecteurs
  couvrent plusieurs environnements (pools) les propose sous le choix de l'application ; en choisir un autre redessine
  désormais les onglets ouverts de cette application — ses écrans, tableaux de bord et ses propres pages — pour que
  chacun lise l'environnement choisi au lieu de garder ce qu'il avait chargé du précédent (une page pouvait sinon
  afficher un fichier d'un environnement et échouer à le lire dans l'autre). Quand l'un de ces onglets porte des
  modifications non enregistrées, le changement demande d'abord, comme le changement de langue. Les pages propres d'une
  application (`/app/<app>/…`), ses plans de bascule et la liste de ses écrans lui appartiennent désormais : un
  changement d'application qui ferme les onglets des autres applications les ferme aussi.

- **Les langues sont ce qu'une installation détient, plus une liste dans le code.** L'interface propose chaque langue
  pour laquelle elle a des textes : celles que le produit livre (un fichier chacune : anglais et français
  aujourd'hui) et celles qu'une installation ajoute — un fichier par langue dans son dossier `locales`, à côté des autres
  fichiers de configuration (`[app] locales_dir` dans app.toml pour un autre endroit), nommé par le code de la
  langue (`es.toml`, `pt-BR.toml`) et de la forme des textes de l'interface. Un fichier peut porter une langue entière
  que le produit ne livre pas (ce qu'il omet retombe sur l'anglais) ou quelques textes d'une langue livrée dits à la
  façon de l'installation. Une application livre ses propres textes de la même manière
  (`plugins/<app>/locales/<code>.toml`, servis sous `apps.<app>`), et l'installation peut aussi les reformuler. Le
  choix de la langue est dessiné depuis cette liste (chaque langue sous son propre nom), gardé par navigateur, et les
  éditeurs des textes d'un enregistrement « dans les autres langues » proposent la même liste. Rien à reconstruire :
  les fichiers sont lus au chargement d'une page (`GET /api/locales`, public comme le thème, la page de connexion
  suit donc). Pas dans cette étape : les textes écrits dans les pages et les fonctions des applications, et les
  documents que le serveur écrit (rapports, e-mails), qui ne connaissent encore que l'anglais et le français.
- **Une liste sur un connecteur API, au niveau de celle du serveur.** Un point d'accès qui répond des lignes dit maintenant ce que son serveur sait faire, et l'écran s'en sert : `total_field` (où la réponse dit combien de lignes le serveur détient — l'écran dit alors « 300 sur 12 480 » au lieu de seulement « tronqué »), `sort_param` / `sort_dir_param` (le tri de la grille est fait par le serveur, sur tout ce qu'il détient, et non sur les lignes reçues ; `sort_asc` / `sort_desc` / `sort_map` pour ses propres mots), `filter_op_suffix` (l'opérateur du filtre — contient, égal, commence par, vide… — envoyé à côté de la valeur à un serveur qui l'accepte ; `filter_ops` pour ses propres mots). Un filtre sur une colonne que le serveur ne filtre pas accepte aussi *vide* / *non vide*, comme sur un écran SQL. Le tout se règle dans l'éditeur du connecteur API (groupe Lignes du point d'accès) ; un point d'accès qui n'en règle aucun se comporte comme avant. Les paramètres que l'écran renseigne lui-même (le tri, l'opérateur de chaque filtre) ne figurent pas parmi ses champs de saisie, et le total du serveur n'est dit que lorsque les lignes affichées sont celles du serveur (pas après un filtre appliqué sur ce qui est revenu).
- **Toutes les lignes d'un serveur qui pagine sont accessibles.** Un point d'accès dit quel paramètre porte la page demandée (`page_param`, avec la limite de lignes comme taille de page et `total_field`) : le pagineur de l'écran montre alors les pages du serveur — « 26–50 sur 48 000 » — et demande chacune, au lieu de s'arrêter aux premières lignes. Le tri et les filtres restent ceux du serveur, sur tout ce qu'il détient ; la recherche et le regroupement de la grille portent sur la page affichée. Se règle dans l'éditeur du connecteur API (Lignes → *Paramètre de page*).
- **Un écran se souvient de ce que son lecteur a choisi.** La période en haut, la date sur laquelle elle porte et les choix à côté sont gardés pour chaque utilisateur et chaque écran (sur le serveur : ils suivent l'utilisateur sur un autre navigateur) et l'écran s'ouvre dessus la fois suivante — une période choisie comme *30 derniers jours* reste les 30 derniers jours ; un écran ouvert depuis un lien garde ce que dit le lien. Et une vue de grille enregistrée garde maintenant tous les choix avec la mise en page : la période, les choix du haut, les filtres, les groupes cochés — appliquer la vue les remet et relit la liste.
- **Des actions sur plusieurs lignes.** Un écran peut porter des `selection_actions` : la grille montre alors une case à cocher sur chaque ligne et, une fois des lignes cochées, un bouton par action avec le nombre de lignes cochées auxquelles elle s'applique ; l'action s'exécute une fois et ses étapes lisent `SELECTION.keys` (les clés des lignes en JSON), `SELECTION.rows` et `SELECTION.count`. Dans le concepteur d'écran : Actions → *Sur plusieurs lignes*.
- **Une action proposée seulement sur certaines lignes.** Toute action prend un `visible_when` (une colonne de la ligne égale à une valeur, ou à l'une de plusieurs) : une entrée du menu de ligne n'est montrée que sur les lignes où il est vrai, une action sur plusieurs lignes ne compte que celles-là. Le menu de ligne ne garde plus l'erreur de la ligne précédente.
- **Des choix en haut d'un écran.** Le filtre d'une colonne est maintenant un seul choix — *Pas de filtre · Dans les filtres · En haut* (`filter_place`) — et un écran nomme les paramètres montrés sur cette même ligne du haut (`top_bar`), où un paramètre prend son libellé, sa liste ou sa case oui / non de l'entrée de dictionnaire de son nom, dans la langue du lecteur. Un choix fait là relit la liste sur un écran qui se charge seul. Une adresse de l'application ouverte par une action de barre reste dans l'application. Le formulaire générique des réglages sait dessiner un choix fixe en rangée de segments.
- **Des groupes comptés au-dessus de la liste d'un écran.** Un écran peut montrer les valeurs d'une colonne de filtre réunies en quelques groupes, chacun une pastille avec son nombre (des statuts en *À corriger 26 · En traitement 46 · Terminées 96*) : un clic sur une pastille filtre la liste sur les valeurs du groupe, sa flèche les ouvre avec une case à cocher et un nombre chacune ; plusieurs valeurs sont envoyées ensemble. Les groupes et les nombres viennent d'une requête de lecture ou d'un point d'accès qui répond une ligne par valeur (`GROUP`, `GROUP_LABEL`, `TONE`, `VALUE`, `LABEL`, `COUNT`), lus avec la période et les choix de l'écran. Se règle dans le concepteur d'écran (Grille → Vues → *Groupes comptés*), où se trouve aussi maintenant *Période en haut*. Sur un écran d'API, une période que le point d'accès prend en paramètres est laissée à son serveur, même sur une date que les lignes ne portent pas.
- **Une colonne codée en UNE colonne de grille, comme dans l'Explorateur de données.** Une colonne d'écran prend le choix de l'Explorateur pour un champ codé, `show` : *both* (le code et son libellé, `RI · Facture`), *label* ou *code* — une colonne au lieu de la colonne du code et de celle du libellé (*Affiché comme* dans les réglages de colonne du concepteur d'écran ; vide garde les deux colonnes). Corrigé : une liste dont le paramètre fixe n'est pas une colonne de son résultat (un point d'accès qui prend le nom d'une liste de valeurs) perdait toutes ses lignes dans le navigateur, ses libellés ne s'affichaient donc jamais.
- **Éditeurs : le point d'accès d'un connecteur API partout où l'on choisit une requête.** Le bouton de modification du concepteur d'écran sur une requête de lecture ou d'enregistrement ouvre l'éditeur de point d'accès quand l'écran repose sur un connecteur API (il répondait « Requête introuvable » ; cloner et ajouter n'y sont plus proposés, un point d'accès se créant dans l'éditeur de son connecteur) ; le Dictionnaire fait de même sur place, et ses boutons cloner / ajouter / générer mènent à l'éditeur du connecteur ; les choix d'un paramètre de tâche se prennent parmi les points d'accès d'un connecteur API qui répondent des lignes.
- **Le ton d'une notification est respecté après une action de ligne ou de barre** : une étape `notify` réglée sur *warn* ou *error* s'affiche comme un avertissement ou une erreur (le ton le plus fort de la chaîne l'emporte) — tout message s'affichait comme un succès.
- **Une période choisie en haut lance la liste** sur un écran qui se charge seul (`auto_load`) : plus de clic sur Exécuter après le choix d'une période ou de sa date.
- **Dictionnaire : une liste lue d'un point d'accès d'API se règle et se modifie dans l'éditeur.** La liste déroulante *Requête* d'une liste de recherche (et d'une séquence) propose maintenant les points d'accès d'un connecteur API qui répondent des lignes, et son bouton de modification ouvre la page Connecteurs sur ce point d'accès (un lien qui ouvre un point d'accès : `/liberty/connectors?connector=<nom>&endpoint=<point d'accès>`) — il répondait « Requête introuvable », une telle liste ne pouvait donc qu'être écrite à la main. Corrigé : la case à cocher utilisait des composants stylés comme sélecteurs, ce que cette construction ne sait pas compiler — le serveur de développement échouait sur chaque page montrant une case, et l'application construite perdait en silence sa bordure au survol et son anneau de focus.
- **La période d'un écran, en haut.** Un écran nomme les colonnes de date auxquelles sa période s'applique (`period_columns`, *Période en haut* dans le concepteur d'écran) : un seul sélecteur de période est montré au-dessus des filtres — préréglages, calendrier — et, avec plusieurs colonnes, le choix de la date sur laquelle porte la période (archivé le / date du document). Ces colonnes quittent le panneau de filtres ; la période d'ouverture est le `filter_period` de la colonne.
- **Une valeur codée montrée comme une étiquette de couleur.** Une valeur d'énumération prend un `tone` (neutral, blue, green, red, orange, purple, yellow) ; une liste de recherche nomme la colonne qui dit la couleur de chaque valeur (`tone = "<colonne>"`) — une liste de statuts dont la requête dit lesquels sont des erreurs. La colonne de libellé de la grille et la fiche en lecture seule montrent alors la valeur en étiquette de cette couleur. Les deux se règlent dans le Dictionnaire (*Couleur*, *Colonne de couleur*) ; sans eux rien ne change.
- **Ce qu'un enregistrement a dit reste à l'écran.** Après l'enregistrement d'une fiche par un point d'accès d'API, la fiche se ferme et un message apparaît en bas à droite avec les mots du serveur sur ce qu'il a fait (le nouveau `message_field` du point d'accès) et ce dont il a averti (`warning_fields`), une ligne chacun. Un message simple s'en va seul ; un message avec avertissements reste jusqu'à sa fermeture. Les messages des étapes « à l'enregistrement » d'une fiche, qui n'arrivaient que dans la console du navigateur, sont montrés de la même façon. `message_field` se règle dans l'éditeur du connecteur API (Réponse → Champ du message). Le message est un composant partagé (`useToasts`). Le message d'un enregistrement refusé, et celui d'une action, se placent maintenant entre le corps de la fiche et ses boutons, toujours visibles — sous un champ haut ils sortaient de l'écran.
- **Une étape `download` dans les actions d'un écran.** Elle remet un texte à l'utilisateur sous forme de fichier — ce qu'une étape précédente a renvoyé (une fonction qui convertit un document, un point d'accès qui répond un export) ou une colonne de la ligne : `source` dit où est le texte, `filename` est un modèle comme celui d'un message (`{DOC}_{convert.first_row.suffix}`). Dans le concepteur d'actions : *Télécharger un fichier*.
- **Une action de ligne ouvre la fiche d'un autre écran.** Une étape `navigate` avec `record = true` ouvre la fiche de l'écran cible par-dessus l'écran courant, sur l'enregistrement que trouvent les valeurs transmises (un nouvel enregistrement s'il n'y en a pas), au lieu de sa liste — pour modifier un enregistrement lié en une étape. Dans le concepteur d'actions : *Ouvrir sa fiche*.
- **Un long texte montré comme du code dans la fiche.** Deux nouveaux formats pour un élément du dictionnaire ou une colonne d'écran, `xml` et `code` (un journal, tout texte) : le champ est montré dans l'éditeur avec les numéros de ligne et, pour du XML, ses couleurs — mis en forme un élément par ligne quand il est en lecture seule —, avec **Copier** et **Télécharger** (le fichier porte la clé de l'enregistrement et le champ : `8001_RM_00020_ubl.xml` ; ce qui est copié, téléchargé et enregistré est le texte stocké). Modifiable comme tout champ quand l'écran l'enregistre. L'éditeur est chargé quand un tel champ est montré pour la première fois.
- **Les actions d'un écran : proposées à qui peut les lancer, dites dans la langue du lecteur.** Un bouton ou une entrée du menu de ligne qui appelle une fonction d'une application ou un point d'accès d'API n'est montré qu'à l'utilisateur qui en détient la permission (`plugin:<fonction>`, `api:<connecteur>:<point d'accès>` — une chaîne exige chacune de ses étapes) ; il était montré à tous et répondait par un refus. Le texte d'une confirmation et d'une notification prend une traduction par langue (`message_l`, et `confirm_l` pour le bouton de confirmation), réglée dans le concepteur d'actions comme le libellé d'une action.
- **Le paramètre d'une tâche prend aussi ses choix d'un point d'accès d'API** : `choices_from = "query:<connecteur>/<requête>:<valeur>:<libellé>"` lit maintenant un point d'accès d'un connecteur API qui répond des lignes comme il lit une requête SQL (jamais un point d'accès en écriture) — une application dont les données sont une API propose les paramètres de ses tâches de la même façon.
- **Une icône `pause`** parmi celles qu'un menu ou la page d'une application peut nommer (`sdk.icon('pause')`).
- **Corrigé : l'enregistrement d'un pool écrit avec des références `${VAR}`.** Un environnement enregistré par sa seule
  adresse (son pool gardé tel que le fichier le tient) était refusé quand le pool écrivait un booléen en référence
  (`verify_ssl = "${X_VERIFY_SSL:-true}"` : pas un booléen tant qu'il n'est pas résolu) — le pool est maintenant
  vérifié références résolues ; et une référence dont la valeur est celle par défaut du modèle était perdue avec les
  valeurs par défaut à l'enregistrement suivant — elle est gardée.
- **Une fonction d'application peut changer la clé de licence de l'installation ou le secret d'un pool.** Elle déclare
  `instance` (`liberty.web.instance`), qui passe par le code des pages de paramètres : clé vérifiée hors ligne d'abord,
  secrets chiffrés, configuration historisée, runtime reconstruit. Super-utilisateurs uniquement.
- **Les formulaires prennent moins de place.** L'explication d'un champ (le `help` de `GridField`) tient sur une ligne,
  coupée par des points de suspension : entière au survol, dépliée d'un clic (`brief={false}` l'écrit en entier). Une
  liste déroulante ne déborde plus sur le champ voisin quand son choix est long : il est coupé dans sa colonne.
- **Pages d'application : l'évolution d'un chiffre en points, et une valeur écrite à sa façon** — `sdk.Kpi` prend
  `changeIn="points"` (un taux passant de 80 % à 90 % se lit « 10 pts », pas « 12,5 % ») et `shown` (ce qui est écrit à
  la place de la valeur formatée : un solde affiché sans son signe, son évolution restant calculée sur le chiffre signé).
- **Une application sur une seule API peut laisser ses utilisateurs choisir l'environnement.** Un connecteur API avec
  un serveur par environnement (son `pool` et ses `targets`) dit désormais ses environnements, et le sélecteur sous
  la liste des applications les propose comme les pools d'un connecteur SQL ; les appels suivent le choix
  (`X-Liberty-Pool`), comme déjà.
- **Un point d'accès peut recevoir la langue du lecteur.** Un point d'accès qui déclare le paramètre `LIBERTY_LANG`
  reçoit `en` / `fr` du serveur quand un écran ou une liste de valeurs le lit (la valeur du serveur, jamais celle de
  l'appelant, comme `:LIBERTY_POOL` pour une requête) : une liste de valeurs sur un point d'accès dont les libellés
  existent en deux langues les donne dans celle du lecteur.
- **Une page d'application peut s'ouvrir sur quelque chose.** Les valeurs de son lien (`/app/<app>/<page>?doc=9012&dct=II`)
  arrivent à la page (`sdk.useParams()`, contrat des pages version 11), un onglet par jeu de valeurs, titré par
  elles — une ligne de grille ouvre la page sur son enregistrement (`row_click_route`).
- **Un droit de menu suit une ligne jusqu'à la page qu'elle ouvre.** Qui lit un écran dont les lignes ouvrent une
  page d'application (`row_click_route = "/app/<app>/<page>?…"`) peut ouvrir cette page ; ce que la page lit par ses
  fonctions reste leur propre droit.
- **Une application dont l'accueil est une page s'ouvre dessus.** Une entrée de type page comme accueil d'une
  application (`home`) menait à une route inexistante (`/http/<connecteur>//app/…`) pour une application sur un
  connecteur API, et l'accueil y renvoyait le navigateur sans fin — toute la fenêtre se figeait. L'accueil est
  désormais la route propre de la page ; et un chemin qu'aucune route ne connaît, l'accueil compris, ne fait plus
  tourner l'accueil en rond.
- **Un point d'accès API peut répondre un fichier.** Un PDF, une image ou une archive revient avec ses octets et son
  type (`ApiResult.content` / `content_type`) au lieu d'un texte qui l'abîmait — la fonction d'une application le
  remet à sa page.
- **Une page d'application dessine des graphiques et nomme son onglet** (contrat des pages version 12) :
  - `sdk.Chart` : des lignes en barres (empilées ou non, droites ou couchées), courbes, aires, camembert ou anneau,
    avec l'allure des graphiques des écrans et des tableaux de bord (un module partagé, `common/chartLook.tsx` :
    palette, dégradés doux, barres arrondies, grille légère, pastilles rondes dans la légende), couleurs nommées
    d'après le thème, valeurs écrites dans la langue du lecteur, la légende dans l'ordre des séries de la page, des
    nombres entiers sur l'axe d'un comptage, un clic rendant la ligne ; la bibliothèque de graphiques n'est chargée
    que lorsqu'une page en dessine un ;
  - `sdk.Kpi` : un chiffre avec son évolution sur la période précédente, bonne ou mauvaise selon la page, ou `neutral` ;
    écrit en nombre, montant, pourcentage, ou par une fonction de la page (comme `sdk.Chart`) ;
  - `sdk.usePeriod` : la période de la page telle que l'utilisateur l'a laissée, gardée par utilisateur sur le serveur
    (une vue enregistrée de nature `page`), donc retrouvée sur un autre navigateur et en mode onglet unique ; pour un
    utilisateur sans choix propre, l'entrée de menu de la page dit la période d'ouverture (« Ouvre sur », Paramètres →
    Menus), sinon la période par défaut de l'application (Paramètres → Application), sinon celle de la page ;
  - `sdk.useTitle` : la page nomme son onglet par ce qu'il montre (une facture par son numéro) plutôt que par son lien ;
  - `sdk.Pivot` : des lignes en tableau croisé de l'Explorateur (son propre PivotView : hiérarchie dépliable, une
    dimension en colonnes, part du niveau au-dessus, totaux, Excel), le lecteur choisissant les dimensions de
    regroupement et la mesure ; une valeur vide termine une ligne à son parent (un statut sans motif reste une ligne).
    Dans le tableau croisé de l'Explorateur aussi, les valeurs d'une colonne s'alignent quelle que soit leur part.
  - `sdk.useOpen` ouvre une page d'application PAR-DESSUS la page dans le même onglet quand l'application descend sur
    place (`[app] drill_inline`, comme l'exploration d'un écran) ou quand l'appel dit `inline` : la page d'origine
    reste derrière telle qu'elle a été laissée (sa vue, ses filtres, ses lignes), le fil d'Ariane au-dessus y ramène —
    mode onglet unique compris ; `sdk.useBack` ferme une telle page depuis la page elle-même (après une suppression) ;
  - `sdk.ui.FilterOp` : l'opérateur d'un champ de filtre, pour une page qui filtre par sa propre API ;
  - `sdk.Grid` `selection` : des lignes que l'utilisateur coche, une case par ligne et une dans l'en-tête pour toutes
    les lignes que la recherche et les filtres laissent ; la page garde les clés choisies, donc une sélection survit à
    un tri ou un filtre (common/selectColumn).
- **Un point d'accès API peut attendre plus longtemps, et prendre un fichier pour corps.** Le `timeout` propre d'un
  point d'accès remplace celui du connecteur pour ses appels (un serveur qui répond quand son travail est fait : un
  traitement de plusieurs minutes). Un corps fait d'un seul paramètre dont la valeur est des octets (un fichier transmis
  par un plugin) est envoyé tel quel, brut — un serveur qui prend le fichier lui-même pour corps
  (`application/octet-stream`).
- **Une entrée de menu peut ouvrir une page d'application sur l'une de ses parties.** Les `params` d'une entrée de
  type page deviennent les valeurs de sa route (`/app/<app>/<page>?view=jobs`, lues par `sdk.useParams`), comme pour
  un écran : plusieurs entrées partagent une page, chacune nommée dans son onglet par son libellé, et seule celle
  ouverte est marquée dans le menu.
- **Les pages présentent leurs tâches comme les éditeurs :** `sdk.ui.StageStrip` (une chose vue par ses étapes, celle
  du concepteur d'écrans et de l'éditeur de pools) et `sdk.ui.FlowCanvas` / `FlowRows` (le canevas pointillé des
  flux) sont désormais des composants partagés.
- **Une seule liste où choisir, partout :** `common/NavList` — `sdk.ui.NavList` / `NavPanel` / `NavSplit` : des lignes
  groupées (icône, titre, ce qu'elle contient, un point pour le non-lu, un détail en bout de ligne) et l'élément choisi
  dans un panneau avec son en-tête, l'aspect des paramètres de l'application ; le constructeur App l'utilise.
- **Les petits éléments des pages sont ceux du framework :** `sdk.ui.Chip` / `Chips` (la pastille d'un filtre avec son
  nombre, l'aspect de la barre de périmètre), `sdk.ui.Facts` (libellé → valeur en liste, en grille, en tuiles ou sur une
  ligne), `sdk.ui.FieldGrid` / `GridField` (la grille de champs des paramètres de l'application : libellés, contrôles et
  explications alignés), `sdk.ui.Refresh` (l'icône d'actualisation et « Mis à jour à 10:11 »), `sdk.ui.PickCards` (des
  cartes où choisir une chose, filtrées quand elles sont nombreuses), `sdk.ui.Toolbar` (la barre d'une page) et `end` de
  `StageStrip` (l'action de la tâche au bout de ses étapes). Les constructeurs les utilisent aussi : la barre de
  périmètre, les contrôles d'intégrité, les éditeurs App et Pools, le constructeur de l'Explorer et les pages Développeur.
- **D'autres encore :** `sdk.ui.Stats` / `Stat` (les chiffres clés d'une page en tuiles, une tuile qui ouvre ce qu'elle
  compte), `sdk.ui.Panel` (une carte avec son bandeau de titre et un numéro d'étape — `NavPanel` est celle-ci à côté
  d'une liste), `sdk.ui.Segmented` / `Segment` (deux à quelques choix côte à côte ; les neuf copies des constructeurs
  disparaissent), `sdk.ui.SectionTitle` / `Section` / `Hint`, `sdk.ui.Meter` (une barre d'utilisation),
  `sdk.ui.SimpleTable` (un petit tableau en lecture avec son total) ; `Refresh` donne l'heure du serveur d'une réponse
  conservée (`at`) ; `NavList` prend un `header` qui reste en haut (une recherche, des pastilles), un `footer`, un
  contenu après un groupe, des titres en police de code et des attributs de données.
- **Et le reste que les pages redessinaient :** `sdk.ui.Findings` / `Finding` (ce qu'un contrôle a trouvé : un point ou
  une carte au bord coloré, le domaine, la phrase), `sdk.ui.TreeRows` / `TreeRow` (un arbre en lignes),
  `sdk.ui.LineButton` (une ligne de carte qui ouvre ce qu'elle dit) et `EventLine` (une ligne d'historique),
  `sdk.ui.StackedMeter` (les parts d'un tout sur une barre, avec sa légende ; `Meter` prend une teinte) ; `Panel` reçoit
  un en-tête simple avec sous-titre, une barre d'outils et un pied ; les groupes de `NavList` se replient (en-tête gardé,
  son nombre) ; une `Chip` se retire par sa × ; `ViewCards` prend un nombre de colonnes ; `Tag $sans` ; les icônes des
  menus ajoutent plus, éclair, cloche qui sonne et cloche barrée. Les constructeurs les utilisent : Développeur (ligne de
  commande, impact), Connecteurs, Dictionnaire, Bases de données, Bascule, usage de l'IA, paquet, tests.
  `sdk.useDirtyGuard` (une page aux changements non enregistrés demande avant que son onglet se ferme). La recherche
  gardée en haut d'une liste est opaque (les lignes ne transparaissent plus).
- **Un connecteur API nomme l'utilisateur connecté à son serveur :** `acting_user_header` (NomaUBL : `X-Acting-User`) —
  à côté de la connexion propre du connecteur, sur les points d'accès marqués « utilisateur représenté », un jeton de
  courte durée signé avec la clé du pool serveur (ou `acting_user_key` ; HS256 à RS512) nomme l'utilisateur, depuis un
  attribut ou son nom : le serveur travaille pour lui (sa boîte, ses droits). Personne de connecté (une tâche), ou pas
  encore de clé : le compte du connecteur agit, comme avant. Le compte de chaque utilisateur sur ce serveur se règle dans
  Accès → Utilisateurs (« Comptes sur les applications », un champ par application qui nomme ses utilisateurs :
  l'attribut que lit le connecteur — `GET /admin/access/user-accounts`) ; vide, son nom d'utilisateur Liberty. Réglé dans l'éditeur de connecteur API (Connexion →
  Utilisateur représenté) et sur chaque point d'accès.
- **Les environnements d'une application, montés depuis un formulaire** (`liberty.environments`,
  `/admin/environments`) : une application livre ce dont UN de ses environnements est fait
  (`plugins/<app>/environment.toml` : ses parties — une base, les serveurs qu'elle appelle —, chacune un pool lié à
  certains de ses connecteurs) ; `GET /admin/environments` liste, par application, les environnements en place (lus
  dans les connecteurs : les `pools` d'un connecteur SQL, les `targets` d'un connecteur API) avec le pool de chaque
  partie (adresse sans secret, utilisateur, mot de passe / clé renseignés) ; `PUT /admin/environments/{app}` en ajoute
  ou en met un à jour — ses pools écrits là où l'éditeur des pools les écrit, leurs secrets chiffrés, la base ajoutée
  aux pools des connecteurs SQL, chaque serveur une cible des connecteurs API (connectors.toml : commentaires gardés,
  vérifié comme le lit l'exécution), la configuration versionnée, l'exécution reconstruite ; `DELETE …/{app}/{nom}` en
  détache un (ses pools supprimés sur demande). L'éditeur des pools et ce service partagent un seul écrivain.
- **L'éditeur d'environnements** (`sdk.ui.EnvironmentsEditor`, `common/EnvironmentsEditor.tsx`) : par application, ses
  environnements ; les parties de celui choisi (sa base, les serveurs qu'il appelle) en étapes, et le pool de la partie
  choisie en entier dans le formulaire de l'éditeur des pools — **`common/PoolEditor.tsx`, sorti de l'éditeur des pools
  et partagé par les deux** : base, compte, schémas, liens de base, réglages, options, Tester la connexion. Un nouvel
  environnement part d'une copie des pools du premier (schémas, liens, réglages, options) sans leurs secrets : l'adresse,
  les noms de schémas et le mot de passe sont ce qui change. `PUT /admin/environments/{app}` reçoit le pool entier de
  chaque partie (`parts.<id>.pool` ; un mot de passe ou une clé de signature laissé vide garde celui enregistré), ou
  comme avant son adresse et ses secrets. Retirer détache (et supprime les pools au choix). Une page peut l'ouvrir sur
  un nouvel environnement, prérempli (`prefill`), ou montrer ce formulaire seul dans son propre panneau (`formOnly`,
  `onSaved`) — nomahub attache un environnement du hub sur place.
- **Les boutons d'une page dans son en-tête, partout** : chaque `PageLayout` offre la place que remplit `HeaderActions`
  (une page qui pose la sienne la garde) — la page d'une application y met ses Annuler / Enregistrer comme les
  éditeurs ; `sdk.ui.EditorModalShell` (la fenêtre des éditeurs : Annuler / Enregistrer, le reste à gauche). L'éditeur
  d'environnements suit la même règle : Annuler / Enregistrer dans l'en-tête de la page (Annuler retire un
  nouveau), Annuler / Enregistrer quand il est montré dans une autre page (`onCancel`). En français : « Annuler » pour
  Discard (au lieu d'« Abandonner »), « Annuler les modifications » dans les dialogues de modifications non enregistrées.
- **`sdk.ui.TickCards`** : des cartes à cocher à plusieurs (les sections d'un rapport, les parties d'un export) — une case
  sur chacune, combien sont cochées, Tout / Aucune ; les cartes de `PickCards`, leur description sur plusieurs lignes.
- **Une grille dans le détail d'une ligne garde l'espacement de ses cellules** (le `padding: 0` de la ligne de détail
  atteignait toutes les cellules dedans : un `sdk.Grid` d'une page d'application dans le `detail` d'une autre grille
  avait ses colonnes collées).
- **Une entrée de menu qui concerne plusieurs applications suit la licence de l'une d'elles** (`MenuItem.applications` :
  affichée quand la licence en offre une — les environnements JD Edwards pour nomasx1 ou nomajde) ; la base propre d'une
  application est un modèle d'environnement `single = true` (modifié, jamais ajouté) ; `GET /admin/environments/{app}`.
- **Un panneau peut remplir la hauteur** (`Panel` / `NavPanel` `fill`) : à côté d'une liste, jusqu'au bas de la page, son
  corps défilant — une page ne limite plus sa liste et son panneau à une hauteur fixe ; un panneau parmi d'autres garde
  sa propre hauteur.
- **La clé de signature d'un pool est chiffrée à l'enregistrement** (la clé qui signe un jeton par utilisateur — AIS
  JD Edwards, le secret d'utilisateur représenté de NomaUBL) : elle était écrite telle que saisie.
- **Le sélecteur d'applications est ordonné et groupé** : le menu d'une application dit son `order` et le `group` sous
  lequel elle se range (avec son nom et son groupe par langue : `l`, `group_l` — réglés dans l'éditeur des menus) ; le
  sélecteur montre chaque application sous le nom de son menu, dans cet ordre, sous son titre, Liberty Next en dernier
  sous Administration.
- **`./start.sh` écoute là où le disent les réglages de l'application** : sans `HOST` / `PORT` il prend `[app] host`
  / `port` comme Liberty les lit (`0.0.0.0` = toutes les adresses : une autre machine — un pair Tailscale — le joint ;
  `127.0.0.1` = cette machine seulement) ; il écoutait toujours sur 127.0.0.1, quel que soit le réglage.
- **Une application libre dont le connecteur la nomme reste offerte** — un connecteur sans licence avec `applications =
  ["<lui-même>"]` (une application d'administration comme nomahub) était écarté comme s'il ne servait aucune
  application offerte.
- **Pools : un serveur HTTP se dit tel** — sa première étape est *Serveur*, et son étape *Compte* indique « jeton
  renseigné » quand il n'a pas d'utilisateur (un serveur qui prend un jeton : le champ mot de passe le porte).
- **`sdk.Markdown`** (contrat des pages 12) : une page affiche du texte markdown comme le cadre le fait (notes de
  version, description d'un flux) ; la bibliothèque markdown est chargée avec la première page qui en affiche.
- **Le journal du serveur écrit chaque ligne une fois.** Démarré par `start.sh` ou l'image (uvicorn directement),
  chaque ligne `liberty.*` était écrite deux fois, la seconde en « (previous message repeated 1 times) » : le fichier
  est sur le logger `liberty` et sur la racine, et l'enregistrement lui arrivait par les deux.
- **Les filtres d'un écran : une liste de valeurs incluse ou exclue, tout champ vide ou non.** Le choix d'opérateur
  des champs texte se place aussi devant une liste (*inclure* / *exclure* / *est vide* / *n'est pas vide*), et un
  texte reçoit *est vide* / *n'est pas vide* ; ces deux-là n'ont pas de valeur (un texte de blancs compte comme vide,
  une date JD Edwards à 0 comme sans date). *Différent de* garde désormais les lignes sans valeur, sur toutes les
  bases (il les écartait, et sur Oracle avec `trim_strings` une colonne remplie de blancs aussi). Le fil d'Ariane des
  écrans et celui des pages sont un même composant.
- **Une fonction d'application répond tout de suite.** Chaque appel d'une fonction d'application — le `call` d'une
  page, un point d'accès servi par une fonction, donc chaque lecture d'un écran posé dessus — relisait et analysait
  tous les fichiers des plugins pour savoir ce qui peut être appelé : environ 200 ms par appel sur une installation
  de 390 fonctions. La liste est désormais gardée, et un fichier n'est relu que s'il a changé (une fonction ajoutée
  ou modifiée est vue en deux secondes, sans redémarrage). Mesuré : la lecture d'un écran par une fonction passe de
  260 ms à 40 ms, le temps de la source elle-même.
- **Un lien qui ouvre un écran peut porter sa période.** `<COLONNE>_from` / `<COLONNE>_to` dans le lien deviennent
  la période de l'écran sur cette date ; sur un écran avec une période en haut, celle du lien remplace celle du
  lecteur (un lien sans période montre toutes les dates).
- **Un écran peut se LIRE : la vue lecture.** Le réglage `reader` d'un écran (concepteur → Vues) montre ses lignes en
  cartes et celle choisie comme une page : des puces avec leurs comptes et une recherche en haut, les cartes rangées
  sous les valeurs d'une colonne, chacune avec une pastille colorée (la couleur de sa liste, ou d'une colonne qui la
  nomme), puis à droite les étiquettes de l'enregistrement, ses valeurs courtes en tuiles, chaque texte sous son titre
  (paragraphes gardés, lignes en `-` / `•` en liste, une colonne `pairs` en étiquette et son texte) et une note à la
  fin, suivis des listes de lignes liées de son formulaire. L'écran s'ouvre dessus ; la vue Table reste à un clic.
  Fait pour les références, catalogues et règles, qu'une grille liste mais que personne ne lit.
- **L'en-tête d'un écran dit à quoi il sert.** Il montre la description de l'écran, dans la langue du lecteur, au lieu
  du nom technique de la requête et de sa nature (toujours montrés pour une requête ouverte seule, et en infobulle).
- Le paramètre `LIBERTY_LANG` d'un point d'accès n'est plus proposé en saisie sur un écran : le serveur le remplit.
- **Une page peut montrer un écran : `sdk.Screen` (contrat des pages version 13).** `<sdk.Screen app screen values />`
  montre un écran du framework dans une page d'application, ouvert sur les valeurs données (ses paramètres et
  filtres) : sa grille ou sa lecture, son formulaire, ses enregistrements et ses actions, sans en-tête propre ; les
  valeurs que donne la page ne sont pas reproposées en haut. Une page garde son cadre (un catalogue, une liste à côté
  d'un panneau) et ne refait plus listes ni formulaires.
- **Un choix en haut peut être une recherche.** Un paramètre montré en haut dont l'entrée du dictionnaire est une
  LOOKUP est une liste à chercher de ses valeurs avec leurs libellés (c'était un champ simple).
- **Un bouton de la barre agit sur ce que montre l'écran.** Ses liaisons lisent les paramètres et filtres de l'écran tels
  que lancés en dernier (une liste choisie en haut, une société), là où elles ne trouvaient rien.
- **Une colonne peut porter plusieurs codes.** `multiple` (avec son `separator`, `,` par défaut) sur une colonne LOOKUP
  / ENUM d'un écran : la grille montre une étiquette par code avec son libellé et sa couleur, le formulaire une liste où
  en cocher plusieurs, la valeur réécrite avec les codes dans l'ordre cochés. Réglé dans le concepteur avec les règles
  de la colonne.
- **Un écran peut rester en direct.** `refresh_seconds` relit la liste toutes les tant de secondes tant qu'elle est
  montrée (pas quand une fenêtre est ouverte dessus, ni pendant une lecture) ; un interrupteur En direct à côté du nombre
  de lignes l'arrête. Pour un planificateur, une file, une supervision.
- **Une courte liste fixe en haut est une rangée de segments.** Une colonne filtre placée en haut dont l'entrée du
  dictionnaire est un ENUM d'au plus sept valeurs se dessine *Tous · valeur · valeur…*, un clic filtrant dessus (c'était
  un opérateur et une liste).
- **Une seule carte de chiffre partout, qui ouvre ce qu'elle compte.** Les widgets chiffre et stat d'un tableau de bord
  et le `sdk.Kpi` d'une page partagent une carte : un bord coloré (`tone` : blue, green, red, orange, purple, yellow,
  muted), un petit libellé en capitales, le chiffre, son évolution et une ligne dessous. `open` sur un widget chiffre ou
  stat fait de la carte un lien : une route (`/screen/<app>/<écran>?STATUS={STATUS}`) remplie depuis la première ligne,
  les filtres du tableau de bord ajoutés — les lignes derrière le chiffre, à un clic. Les deux se règlent dans
  l'éditeur de tableau de bord.
- **Tableaux de bord : ce que faisait une page de synthèse, configuré.** Un filtre peut proposer quelques choix fixes
  (`choices`, quatre au plus en segments ; `allow_all = false` en choisit toujours un) ; une carte stat se compare à la
  période précédente (`compare_previous`, `lower_is_better`, `change_in_points` pour un taux) ; un clic sur une barre,
  un point ou une part de graphique, une ligne de liste ou une barre ouvre les lignes derrière (`open`, une route
  remplie depuis l'élément cliqué, les filtres ajoutés) ; un filtre atteint le paramètre d'un point d'accès du nom de
  son élément. Tout se règle dans les éditeurs de tableau de bord et de carte.
- **Un point d'accès lu par un tableau de bord parle le dictionnaire.** Lu sans écran, les colonnes d'un point d'accès
  que nomme le dictionnaire du connecteur prennent leur entrée (libellé dans la langue du lecteur, format, liste) : la
  légende d'un graphique et les colonnes d'une liste se lisent comme sur un écran. Les couleurs d'un graphique peuvent
  être celles du thème par leur nom (`green`, `orange`…), et un widget barres dessine ses barres en dégradé, comme un
  graphique.
- **Un lien peut donner un mois.** `<COLONNE>_month=2026-04` ouvre un écran sur tout ce mois (la barre d'un mois).
- **Une carte liste peut montrer son total** (`total`, `total_tone`) : la taille d'une file de travail dans son titre,
  colorée quand elle n'est pas nulle. Le clic d'un graphique remplit sa route depuis toute la ligne cliquée (le dernier
  jour d'une semaine comme le premier).
- **Un tableau de bord peut porter un tableau croisé.** Le widget `pivot` montre les lignes de sa requête comme le
  tableau croisé du Data Explorer : les `dimensions` en hiérarchie repliable avec sous-totaux, une `column` répartie en
  colonnes, les `measures` au choix, la part de chaque valeur (`percent`), une ligne de total et Excel. Un widget barres
  peut colorer chaque barre depuis une colonne (`tone_column`). Les deux se règlent dans l'éditeur de carte.
- **Un écran peut être une liste, à la façon de nomaflow : la vue liste.** Le réglage `rows` d'un écran (concepteur →
  Vues) dessine ses lignes comme nomaflow ses tâches : des groupes repliables sous une ou deux colonnes, chaque ligne son
  titre sur une ligne à chasse fixe, des colonnes choisies en texte ou en étiquettes colorées, et les actions de ligne
  qui ont une `icon` en boutons à son bout (les autres dans le menu de la ligne) ; un clic sur le titre ouvre
  l'enregistrement. Recherche, filtres et barre restent ; la vue Table est à un clic. Les dates s'y lisent dans le
  fuseau du lecteur, comme dans la vue lecture.
- Corrigé : un rôle à qui l'on donne l'entrée de menu d'un écran ne pouvait pas lire ses groupes comptés (ses puces
  n'apparaissaient pas), ni les entrées du dictionnaire des choix en haut ; ses actions sur plusieurs lignes n'étaient
  pas comptées dans ce que donne la modification de l'entrée. Les trois suivent désormais l'entrée (lecture pour les
  puces et les choix, modification pour les actions).

- **La vue lecture est dessinée par la grille de l'écran.** La lecture d'un écran (`reader` : des cartes à côté de la
  fiche choisie) se place maintenant sous la barre d'outils de la grille, comme la vue lignes : sa recherche, ses filtres,
  sa limite de lignes, les actions de la barre de l'écran et le rafraîchissement automatique s'y appliquent. Les actions de
  ligne proposées sur la fiche choisie sont des boutons au-dessus d'elle (avec l'icône de l'action quand elle en a une). Un
  nouveau réglage, *Quand une fiche est choisie* (`on_pick`), nomme une action de ligne lancée sans un mot quand une carte
  est choisie : un message est marqué lu à son ouverture. Ses conditions et les droits du lecteur s'appliquent (une action
  qu'il ne peut pas lancer ne lui est pas proposée, donc pas lancée). La recherche propre à la lecture disparaît : celle de
  la grille fait la même chose.
- **Ce qu'un point d'accès dit de sa liste s'affiche au-dessus.** Un point d'accès d'API lu par un écran peut répondre une
  phrase avec ses lignes (son *Champ du message*, `message_field`) : elle s'affiche maintenant dans un bandeau au-dessus de
  la liste. Exemples : un planificateur arrêté, une boîte partagée, un compte que le serveur ne connaît pas.
- **Les dates se lisent comme on les lit** dans les vues lecture et lignes : *Aujourd'hui* et *Hier* en toutes lettres, un
  autre jour comme la langue l'écrit (*24 oct. 2026*), avec l'heure quand la colonne en a une. La grille garde sa forme
  triable.
- **Quatre icônes d'action de ligne en plus :** coche, corbeille, courrier ouvert, lien externe.
- **Intégrité : un widget de tableau de bord ou un graphique peut lire un point d'accès d'API.** Un widget lisant un point
  d'accès qui renvoie des lignes était signalé comme requête manquante. Il passe maintenant, comme un écran sur ce point
  d'accès. Un point d'accès sans lignes, ou qui n'existe pas, reste une erreur, dite comme telle.

- **Une page ouverte depuis un écran y ramène.** Une action d'écran qui ouvre une adresse de l'application dans le même
  onglet (`open_url` sans *nouvel onglet*, ou la route du clic sur une ligne), quand cette adresse est une page d'une
  application (`/app/<app>/<page>?…`) ou un écran (`/screen/<app>/<id>?…`), l'ouvre maintenant sur place par-dessus
  l'écran, comme un détail sur place : la barre au-dessus dit *Retour · l'écran › la page*, et Retour ramène à l'écran tel
  qu'il était (ses lignes, sa fiche choisie, ses filtres). Avant, une action de ligne rechargeait toute l'application et un
  clic sur une ligne ouvrait un autre onglet. Une autre adresse s'ouvre comme avant.
- **Intégrité : un connecteur au service d'une application est utilisé.** Un connecteur qui nomme les applications qu'il
  sert (`applications`), dont l'une a un menu, n'est plus signalé comme inutilisé : cette application le lit par ses
  propres fonctions (un serveur de licences lu par une page, par exemple).

- **Des listes légères sous la fiche choisie.** Dans la vue lecture, les listes liées d'une fiche (les onglets liste de
  son formulaire) en lecture seule et d'au plus 15 lignes sont dessinées légères : sans barre d'outils ni pagination,
  aussi hautes que leurs lignes. Une liste plus longue garde la grille entière (recherche, filtres, export) dans un cadre
  à elle. Une grille sans habillage qui tient sur une page n'affiche plus de pagination.

- **La date d'une invite peut valoir un jour relatif à aujourd'hui.** Un champ d'invite d'action peut avoir `today`,
  `today-7` ou `today+30` comme valeur par défaut : le champ s'ouvre sur ce jour (le premier jour d'un contrôle une semaine
  avant, par exemple).

- **Des tableaux de bord en direct.** Un tableau de bord peut relire tous ses widgets toutes les N secondes (*Relire
  toutes les*, `refresh_seconds`) tant qu'il est à l'écran ; un interrupteur *En direct* dans sa barre l'arrête, et un
  onglet caché ne relit pas. Un widget peut avoir en plus son propre rythme (un flux en direct relu toutes les 5 secondes
  sur un tableau de bord relu toutes les 30). Une carte chiffre peut prendre sa couleur dans une colonne de sa ligne
  (*Couleur lue dans une colonne*, `tone_column`) : rouge quand des problèmes sont trouvés, vert quand tout tourne. Une carte
  chiffre peut être *petite* (`compact`) : des petites cartes qui se suivent forment une bande à leur hauteur naturelle, avec
  un chiffre plus petit (une rangée de tuiles de santé). Tout se règle dans les éditeurs de tableau de bord et de widget.

- **La vue édition : les enregistrements modifiés à côté de leur liste.** Un écran peut s'ouvrir sur une *Vue édition*
  (`editor` : titre de la carte, deuxième ligne, badge, regroupement) : les lignes en cartes à gauche (*Nouveau* en tête
  quand l'écran permet l'ajout), la fiche de l'enregistrement choisi à droite, dessinée sur place, avec Enregistrer,
  Annuler, Supprimer et Dupliquer. Passer à un autre enregistrement avec des modifications non enregistrées demande
  d'abord. Les onglets de la fiche peuvent être dessinés en **étapes** (*Onglets en étapes*) : une carte chacun avec son
  icône et une ligne disant ce que l'onglet contient (sa *Ligne de l'étape*, champs `{CHAMP}` remplis depuis
  l'enregistrement), dans l'ordre, celle choisie dessous — l'allure des éditeurs de Liberty, maintenant pour les écrans
  d'une application. Tout se règle dans le concepteur d'écran.
- **Des noms insérés dans un texte.** Une colonne texte peut proposer des noms à insérer (*Noms à insérer*,
  `insert_names` : une liste du dictionnaire) : un sélecteur sous le champ, le nom choisi mis entre accolades à l'endroit
  du curseur (`{doc}`) — un message dont les noms seront remplis plus tard.
- **Une réponse lue dans un panneau.** Une étape *Notifier* peut montrer son texte dans un panneau (*Lu dans un panneau*,
  `panel`) : une fenêtre avec le texte mis en forme (Markdown), pour une réponse longue — ce que ferait un essai — plutôt
  qu'un message passager.

- **Des choix en cartes à cocher.** Une colonne qui contient plusieurs codes peut montrer ses choix en cartes dans la
  fiche (*En cartes à cocher*, `checklist`) : regroupées par une colonne de sa liste (*Cartes regroupées par*), chacune
  avec une aide sous son libellé (*Aide de la carte*), « n sur m cochés » et Tous / Aucun par groupe — comme un éditeur
  d'accès accorde pages et actions. Dans la vue édition, une longue suite d'étapes tient à côté de sa liste (cartes plus
  étroites, la liste aussi).

- **Plusieurs écrans en onglets d'une page.** Une entrée de menu de type *page* dont la cible est
  `/screens/<app>/<entrée>` et qui nomme ses *Écrans* les ouvre en onglets d'une même page (utilisateurs et rôles sous une
  entrée Sécurité) : chaque onglet l'écran tel qu'une page le dessine, gardé tel qu'il a été laissé quand un autre onglet
  est choisi. L'entrée est montrée à qui peut lire l'un de ses écrans, ou à qui elle est donnée ; donner l'entrée donne ses
  écrans. Se règle dans le constructeur de menus.

- **Un champ dit à quoi il sert.** Une rubrique du dictionnaire, ou une colonne d'écran, peut porter une ligne d'aide
  (*Aide*, `help`, avec ses traductions `help_l`) : la fiche la dit sous le champ, sur une ligne, le texte entier d'un
  clic ; celle de la colonne l'emporte sur celle de la rubrique. Se règle dans le constructeur du dictionnaire et le
  concepteur d'écrans. Une fiche dessinée en étapes dit la ligne de chaque étape comme une carte : un code par son
  libellé, un jour tel qu'il se lit (et non plus le code brut).

- **Un écran qui tient un seul enregistrement montre sa fiche seule.** Un paramètre — quelques valeurs que NomaUBL ou
  une application garde une fois — n'a plus besoin d'une grille et de ses barres d'outils pour une seule ligne : un
  écran marqué *Un seul enregistrement* (`single_record`) s'ouvre sur la fiche de cet enregistrement, enregistrée sur
  place (Enregistrer / Annuler dessous), relue après l'enregistrement. Se règle dans les vues du concepteur d'écrans.

- **Les boutons et les listes d'une fiche lisent tout l'enregistrement.** Un bouton d'onglet qui porte une condition
  (*Montré quand*, `visible_when`) n'est proposé que si elle tient — il l'était toujours —, sur l'enregistrement avec
  les valeurs de la fiche par-dessus ; une liste de la fiche liée à une colonne que la fiche ne montre pas (sa clé
  masquée) est lue avec la valeur de cette colonne. Deux points d'accès de même nom dans un connecteur API sont refusés
  au chargement de la configuration (un appel n'atteignait que l'un d'eux, sans rien dire), comme un connecteur SQL
  refuse deux requêtes de même nom. Icônes *arrowup* / *arrowdown* pour les actions.

- **Les interrupteurs d'une barre de filtres s'alignent sur ses champs.** Dans la barre de filtres d'un tableau de bord
  et la ligne du haut d'un écran, quelques choix montrés en interrupteur ont la hauteur de la période à côté : leurs
  libellés et leurs bords sont sur une ligne ; un interrupteur prend sa propre largeur (une liste garde son minimum).
  L'interrupteur partagé a cette hauteur en option (`Segmented tall`).

- **Un écran dans une page peut être dessiné sobrement** (`sdk.Screen light`, contrat des pages version 14) : une seule
  ligne d'outils — les boutons de l'écran (ajouter, modifier en masse, ses actions) et la recherche —, les outils de la
  grille (relire, lignes lues, vues, filtres, regrouper, colonnes, exporter, le choix de la vue) repliés derrière un
  bouton « ⋯ » qui les déplie sur place, la ligne « n lignes · ms » omise sauf avertissement. Toutes les grilles à
  l'intérieur suivent, la grille imbriquée d'une fiche aussi.
  Un panneau sans rien à dire dans son en-tête (ni titre, ni badge, ni étape, ni icône) ne dessine pas de bandeau.

- **Le menu d'une ligne apparaît là où se pose le regard, sur la ligne survolée.** La case « ⋯ » encadrée dans sa propre
  première colonne, sur chaque ligne, disparaît : une ligne survolée montre une petite barre au bord gauche visible de
  la grille — quel que soit le défilement horizontal d'une grille large — avec « ⋮ » pour tout le menu, puis un bouton
  pour chacune de ses actions de ligne qui a une icône (un clic : monter / descendre, ouvrir… ; seulement celles
  proposées sur cette ligne). Un clic droit ouvre toujours le menu n'importe où sur la ligne. Sans survol (écran tactile) seul le
  « ⋮ », discret ; en largeur téléphone il ouvre l'en-tête de la carte comme avant.
  Le menu s'ouvre sous le « ⋮ », vers la droite ; un menu ouvert par un clic droit reste dans la fenêtre (à gauche ou
  au-dessus quand il dépasserait un bord). Ses entrées ne disent que leur libellé — plus l'identifiant de l'action en
  info-bulle, ni sa nature (chain, navigate…) à côté.

- **Une page peut montrer un texte comme du code** (`sdk.CodeEditor`, contrat des pages version 15) : l'éditeur Monaco de
  Liberty, au thème, avec numéros de ligne et repli — un XML, une feuille de style, un JSON —, chargé la première fois
  qu'une page en dessine un.

- **Un écran peut lister ses lignes par sujet, à côté d'elles** (`side`) : les valeurs d'une colonne de filtre en
  groupes, chacune une ligne avec son libellé, son nombre et une courte note (*135 · 26 écarts*) ; un clic liste les
  lignes qui la portent, *Tous* les liste toutes. Sa requête donne les lignes de `facets` (`GROUP`, `GROUP_LABEL`,
  `VALUE`, `LABEL`, `COUNT`) et `NOTE`. Se règle dans les vues de l'écran, à côté des groupes comptés.
- **Une colonne de grille en dit plus sur sa ligne** — `sub` : une autre colonne dite sous la valeur, plus petite (un
  libellé et son aide dessous) ; `tone_from` : une colonne de la ligne qui donne sa couleur à la valeur, montrée en
  étiquette (un état que la requête a jugé, une méthode) ; `tags` : une valeur qui en contient plusieurs, séparées par
  des virgules, montrées chacune en étiquette — et un filtre *égal à* l'une d'elles trouve les lignes qui la portent.
  Se règle dans l'affichage de la colonne.
- **Un filtre sur les lignes d'un point d'accès** prend plusieurs valeurs sur un *égal à* (`a,b` : l'une d'elles — ce
  que coche un groupe compté), et compare chaque valeur d'une colonne qui en contient plusieurs.
- **Une application ajoutée ou retirée depuis Liberty → Vue d'ensemble** — la carte de chaque application a *Retirer
  l'application…* (son « … »), et les applications livrées mais non installées ici (facultatives, ou retirées) sont
  listées dessous avec *Ajouter* ; la page dit d'abord ce qui part ou arrive, où restent les données et ce qui s'en sert
  (`GET /admin/applications`), puis lance la tâche du framework et la suit dans la fenêtre de suivi partagée — sans
  nomaflow.
  Une application que la clé de licence ne couvre pas est marquée *non couverte par la licence* et n'est pas proposée
  (ajoutée, elle resterait cachée) ; sans livraison enregistrée (un poste de développement) la page le dit. L'entrée d'une
  autre application *à propos* de celle retirée (celle de NomaHub qui gère ses pools : `applications` la nomme) reste —
  elle est à NomaHub.
  Les deux tâches sont celles du framework (listées sous Framework dans la page des tâches), réservées au
  superutilisateur (aucun rôle ne les donne, `job:*` compris) : *Ajouter une application* (`liberty-app-add`) la prend dans la dernière
  livraison (`<config>/.bundled/`, sans wheel), écrit ce qui manque à la configuration, recharge, vérifie que sa base
  répond, puis lance ses tâches d'installation l'une après l'autre ; *Retirer une application* (`liberty-app-remove`)
  retire son menu, ses écrans, ses modèles, son dictionnaire, ses connecteurs, les pools que rien d'autre n'utilise,
  ses rôles et ses tâches — chaque fichier gardé d'abord dans son historique —, garde ses données (le journal dit où)
  et liste les rôles des utilisateurs qui la nomment encore. Refusée pour une application qu'une autre utilise (le
  journal dit laquelle). Le choix est noté dans `applications.local.toml`.
- **L'installateur des applications le respecte** : une application que la livraison déclare facultative
  (`applications.toml`) n'est pas ajoutée à une installation qui ne l'a pas, une application retirée ici n'est pas
  remise — configuration et tâches ; une installation qui l'a garde ses mises à jour.
- Correction : `import liberty.plugins.invoke` (le code d'une application, un test) se charge seul dans un processus
  neuf — c'était une importation circulaire avec `liberty.jobs`, masquée par l'ordre de chargement du serveur.
- Liberty → Nouvelle application (Construire, et un bouton sur la Vue d'ensemble) : une page qui crée une application à
  partir de rien, en six étapes — son nom dans chaque langue ; où vivent ses données (une nouvelle base PostgreSQL créée
  sur le serveur d'un pool d'administration, un pool existant — sa base créée si elle manque —, ou une autre base, un
  nouveau pool avec son Tester la connexion) ; ses tables, saisies, issues de l'en-tête d'un fichier (les types devinés
  sur quelques lignes, les lignes chargées si coché) ou lues dans la base, chaque colonne avec son libellé dans chaque
  langue, son type et sa taille, clé, obligatoire et sa liste (une autre table, ou des valeurs fixes) ; un écran par table
  (une grille et son formulaire) ; son menu, en dossiers et dans l'ordre donné (qui peut l'ouvrir reste à
  l'Accès : un rôle peut ouvrir plusieurs applications). Créer montre chaque étape pendant qu'elle s'exécute et s'arrête sur un échec en disant ce qui a été fait
  (rien n'est défait) ; puis *Ouvrir dans le Studio*. Nouvelles routes : `POST /admin/applications/new` (le pool, le
  connecteur et le menu, chaque fichier gardé dans l'historique, puis un rechargement) et
  `POST /admin/config/pools/{pool}/create-database` ; l'assistant de création prend la structure d'une table, des listes
  de valeurs / d'une table et une table sans écran ; une table peut être lue sur un pool seul. L'assistant d'écran
  construit sa demande avec le même code (`services/scaffold.ts`).
- Correction : Pools — un pool PostgreSQL enregistré a *Créer sa base…* : la base et le compte que nomme son URL, avec son
  propre mot de passe, créés sur le serveur d'un pool d'administration (*Nouvelle base…* refusait un nom déjà pris par un
  pool, et le dit maintenant).
- Correction : un choix à boutons (`Segmented`, `sdk.ui.Segmented`) a par défaut la hauteur d'un champ (32 px), aligné
  sur la saisie, la liste ou le bouton à côté (Explorateur de données, pages des applications) ; la barre de l'Explorateur
  est à 32 px partout.

## 7.0.105 — 2026-11-29

- **L'étape d'interface d'une tâche liste les interfaces pour qui modifie les tâches.** Elle les lisait par une route
  de superutilisateur : un rôle `nomaflow:edit` voyait une liste vide. Elle a désormais sa route
  (`GET /admin/jobs/interfaces`), un problème dit.
- **Une interface qu'une tâche exécute n'est pas supprimée.** Le studio nomme les tâches qui l'exécutent, et
  l'enregistrement refuse sa suppression (409) tant que leurs étapes sont là.
- **Le mode *Suppression et recréation* est refusé sur une table propre à Liberty ou à une application** à
  l'enregistrement et à l'aperçu aussi, plus seulement à l'exécution.
- **Interfaces :** leur application, leur nom dans les autres langues, les lignes écrites par lot et la taille d'une
  colonne texte à la création de la table se règlent dans le studio (ils n'étaient que dans `interfaces.toml`) ; la
  liste du studio range les interfaces par application. Les chiffres d'une exécution sont écrits dans la langue du
  lecteur (3,4 s).
- **La Structure d'une table agit sur la base choisie** quand le connecteur en sert plusieurs (la vérification,
  l'application, la lecture et le chargement d'un fichier) ; une mise à jour applique toujours la structure à chacune.
- **Bases de données :** la suppression n'est pas proposée pour les bases propres à PostgreSQL (postgres, template0,
  template1) ; son message dit *Administrer → Pools* et un pool ou plusieurs selon le cas.
- **`--any-framework` atteint l'installeur des applications par tous les chemins :** `./install-apps.sh` et
  `./liberty upgrade --apps` (Docker), `liberty-ops upgrade --apps` (Python). Quand `install-apps.sh` doit se rabattre
  sur l'image Python simple, le framework minimum du paquet est désormais vérifié d'après le tag de l'image que la
  plateforme exécute (quand il nomme une version).
- Français : les libellés d'une interface reformulés (*Une requête SQL saisie*, *Condition de jointure*, *Mode
  d'écriture* et ses choix, l'invite d'une nouvelle interface), et *Lecture arrêtée après…* pour une lecture arrêtée.

## 7.0.104 — 2026-11-29

- **Bases de données, dans Liberty Next → Exploiter.** L'analyse des bases PostgreSQL vers lesquelles pointent les
  pools — taille et croissance, plus grosses tables, autovacuum, connexions, les tâches des derniers jours, et ce
  qu'une règle dit de chacune — est une page du framework (`GET /admin/databases`, `liberty.databases`), sur chaque
  installation ; c'était la page « Bases de Liberty » de l'application nomaflow. Son relevé quotidien est la tâche
  propre au framework `liberty-databases-snapshot` ; l'historique déjà pris est conservé (même table). Un bouton
  **Sauvegarder** par base en télécharge un `pg_dump` (format custom, `GET /admin/databases/{pool}/backup`), là où le
  serveur dispose de `pg_dump` ; dans l'image Docker, `./liberty backup` reste le moyen. Un bouton **Supprimer**
  supprime une base de son serveur, son nom tapé pour confirmer, les sessions ouvertes dessus terminées
  (`POST /admin/databases/{pool}/drop`) ; ses comptes et ses pools sont conservés. Les bases propres à Liberty — celles
  du pool `default` et des comptes, de l'historique des tâches, des notifications et des paquets de modifications — ne
  sont jamais proposées, et le serveur les refuse.
- **Une nouvelle base depuis Paramètres → Pools.** *Nouvelle base…* crée, sur un serveur PostgreSQL atteint par un pool
  existant, la base, son compte propriétaire et, si demandé, un compte en lecture seule (connexion, lecture de toutes
  les tables, celles à venir comprises), puis ajoute le pool au brouillon avec son mot de passe chiffré
  (`POST /admin/config/pools/create-database`, `liberty.connectors.provision`). Un compte ou une base existants sont
  conservés, leur mot de passe mis à jour.
- **Une table déclarée dans la configuration.** Une table d'un connecteur peut porter sa `structure` (colonnes : type,
  taille, clé, obligatoire, valeur par défaut, élément du dictionnaire ; index), éditée dans la nouvelle étape
  *Structure* de la table : *Vérifier* dit ce qui manque à la base, *Appliquer* crée la table ou ajoute ce qui manque —
  une colonne, une taille plus grande, une colonne rendue facultative, un index — et refuse, en disant pourquoi, ce qui
  perdrait des données (une colonne réduite, un type changé, une clé changée) ; une colonne que la base a et que la
  structure n'a pas est conservée. *Lire depuis la base* remplit la structure d'une table existante. `liberty-admin
  migrate` (et donc `liberty-ops upgrade`) applique aussi les tables déclarées. Un fichier (xlsx / csv) peut être chargé
  dans la table depuis la même étape : toutes ses lignes ou aucune. Une table qu'une application possède — déclarée
  dans ses modèles (`plugins/<app>/db`, nomasx1 / nomajde) — y montre ces colonnes, en lecture seule, l'application
  nommée : sa mise à jour les modifie (`GET /admin/config/tables/owned`, `liberty.app_schemas`).
- **Une longue requête peut être arrêtée.** La lecture d'un écran de données affiche un bouton *Arrêter* pendant
  qu'elle tourne ; fermer l'onglet ou quitter la page l'arrête aussi : le serveur annule désormais la requête dans la
  base quand le navigateur s'en va (elle continuait jusqu'à sa fin).
- **Interfaces : un petit ETL dans Liberty Next → Construire.** Une interface lit une source — une table et ses
  jointures, les colonnes et lignes à prendre, ou une requête à soi — dans un pool, transforme chaque colonne par une
  règle ou pas du tout (espaces, casse, valeur fixe, valeur par défaut, colonnes jointes, partie d'un texte,
  remplacement, valeurs transposées, date JD Edwards, décimales implicites, nombre ou date lus d'un texte) et l'écrit
  dans une table d'un autre pool : ajoutée, en remplaçant ses lignes, fusionnée sur des clés — en une transaction, la
  table créée à partir de la correspondance si elle manque — ou supprimée et recréée à chaque exécution (jamais une
  table propre à Liberty ni une table que déclarent les modèles d'une application). Une table se choisit par son schéma — ceux du pool
  d'abord, `#SCHEMA.<CLÉ>#`, si bien qu'une interface JD Edwards suit l'environnement comme une requête — avec ce
  qu'un connecteur du pool en dit ; les colonnes de la source sont proposées dès qu'elle est complète, et la
  *Correspondance automatique* associe les colonnes de même nom. Chaque valeur est écrite comme sa colonne la prend
  (un nombre dans une colonne texte sous forme de texte ; un texte gardé tel que lu, espaces de tête compris) ; une
  table créée pour une simple copie prend ses types de colonnes des lignes lues. Le studio la dessine en flux (source → jointures →
  transformation → cible), donne un aperçu des lignes transformées sans rien écrire, et l'exécute (`interfaces.toml`,
  `[interfaces] config_path` ; `/admin/config/interfaces/parsed`, `/admin/interfaces/preview|run` ;
  `liberty.etl.interfaces`). Une tâche nomaflow exécute des interfaces selon un planning avec le nouveau type d'étape
  **interface**.
- **La page des tâches range une tâche sous l'application qu'elle nomme.** Son champ *Applications* décide désormais ;
  les étiquettes et le préfixe de l'id seulement quand elle n'en nomme aucune (une tâche à qui l'on donnait une
  application après sa création restait sous Framework).

## 7.0.103 — 2026-11-29

- **Une table rechargée par une tâche est analysée aussitôt (PostgreSQL).** `liberty.etl.copy_query_to_table` — la
  copie en masse des étapes de collecte — lance `ANALYZE` sur sa cible après l'avoir chargée. Tant que l'autovacuum
  n'y était pas passé, l'étape suivante était planifiée sur les comptes d'avant (une table vidée puis remplie semblait
  vide), et une jointure pouvait tourner plusieurs minutes ; annuler et relancer « réglait » le problème parce que
  l'autovacuum était passé entre-temps. De même pour les instructions qui remplissent une table dans la base
  (`liberty.etl.run_query`, un `INSERT … SELECT` : les droits de sécurité, la séparation des tâches, les menus) :
  après une insertion, la table est analysée quand le planificateur la croit vide (tronquée, jamais analysée) ou que
  l'insertion seule dépasse ce qu'il en croit — une fois quand une étape remplit une table rôle par rôle, pas à chaque
  rôle.

## 7.0.102 — 2026-11-29

- **`./liberty upgrade` garde une seule image de retour arrière.** Chaque mise à jour étiquetait l'image qui tournait
  avant elle (`rollback-<stamp>`) sans jamais retirer les anciennes : un serveur mis à jour chaque semaine en
  remplissait son disque, et une mise à jour ne pouvait plus télécharger. Seule la plus récente reste — celle vers
  laquelle `./liberty rollback` revient.
- **`liberty-admin migrate` (donc chaque mise à jour) répare le schéma d'une application même sans révision en
  attente.** Il passait l'application dans ce cas ; mais une révision enregistrée sans avoir tourné (une base reprise
  de la v1, un `--stamp` au-delà de ce qui a réellement tourné) laissait sa table manquante pour de bon — *relation
  "jde_sec_rows" does not exist*. La mise à jour de l'application tourne désormais toujours : elle crée une table qui
  manque et ajoute une colonne qui manque, et ne fait rien sur une base à jour (« up-to-date », rien de journalisé).
- **`liberty-ops status` : un `/ready` auquel répond une page le dit en une ligne** — son code HTTP et son titre
  (« an HTML page: not this server's answer »), et non la page entière (celle d'erreur d'un proxy, Squid, remplissait
  l'écran).

## 7.0.101 — 2026-11-29

- **Une tâche clonée ne tourne plus avec l'originale.** Ses planifications passaient à la copie, et une planification
  se déclenche que la tâche soit activée ou non : la copie tournait en même temps que la tâche d'origine. Un clone n'a
  désormais aucune planification.
- **Supprimer un préréglage supprime les planifications qui l'utilisent**, et la confirmation les nomme. Elles
  restaient, nommant un préréglage que la tâche n'avait plus, et la tâche ne pouvait plus être enregistrée.
- **Planifier une tâche : « Seulement au lancement manuel » n'est plus proposé.** Une planification dit quand la tâche
  tourne ; ce choix ne pouvait pas être enregistré. Une tâche lancée seulement à la main est une tâche sans
  planification.
- **La tâche du rapport d'utilisation de la licence reste celle du framework.** L'éditeur des tâches la liste avec les
  autres, et enregistrer n'importe quelle tâche l'écrivait dans `jobs.toml`, une copie qui survivait ensuite à la
  définition du framework. Elle n'est écrite que si elle a été modifiée (mise en pause, planification déplacée…).
- **Les étapes SQL suivent l'environnement.** Une étape `sql_query` ou `sql_copy` dont le connecteur porte sur
  plusieurs bases tourne désormais dans l'environnement de la tâche (celui de la tâche, ou choisi par qui a lancé
  l'exécution) quand c'est l'un des pools du connecteur, comme les connecteurs d'une fonction le faisaient déjà ;
  elles tournaient sur la base par défaut du connecteur quoi que dise la tâche. Le `pool` d'une étape l'emporte
  toujours.
- **`sql_copy` : un schéma tel que le pool le nomme.** `schema = "#SCHEMA.CTL#"` est le nom que lui donne le pool,
  au lieu du nom d'une installation écrit dans la tâche.
- **Une fiche en lecture seule s'intitule « Consulter », non « Modifier ».**
- Aides mises à jour : ce qu'une mise à jour de l'application garde d'une tâche, la recherche des tâches (le nom
  aussi), le bouton pause du tableau de bord (toutes les planifications d'une tâche).
- **Plans de bascule : un commentaire sur une tâche pendant une exécution.** La comparaison des exécutions liste les
  commentaires des tâches comme leçons, mais le suivi en direct ne permettait pas d'en écrire : chaque tâche de
  l'exécution a maintenant son commentaire, saisi pendant l'exécution. Un commentaire seul ne change pas qui a fait la
  tâche.
- **Plans de bascule : la carte d'un modèle nomme une reprise de données une fois**, et non une fois par objet.
- **Un rapport qui refuse dit pourquoi.** Le refus d'un rapport (aucune application choisie, une valeur qu'il ne
  peut pas utiliser) est rendu avec sa phrase (422), et non « report failed: ValueError: … ».
- L'aide de l'environnement dans l'éditeur des tâches cite les étapes SQL.
- **Une planification qui se lancerait sans un paramètre obligatoire est refusée.** Une planification active dont
  l'exécution laisse vide un paramètre obligatoire (`user_params` avec `required`) — celui de la tâche, de l'étape, de
  son préréglage et ses propres valeurs — échouait à chaque déclenchement. L'enregistrement, le bouton qui la reprend
  et la fenêtre *Planifier une tâche* disent désormais lequel ; une planification désactivée est enregistrée telle
  quelle, et un fichier enregistré avant se charge toujours.
- Français : Nomaflow dit *tâche* (plus de *job* ni de *traitement*) et *préréglage*, ses statuts s'accordent ; les
  prochaines exécutions sont datées dans la langue du lecteur ; *Planifier une tâche* nomme les tâches en français ;
  les durées des plans de bascule (*j*) et les libellés du suivi en direct ; le libellé *Pool* du choix de
  l'environnement est traduit.

## 7.0.100 — 2026-11-29

- **Lancer avec des paramètres : une application cochée est lancée seule.** Une tâche dont la valeur enregistrée
  n'était pas parmi les choix (`apps_id = 1` sur une installation dont les applications sont 10 et 11) gardait cette
  valeur cachée dans la sélection : cocher l'application 10 envoyait `[10, 1]`, et la tâche tournait pour 10, puis
  échouait pour 1. Une valeur sans case n'est plus comptée ni envoyée dès qu'une case est cochée.
- **Enregistrer Administrer → Application ne bascule plus les comptes sur le fichier.** Sur une installation dont le
  stockage des comptes vient de l'environnement (`LIBERTY_AUTH_BACKEND=db`, pas de `[auth] backend` dans `app.toml` —
  une installation pip / pipx), la page affichait la valeur par défaut `toml` ; l'enregistrer (la licence, par exemple)
  écrivait `backend = "toml"` dans `app.toml`, qui l'emporte sur l'environnement : au rechargement suivant, tous les
  comptes étaient lus dans un `auth.toml` vide et plus personne ne pouvait se connecter. La page affiche maintenant le
  stockage en vigueur, celui de l'environnement compris, et un enregistrement le conserve.
- **Plans de bascule : un nouveau planning.** Chaque section un titre avec son étendue en barre à crochets et le
  nombre de ses tâches faites ; chaque tâche une barre — fait, la part en cours, le reste à faire (revue et échec dans
  leur couleur) — avec sa durée et son responsable (ou son équipe) en initiales ; les liens vers ce qu'une tâche
  attend en flèches à angle droit ; un jalon en losange avec son moment ; les jours en bandes sous un axe à l'heure du
  navigateur ; *maintenant* en trait pointillé et la fin à tenir, ce qui la dépasse grisé ; une légende. *Mettre en
  évidence le chemin critique* estompe le reste. Resserrer / Ajuster / Élargir changent l'échelle (mémorisée) ; une
  barre ouvre sa tâche.
- **`liberty-ops backup` / `upgrade` ne s'arrêtent plus sur une demande de mot de passe.** Sur une installation
  PostgreSQL, la sauvegarde lançait `pg_dump` avec l'URL du pool par défaut, qui ne contient jamais le mot de passe
  (conservé à part, chiffré) : `pg_dump` le demandait et la mise à jour attendait. La sauvegarde transmet maintenant
  le mot de passe du pool (déchiffré avec la clé maître) et `pg_dump` ne demande plus rien — un mauvais mot de passe
  fait échouer la sauvegarde avec son message.

## 7.0.99 — 2026-11-29

- **Le framework seul s'ouvre sur son propre espace.** Sans application installée (une installation pip / pipx avant
  les applications sous licence, le framework seul), un superutilisateur voyait un menu vide : le choix de l'espace
  ne s'affiche qu'avec deux choix, et le premier choix allait à une application. Il ouvre maintenant l'espace Liberty
  Next (Construire, Administrer…), où se règlent la licence, les pools et les accès.
- **`liberty-ops status` derrière un proxy.** Le contrôle `/ready` passait par le `http_proxy` du shell quand
  `no_proxy` ne nommait pas `127.0.0.1` — la page d'erreur du proxy s'affichait en *NOT READY*. Il n'utilise plus
  jamais de proxy.

## 7.0.98 — 2026-11-28

- **Une installation pip / pipx fonctionne avec son seul environnement.** La page d'installation ne pouvait pas
  fonctionner : le serveur ne lisait `LIBERTY_JWT_SECRET` / `LIBERTY_MASTER_KEY` qu'à travers des lignes `${…}` d'un
  `app.toml` qu'une telle installation n'a pas ; `init-db` démarrait donc sans clé de signature ni clé maître et
  laissait le pool `default` vide (*Unknown pool 'default'*). Le serveur prend maintenant `LIBERTY_JWT_SECRET`,
  `LIBERTY_MASTER_KEY`, `LIBERTY_LICENSE_KEY`, `ANTHROPIC_API_KEY` et `LIBERTY_AUTH_BACKEND` (`db` = les comptes en
  base) dans l'environnement (ou un `NOM_FILE`) quand `app.toml` ne les définit pas ; une valeur définie dans
  `app.toml` reste prioritaire.
- **`init-db` n'a plus besoin des applications.** Il crée `connectors.toml` avec le pool `default` quand le fichier
  n'existe pas encore — le framework sans applications s'installe seul ; `liberty-apps install` ajoute ensuite ses
  connecteurs et garde ce pool. L'exécution qui a écrit le pool ne s'arrête plus sur *pool registry is closed*.

## 7.0.97 — 2026-11-28

- **Une installation pip / pipx a son interface web.** Le paquet PyPI contenait le serveur mais pas l'interface
  construite : une installation Python répondait à l'API et à `/ready`, mais `http://<hôte>:8000/` affichait
  `{"detail": "Not Found"}` — ni page de connexion, ni écrans. La publication construit maintenant l'interface dans le
  paquet (`liberty/static`), et le serveur la sert quand il n'y a pas de `frontend/dist` à côté de son répertoire de
  travail. Chaque installation et chaque `liberty-ops upgrade` sert l'interface de sa propre version. Docker et une
  copie des sources ne changent pas (leur `frontend/dist` reste prioritaire). La publication refuse un paquet sans elle.

## 7.0.96 — 2026-11-28

- **Plans de bascule : le démarrage d'une montée de version ou d'un projet, tâche par tâche — planifié, répété,
  exécuté en direct.** Une nouvelle page, `/cutover/<app>`, ouverte par une entrée de menu de type page : qui peut
  l'ouvrir lit les plans de l'application (`cutover:<app>`), qui peut la modifier les modifie et les exécute
  (`cutover:<app>:change`).
  - Un plan est créé depuis l'un des modèles que l'application fournit (`plugins/<app>/cutover/*.toml`) ou vide, puis
    il est le sien : phases avant la bascule, dans sa fenêtre, après ; sections et tâches en anglais et en français,
    chacune avec une équipe, un responsable, un type (manuelle, contrôle, job, go / no-go), une durée, ce qu'elle
    attend, une échéance, un statut.
  - La fenêtre est calculée depuis T0 : quand chaque tâche commence et finit, le chemin critique, si le plan tient
    avant l'heure de fin. Vue d'ensemble (chiffres, phases, équipes, ce qui demande attention, ce qui vient), tâches
    (recherchées, filtrées, modifiées à côté), planning, et le plan en runbook Excel.
  - Exécutions : une répétition sur un environnement inférieur, puis la bascule. Une exécution copie les tâches de la
    fenêtre et se suit en direct : l'horloge, l'avance ou le retard, la fin prévue d'après les durées réelles, ce qui
    peut commencer, Commencer / Fait / Échec / À revoir / Sauter, notes et journal. Quand une tâche est faite, les
    responsables des tâches qu'elle libère sont prévenus (boîte de réception, mail) s'ils sont utilisateurs de Liberty.
    Les exécutions se comparent au plan phase par phase, avec les leçons ; les durées réelles d'une exécution peuvent
    devenir celles du plan.
  - Gardés sur la base du framework, par application et par environnement (la base choisie).
  - Des plans d'exemple pour une démonstration ou un test : l'étape de job `liberty.cutover.samples:j_sample_plans`
    (`app`) crée un plan par modèle de l'application, sa bascule dans deux semaines, la préparation échue faite et une
    répétition en cours ; relancée, elle remplace seulement ses plans d'exemple.

## 7.0.95 — 2026-11-28

- **Jobs : un nom et une catégorie.** Un job était listé par son identifiant suivi d'une longue description, dans
  un seul groupe par application. Un job a maintenant un **nom** court (par langue) et une **catégorie** : la page
  Jobs montre, dans chaque application, les catégories dans l'ordre — Travail courant, Chargements de données,
  Analyses, Rapports, Supervision, Outils, Installation et maintenance, Démonstration — puis chaque job par son
  nom, son identifiant en dessous. *Installation et maintenance* et *Démonstration* s'ouvrent fermées ; une
  recherche ou un filtre montre ce qu'il trouve, fermé ou non. Les deux champs sont dans l'éditeur de job (la
  catégorie se choisit dans la liste, ou se saisit pour une des vôtres ; le nom a ses traductions) ; un job sans
  nom est listé par son identifiant, un job sans catégorie sous *Autres*. La page d'où un utilisateur lance un job
  montre aussi le nom.
- **Des réponses gardées pour chaque environnement.** Une réponse est gardée par environnement depuis 7.0.94, mais
  l'étape de job qui les prépare (`liberty.kept:j_keep`) ne gardait que celle de son exécution : une page ouverte
  sur une autre base relisait tout. L'étape accepte `every_pool_of = "<connecteur>"` et garde alors une réponse
  pour chaque base de ce connecteur ; un environnement illisible est signalé et les autres sont gardés. Une
  exécution qui a son propre environnement garde celui-là. La base principale du connecteur est toujours gardée
  comme une page la demande — un job dont l'environnement nommait la base principale par son nom gardait une
  réponse qu'aucune page ne trouvait.
- **Une planification est une chose à part entière.** Un job se lançait sur sa propre planification (activée par sa
  case *Activée*) et sur celle de chacun de ses préréglages : un préréglage était à la fois un jeu de paramètres et
  une planification, et une deuxième planification demandait un préréglage ou une copie du job. Un job a maintenant
  des **planifications**, chacune avec un **nom**, le **préréglage** avec lequel elle le lance (ou le job tel quel),
  ses propres valeurs des **paramètres partagés** du job, son **environnement**, quand elle se lance et si elle est
  **active** — autant que nécessaire (*Production chaque nuit*, *Test chaque semaine*), sans copie. Un préréglage
  n'est plus qu'un jeu de valeurs et d'étapes, choisi par son nom à la main, depuis une entrée de menu ou par une
  planification.
  - **Planifier un job**, une seule fenêtre : depuis la page Planification (chaque ligne ouvre sa planification),
    depuis la colonne *quand* de la page Jobs (ses planifications), depuis le bouton calendrier de chaque ligne de
    job (une nouvelle, le job déjà choisi), et depuis la nouvelle section *Planifications* de l'éditeur de job.
    L'éditeur de job perd ses champs Planification et Activée ; la page Jobs montre quand chaque job se lance au
    lieu d'un interrupteur Activé.
  - Les préréglages de l'éditeur de job se replient sur une ligne chacun — le nom et ce qu'il change —, ouverte
    d'un clic.
  - **Rien à refaire sur une installation.** Un fichier des jobs écrit avant est lu comme il était : la
    planification propre d'un job devient une planification au nom du job (désactivée si le job l'était), un
    préréglage planifié une planification du même nom qui le lance. L'historique des exécutions, les contrôles des
    planifications manquées et des échéances, la fusion des mises à jour (les planifications restent celles de
    l'installation) et l'import d'un paquet de déploiement suivent les planifications.
- **`:LIBERTY_POOL` dans une requête.** Une application qui garde ses propres lignes par environnement d'un autre
  connecteur (un historique du système qu'elle lit) nomme cette variable dans ses requêtes : le serveur lui donne
  l'environnement choisi dans la page — vide pour la base principale — quoi qu'envoie l'appelant.
- **Une liste déroulante ouverte avant l'arrivée de ses valeurs dit qu'elle charge.** L'indicateur n'était que sur
  le champ fermé : ouverte tôt, une longue liste montrait un panneau vide jusqu'à son arrivée, comme si rien ne venait.
- **« Ouvrir en tableau » est un vrai tableau.** La liste qu'une liste déroulante ouvre en tableau n'avait que la
  recherche et les filtres de la liste déroulante. Elle est maintenant dessinée avec la grille commune de
  l'application : un filtre par colonne (une liste de valeurs à choisir pour une colonne à filtres), le tri par
  un en-tête, le regroupement, les colonnes affichées, la pagination.
- **Un paramètre de job peut lister les bases ou les connecteurs.** Deux nouvelles sources pour les choix qu'un
  utilisateur fait en lançant un job (éditeur de job → *Ce que l'utilisateur peut régler au lancement*) : **Les bases de
  données** (toutes, ou celles d'un connecteur) et **Les connecteurs** (tous, ou seulement les SQL ou les API).

## 7.0.94 — 2026-11-28

- **Les pages d'une application suivent le pool choisi.** Un connecteur qui travaille sur plusieurs bases (une par
  environnement) était suivi par les requêtes des écrans et par les connecteurs API, pas par les fonctions des
  applications : une page lisait la base principale du connecteur quel que soit le choix. Une fonction reçoit
  maintenant chaque connecteur de ce type lié au pool choisi sur la page (ou nommé par l'étape du traitement) ; un
  pool qui n'est pas l'un de ceux du connecteur le laisse sur sa base principale. Une réponse conservée pour une
  page l'est par pool, et une page ouverte repart quand un autre pool est choisi. Le Data Explorer et les rapports
  suivent aussi le pool choisi. Une page peut demander quel pool est choisi (`sdk.pool()`, contrat de page version
  10), pour séparer ce qu'elle garde dans le navigateur.
- **Un connecteur API à plusieurs serveurs suit la base principale.** Sans pool choisi, les connecteurs SQL lisent
  leur base principale alors qu'un connecteur API avec un serveur par environnement appelait son propre serveur —
  un autre environnement quand son `pool` n'était pas cette base principale. Il appelle maintenant le serveur de la
  base principale du côté SQL ; le journal le dit au démarrage quand les deux diffèrent.
- **Un traitement a son environnement.** Les étapes de fonction, de rapport et d'API d'un traitement travaillent sur
  le pool de l'étape quand elle en nomme un, sinon sur celui du traitement (**Environnement**, nouveau sur le
  traitement), sinon sur le pool choisi sur la page d'où le traitement a été lancé ; une exécution planifiée sans
  rien de cela lit la base principale de chaque connecteur, comme avant. Un traitement se copie pour un second
  environnement en renseignant ce seul champ, au lieu de celui de chaque étape. L'historique des exécutions dit
  pour quel environnement chaque exécution a tourné (dans la liste et dans le détail).
- **La liste des pools nomme la base principale.** Le premier choix s'appelait « Défaut » et la base principale
  apparaissait une seconde fois sous son nom ; elle est maintenant listée une fois, sous son nom.
- **Une mise à jour des applications garde les bases d'un connecteur.** *Base de données* et *Autres bases* d'un
  connecteur SQL sont le choix de l'installation, comme les pools eux-mêmes : une mise à jour des applications
  (`--force-config` compris, ou la première après la 7.0.58) rafraîchissait le connecteur et remettait la base
  livrée, en perdant les autres.

## 7.0.93 — 2026-11-27

- **Un nom de schéma que la base n'a pas à définir.** Un connecteur peut déclarer un nom de schéma facultatif
  (*Noms de schéma facultatifs*, `schema_defaults` : `UDO_SEC = "SY"`) : `#SCHEMA.UDO_SEC#` vaut alors le `UDO_SEC`
  du pool quand le pool en définit un, et son `SY` sinon — les liens de base suivent la même règle. Pour une table
  qui se trouve dans sa bibliothèque habituelle sur la plupart des installations et ailleurs sur quelques-unes :
  les requêtes la nomment une fois, et seule l'installation qui diffère ajoute une ligne à son pool.

## 7.0.92 — 2026-11-27

- **L'en-tête d'un écran est celui de l'écran.** Le titre d'un écran de données venait de la description de la table
  de la requête dans le connecteur ; c'est maintenant la description de l'écran lui-même, dans la langue de
  l'utilisateur, et celle de la requête seulement quand l'écran n'en a pas.
- **Le sélecteur de fonctions propose la fonction du framework.** `liberty.kept:j_keep` — l'étape de traitement qui
  conserve la réponse d'une page — est listée avec les fonctions des applications, et n'est plus signalée « vérifiez
  le nom » une fois saisie.

- **Écritures et filtres sur SQL Server et Db2.** Avant une écriture, les valeurs vides deviennent un blanc ou un
  zéro pour les colonnes qui refusent NULL, et une valeur est complétée à la largeur d'une colonne fixe : les types
  des colonnes étaient lus dans le catalogue d'Oracle quelle que soit la base, donc sur SQL Server ou Db2 cela était
  ignoré avec un avertissement. Chaque base est maintenant interrogée par son propre catalogue (une table SQL Server
  nommée avec sa base comprise) ; Oracle reçoit l'instruction qu'il a toujours reçue. Un filtre *contient* /
  *commence par* / *finit par* sur une colonne s'écrit pour SQL Server à sa façon (il joint les textes par
  `CONCAT`) ; rien ne change pour les autres bases.
- **Le Data Explorer sur SQL Server et Db2.** Un modèle dont les données sont sur SQL Server ou Db2 échouait sur un
  filtre de texte (*contient*, *commence par*, *finit par*), sur un champ calculé qui joint des textes, compte des
  jours ou lit l'année, le mois ou le jour d'une date JD Edwards, et sur *Tester* d'un champ calculé. Chacun s'écrit
  maintenant comme cette base le prend ; sur SQL Server une page de lignes place aussi les valeurs vides là où les
  autres bases les placent, pour qu'une page contienne les mêmes lignes partout. Pour Oracle, PostgreSQL et SQLite
  rien d'autre ne change que le point suivant. Une chose diffère par nature : sur SQL Server `length()` d'une
  colonne à largeur fixe compte le texte sans ses blancs de fin (Oracle et Db2 comptent la largeur de la colonne).
- **Une date JD Edwards laissée vide n'est pas une date.** Un champ calculé qui lisait l'année, le mois ou le jour
  d'une date JD Edwards, ou comptait des jours à partir d'elle, faisait refuser toute la requête par Oracle (et
  PostgreSQL) dès qu'une ligne avait la date vide (0). Sur toutes les bases, une telle ligne n'a maintenant
  simplement pas de valeur à cet endroit.

## 7.0.91 — 2026-11-27

- **Licence : une application, l'autre, ou toutes.** Une clé de licence peut nommer les applications qu'elle couvre
  (sa liste `apps` — ce que vend une offre de l'outil de licences) ; une clé qui n'en nomme aucune les couvre
  toutes, comme avant. Une application que la clé ne couvre pas n'est plus seulement « non chargée » : rien d'elle
  n'est proposé — son menu, ses pages, ses fonctions (appelées par leur nom : refusées avec « la licence ne couvre
  pas l'application »), ses traitements, ses modèles de l'Explorateur, ses rôles prédéfinis, ses outils de
  l'assistant, et les entrées du menu d'une autre application qui ouvrent une de ses pages. Deux réglages disent ce
  qui appartient à quoi. Un connecteur a **Sert les applications** (`applications`) : un connecteur qui est une
  partie d'une application (ses services, une seconde base) suit la licence de cette application, et une
  application sous licence dont une autre lit les données reste chargée pour elle, sans être proposée elle-même. Un
  traitement a **Applications** : il est listé, planifié et exécuté quand la licence couvre l'une d'elles ; un
  traitement qui n'en nomme aucune est toujours proposé. Un changement de licence déplace les traitements aussitôt.
  Le tableau de bord technique montre l'offre et les applications couvertes.

- **Les actions d'ouverture d'un formulaire s'exécutent aussi après Dupliquer.** *Dupliquer* transforme
  l'enregistrement en un nouveau dans le même formulaire ; les actions prévues à l'ouverture (`on_load`) s'exécutent
  maintenant pour cette copie — une valeur qu'elles vont chercher pour un nouvel enregistrement (un identifiant
  demandé à un autre système) est redemandée au lieu de rester vide. Et quand le formulaire s'ouvre sur un
  enregistrement existant, ces actions voient ses valeurs dès le départ : une action qui teste si un champ est vide
  ne répond plus oui sur un enregistrement en cours de modification.

- **Listes : une longue s'ouvre en tableau, et un paramètre peut en avoir une.** Toute liste déroulante longue
  (40 lignes ou plus) ou à plusieurs colonnes se termine par *Ouvrir en tableau* : une fenêtre avec le code, la
  description et chaque colonne sous son en-tête, la même recherche et les mêmes filtres, et la place de lire — sur
  chaque écran, formulaire, filtre et page d'application, sans rien configurer. Et un **paramètre** déclaré d'une
  requête ou d'un point d'accès peut nommer un **lookup du dictionnaire** : là où le paramètre se remplit — le
  formulaire de paramètres d'un écran, l'exécuteur HTTP, une étape de test — sa valeur se choisit dans cette liste au
  lieu d'être saisie, avec les colonnes et les filtres du lookup. *Ce qui restreint la liste* relie un paramètre de la
  requête du lookup à un autre paramètre (les UDO de la nature choisie, les colonnes de la table choisie) ou à une
  valeur fixe ; la liste attend le paramètre dont elle dépend. Une valeur absente de la liste peut toujours être
  saisie (une valeur capturée dans un test). Se règle dans la carte du paramètre de l'éditeur de point d'accès (*Liste
  où choisir*, *Connecteur du lookup*, *Ce qui restreint la liste*), et sur les paramètres d'une requête.

- **Rapport d'utilisation de la licence : une mise à jour ne ressemble plus à une nouvelle installation.** Quand les comptes
  sont tenus dans un fichier (le réglage par défaut), le rapport identifiait l'installation par son nom d'hôte — dans un
  conteneur, l'identifiant du conteneur, qui change à chaque recréation. L'outil de licence affichait donc un nouvel
  environnement après chaque mise à jour. L'installation garde désormais sa propre identité dans un fichier à côté du
  fichier des comptes (`.installation`) et c'est elle qui est envoyée. Elle change une dernière fois à cette mise à
  jour ; les lignes précédentes peuvent être supprimées dans l'outil de licence.

- **La vue d'ensemble de Liberty s'ouvre plus vite.** Ses chiffres d'intégrité cherchaient les requêtes inutilisées en
  relisant toute la configuration pour chaque requête — plus d'une seconde sur une installation complète avec un
  processeur rapide, plusieurs sur un petit serveur. La configuration est maintenant lue une seule fois pour toutes :
  environ un dixième de seconde pour la même réponse. *Rechercher les utilisations* et la page Intégrité s'appuient sur
  la même lecture et disent exactement ce qu'elles disaient avant.

- **Recherches : une liste peut masquer un code illisible.** Une recherche dont la valeur est un identifiant généré (un
  identifiant de tâche JD Edwards) affichait cet identifiant en premier, dans une large colonne, le nom tronqué à côté.
  Le nouveau réglage *Hide the code* de la recherche (Dictionnaire → Recherches) n'affiche que le libellé et les
  colonnes supplémentaires, triés sur le libellé — dans le formulaire, les cellules de la grille en modification et les
  filtres — et la grille démarre avec la colonne du code masquée (elle reste dans le choix des colonnes et dans un
  export de toutes les colonnes). La valeur enregistrée ne change pas.

- **Menus : une page peut nommer les écrans par lesquels elle travaille.** Une page livrée par une application peut lire
  et enregistrer par les requêtes d'un écran. Son entrée de menu peut maintenant lister ces écrans (*Screens the page
  works through*, sous Advanced) : qui reçoit l'entrée reçoit ce dont les écrans ont besoin — la lecture, et la
  modification avec le droit de modification de l'entrée — les écrans comptent comme atteints depuis le menu,
  *Rechercher les utilisations* liste l'entrée, et le contrôle d'intégrité signale un écran qui n'existe pas.

- **Pages d'application : le formulaire d'un écran s'ouvre depuis une page.** Le contrat de page (désormais version 8)
  gagne `sdk.Record` : une page ajoute ou modifie un enregistrement par le formulaire de l'écran — ses champs, ses
  règles selon les valeurs, ses recherches, ses valeurs par défaut, son enregistrement — sans renvoyer l'utilisateur
  vers l'écran : `<Record app screen mode="add" values={…} onClose onSaved />`.

- **Import : la liste de valeurs d'une ligne est la sienne.** Le contrôle de l'import demandait toute la liste de
  valeurs d'une colonne quand cette liste est restreinte par d'autres colonnes de la ligne (une tâche enfant par sa vue
  et son parent) : sur une grande table le contrôle ne finissait jamais. Une colonne de résultat dit désormais ce qui
  restreint sa propre liste (`lookup_param_binds`), et le contrôle demande la liste de chaque ligne — comme le
  formulaire.

- **Intégrité : un connecteur qui sert, ou que les tests appellent, n'est pas « inutilisé ».** Un connecteur API que
  rien dans la configuration ne nomme était signalé inutilisé même quand un de ses points d'accès est servi par une
  fonction ou une action partagée (il est là pour être appelé de l'extérieur) ou qu'une suite de tests l'appelle. Les
  deux comptent désormais comme une utilisation.

- **Pages d'application : l'import des écrans, un classeur Excel, les boutons de la grille** (contrat de page
  version 9). `sdk.Import` ouvre la fenêtre d'import des écrans depuis une page, pour un écran ou plusieurs (un classeur
  avec une feuille par écran) : mêmes modes, même contrôle des règles puis de la base, chaque ligne enregistrée par son
  écran. `sdk.workbook(nom, feuilles)` donne à l'utilisateur un fichier Excel de plusieurs feuilles. `sdk.Grid` gagne
  `toolbarEnd` (des boutons au bout de sa barre) et `noExport` (la page fournit son propre export).

- **Après une mise à jour, un navigateur ne garde plus l'ancienne application.** La page d'entrée de l'application était
  servie sans dire au navigateur de la redemander : un navigateur pouvait continuer à faire tourner la version
  précédente contre le serveur mis à jour pendant des heures — un nouveau bouton sans effet, ou faisant ce qu'il
  faisait avant. La page d'entrée est maintenant toujours revérifiée ; les fichiers de la construction gardent leur
  mise en cache.

- **Image : le pilote Db2 est le 3.2.8.** Le pilote IBM 3.2.9, avec lequel l'image était construite, n'est plus sur
  PyPI ; l'image installe maintenant le 3.2.8.

## 7.0.90 — 2026-11-25

- **Pools : *Tester la connexion* fonctionne sur un annuaire LDAP.** Le test répondait *required argument is not an
  integer* avant même d'interroger l'annuaire : le délai d'attente était donné au client LDAP en nombre décimal, ce
  qu'il refuse. Il est maintenant donné en secondes entières.

## 7.0.89 — 2026-11-24

- **Les cartes ne disparaissent plus sur une longue page.** Sur une page listant beaucoup de cartes (Performance, un tableau de bord, une
  revue), certains navigateurs laissaient des cartes en bandes vides qui allaient et venaient au défilement. Chaque
  carte portait un flou d'arrière-plan, qui en faisait une couche graphique à part ; ce flou ne montrait rien sur le
  fond uni de la page, il est donc retiré.

## 7.0.88 — 2026-11-24

- **Une page qui lit beaucoup s'ouvre tout de suite : le serveur conserve sa réponse.** Certaines pages livrées par une
  application lisent toute une plateforme, ou chaque utilisateur et chaque règle, avant de pouvoir s'afficher, et ce
  qu'elles montrent change quand une collecte s'exécute, pas pendant qu'on regarde. On peut désormais demander à la
  fonction derrière une telle page sa **réponse conservée** : ce qu'elle a répondu la fois précédente revient
  immédiatement, avec le moment du calcul — que la page affiche, pour qu'un chiffre ancien ne soit jamais pris pour le
  présent — et le bouton *Relire* de la page recalcule, aussi longtemps qu'il faut, et remplace la réponse pour tout
  le monde. Un traitement la prépare : l'étape `liberty.kept:j_keep` (`function = "module:j_fonction"`, les paramètres
  de la fonction à côté, `langs = "en,fr"` pour une réponse par langue) exécute la fonction et conserve sa réponse ;
  la première personne qui ouvre la page après la collecte de la nuit n'attend donc pas. Une réponse est conservée par
  fonction, paramètres **et périmètre de données** : ce qu'un utilisateur limité à certaines lignes a calculé n'est
  jamais donné à un autre périmètre, et la réponse d'un traitement va aux utilisateurs qui n'en ont pas. Le droit sur
  la fonction est vérifié avant toute lecture. Pour les pages des applications : `sdk.callKept(fn, params, refresh?)`
  (contrat de page version 7) ; pour le reste, `kept: "use" | "refresh"` sur `POST /api/plugins/run`. Une table,
  `ly2_kept_answer`, créée au démarrage à côté des comptes.
- Un pool sur Db2 ou sur un IBM i s'appelle `db2` / `ibmi` partout : une fois connecté, le pool prenait le nom que le
  pilote d'IBM se donne (`ibm_db_sa`, `sqlalchemy_ibmi`), et une requête écrite avec une variante par base sous `db2` ou
  `ibmi` retombait sur son texte par défaut. **Non exécuté sur un Db2 ni sur un IBM i : vérifié sur les noms seulement.**
- Supervision → Direct : le *Dépassement* d'un pool n'est jamais négatif (un pool avec moins de connexions ouvertes que
  sa taille affichait `-4/0`).
- Paramètres → Pools : les types qui ne sont pas un nom de produit (*Annuaire LDAP*, *Serveur HTTP*) sont aussi en
  français.

## 7.0.87 — 2026-11-23

- **Un pool peut pointer sur SQL Server, Db2 et un IBM i (AS/400).** Liberty ouvrait ses pools par des pilotes qui
  parlent asyncio seulement, ce que ne font ni le pilote Db2 d'IBM ni le pilote SQL Server simple. Un pool dont le
  pilote ne le fait pas tourne désormais dans des threads derrière la même interface — ce sur quoi tournaient déjà les
  pools Oracle *thick* — et les requêtes, les écrans, les traitements et les applications le lisent comme n'importe
  quel autre pool ; un pilote qui parle les deux (celui d'Oracle, celui de PostgreSQL) garde son chemin asyncio. L'image
  contient le pilote SQL Server, et celui de Db2 sur amd64 seulement (IBM n'en publie pas pour Linux arm64) ; ailleurs ils sont optionnels : `pip install 'liberty-next[mssql]'` (SQL Server,
  `mssql+pymssql://` — rien d'autre à installer), `liberty-next[db2]` (Db2 pour Linux / UNIX / Windows,
  `db2+ibm_db://` — le pilote d'IBM n'a pas de paquet pour Linux arm64), `liberty-next[ibmi]` (Db2 for i, `ibmi://` —
  par ODBC : il faut aussi unixODBC et le pilote *IBM i Access ODBC Driver* d'IBM sur le serveur). Un pool dont le
  pilote manque dit lequel des trois installer au lieu d'une simple erreur d'import. Vérifié sur un SQL Server 2022 et
  un Db2 12.1 lancés en local ; **aucun IBM i n'était disponible : le chemin `ibmi` n'est pas testé.**
- L'image prend toujours les derniers correctifs de sécurité des paquets système : l'étape qui les met à jour était
  reprise du cache de construction, et un correctif publié par Debian après ce cache manquait (l'analyse de l'image à la
  publication le refusait).
- Configuration → Pools : *SQL Server* part du pilote qui ne demande rien d'installé (`mssql+pymssql` ; celui par ODBC
  reste proposé), et *Db2* et *Db2 for i (IBM i, AS/400)* sont des types de base à part entière, avec leur port
  habituel. *Tester la connexion* envoie à Db2 la seule instruction qu'il accepte (`SELECT 1` n'y veut rien dire).

## 7.0.86 — 2026-11-23

- **Installation Docker : le mot de passe de l'administrateur est donné chaque fois que l'installation crée le compte.**
  La fin de `./install.sh` n'affichait le mot de passe que si cette même exécution avait écrit le `.env`. Avec un `.env`
  déjà présent et aucun compte encore — `./install.sh prepare` d'abord, une première exécution arrêtée avant le
  démarrage, des volumes de données supprimés à la main — elle disait *password unchanged from the original install*,
  alors que le serveur venait de créer `admin` avec un mot de passe à lui, écrit seulement dans le journal du conteneur
  (et perdu quand l'installation des applications recrée le conteneur). L'installation lit maintenant ce que le serveur
  a fait : un compte créé par cette exécution est affiché avec son mot de passe, quel que soit celui qui l'a choisi ;
  un compte déjà présent est dit tel, avec la commande qui fixe un nouveau mot de passe — et un mot de passe n'est plus
  affiché pour un compte que cette exécution n'a pas créé.
- **L'ouverture de l'application n'attend plus les polices.** La page demandait ses polices à Google Fonts d'une façon
  qui retenait tout — rien d'affiché, l'application non démarrée — jusqu'à la réponse. Sur un réseau qui laisse le
  navigateur joindre Liberty mais pas Internet, et qui reste muet au lieu de refuser, la page restait blanche aussi
  longtemps que le navigateur attendait, à chaque ouverture : mesuré, 15 s de silence faisaient 15 s avant la page de
  connexion. Les polices sont maintenant demandées à côté de la page : elle s'affiche tout de suite dans la police du
  système et prend la sienne quand — et si — elle arrive.

## 7.0.85 — 2026-11-22

- **PostgreSQL : les connexions de Liberty ne compilent plus leurs requêtes (JIT).** PostgreSQL compile une requête
  qu'il croit lourde avant de l'exécuter, à chaque exécution. Sur les requêtes courtes des écrans, des recherches et
  des tableaux de bord, l'estimation est souvent fausse et la compilation coûte alors bien plus que la requête :
  mesuré sur une recherche, 145 ms de compilation pour 4 ms de travail — et des secondes sur un serveur à un seul
  processeur. Chaque pool PostgreSQL la désactive maintenant pour ses propres sessions ; rien ne change pour les
  autres utilisateurs de la base. Un pool qui veut le réglage de la base le dit (Pools → *Tuning* → *Let PostgreSQL
  compile queries*). Les collectes et les traitements passent par les mêmes pools : les lectures lourdes mesurées
  sont aussi rapides, ou plus rapides, sans elle.

- **Mise à jour des applications : un menu garde l'ordre livré.** Une nouvelle entrée de menu était placée à la fin
  de son menu, et un ordre livré de nouveau était ignoré. Quand personne n'a déplacé d'entrée sur la plateforme, le
  menu prend maintenant l'ordre de la livraison : une nouvelle entrée arrive là où elle a été placée, les entrées
  propres au client restent après celle qu'elles suivaient. Quand l'opérateur a déplacé des entrées, son ordre est
  conservé comme avant, et une nouvelle entrée va dans son dossier, après celle qu'elle suit dans la livraison.
  `--force-config` prend l'ordre livré comme il prend le reste. Le rapport de fusion dit quels menus ont été
  remis en ordre.

- **Supervision → Direct : plus aucun tableau n'est coupé.** Les quatre panneaux (pools de bases de données,
  utilisateurs connectés, verrous d'enregistrements, exécution) se partageaient la largeur à parts égales, et le
  tableau des pools — cinq colonnes — était plus large que son quart : sa dernière colonne était coupée. Chaque
  panneau prend maintenant la place dont son contenu a besoin et ils passent à la ligne quand elle manque ; un pool
  pas encore ouvert le dit sur une seule ligne ; un tableau encore trop large pour une fenêtre étroite défile dans
  son panneau.

## 7.0.84 — 2026-11-22

- **Configurer sans connaître le fichier derrière** — ce qu'un consultant rencontrait en construisant une
  application :
  - **Une configuration qui ne peut pas être enregistrée dit quel objet et quel champ**, avec les mots des
    éditeurs, et **Ouvrir** y conduit ; un enregistrement refusé ne ferme plus le concepteur et ne le remplace
    plus par le message. Les traitements et les menus sont vérifiés avant l'envoi (une étape sans ce sur quoi
    elle agit, une entrée qui n'ouvre rien, un identifiant utilisé deux fois).
  - **Les formulaires générés ont des libellés clairs** (« Dictionary item », « Kind of field ») et une phrase
    d'aide courte, l'explication longue derrière *more*.
  - **Le type de champ d'une colonne est un seul choix en clair**, avec le seul champ dont ce type a besoin ;
    *une liste lue dans une table* se crée en une étape depuis la colonne.
  - **Des réglages sans champ en ont un** : valeurs fixes d'une entrée de menu, nom de l'application, accueil
    par rôle et licence d'un connecteur d'API, questions d'un service et libellés de ses entrées, valeur
    d'ouverture d'un filtre de tableau de bord, options d'un graphique, entité d'Explorateur lue dans une table,
    titre d'un modèle et ce qu'il livre, délai / exécution par défaut / environnement d'une étape, niveau de
    journal d'un traitement, préréglages (renommer, modifier, supprimer), valeurs de l'action d'une règle,
    formats, réglages PDF et choix des paramètres d'un rapport, nom d'une suite de tests, valeurs d'une étape
    après application, titres propres à un écran pour l'assistant.
  - **Les éditeurs nomment les objets par leur libellé** ; un nouvel écran, tableau de bord ou service reçoit
    un nom, son identifiant en est tiré ; les types d'étape, modes et événements sont dits en clair ; le panneau
    des rôles enregistre depuis l'en-tête et demande avant de perdre des modifications.
  - **Traitements : tables, fuseau horaire et destinataires se choisissent**, et la planification se dit en
    clair (toutes les N minutes ou heures, certains jours à une heure, une fois par mois). **Services : une
    étape choisit ses valeurs** parmi les entrées et les résultats des étapes précédentes.

- **La fiche ouverte en cliquant sur une ligne est bien celle cliquée** : sa clé est comparée exactement. Une
  autre fiche dont la clé contenait la première pouvait s'ouvrir — et être enregistrée.

- **Traitements : l'enregistrement n'échoue plus quand un autre traitement du fichier porte des réglages
  d'étapes communs.** **Rapports : un modèle avec un paramètre s'enregistre** (il répondait une erreur).

- **Traitements : une étape *notify* envoie dans la boîte de réception et par e-mail seulement.** Elle acceptait
  aussi un canal « action » qui n'y faisait rien (il appartient à une règle de notification : il lance la
  requête ou le point d'accès de la règle). Un traitement qui doit appeler un point d'accès a son étape pour
  cela.

- **Tests d'une application : un premier cas depuis un point d'accès.** *Cas depuis un point d'accès*, sur la
  page Tests, demande lequel et prépare le cas : une étape qui l'appelle avec les valeurs d'exemple de ses
  variables, et qui attend ce qu'il répond maintenant (au moins une ligne, ou les valeurs qu'il contient). Un
  point d'accès qui modifie des données n'est pas appelé : son cas arrive marqué comme écrivant. Rien n'est
  enregistré tant que la suite ne l'est pas.

- **Les modifications non enregistrées ne se perdent plus sans prévenir.** Une page qui contient des
  modifications non enregistrées — chaque éditeur des Paramètres et chaque fenêtre d'édition, un traitement en
  cours de modification, une grille en édition en masse, une fiche ouverte — le signale maintenant à
  l'application, qui demande avant ce qui les ferait perdre : **fermer l'onglet**, **fermer tous les onglets**,
  **changer de langue** (toutes les pages ouvertes sont redessinées), et le **navigateur** lui-même demande
  avant un rechargement ou une fenêtre fermée. Un changement d'application qui ferme des onglets laisse ouverts
  ceux qui ont des modifications non enregistrées. **Passer à une autre page ne demande rien non plus, parce
  que rien n'est perdu : la page garde son onglet** — y compris en mode onglet unique (`[ui] tabs_multi =
  false`, où la page ouverte la remplaçait) et quand le nombre maximum d'onglets est atteint (c'est le plus
  ancien onglet sans modification en attente qui se ferme). **Un onglet qui contient des modifications non
  enregistrées porte un point orange** : on voit où revenir. **L'éditeur de traitement est lui aussi un
  onglet** (un par traitement modifié, *Tâche · <id>*) : aller à la liste et revenir conserve ce qui a été
  saisi, et son bouton *Retour* demande avant d'abandonner des modifications non enregistrées (il les perdait
  sans prévenir). Rien n'est demandé quand rien n'est en attente.
- **Une page fournie par une application dit à l'assistant ce que l'utilisateur regarde** — le contrat des
  pages (version 4) gagne `useAssistantContext(title, facts)` : un titre et quelques faits en quelques mots
  (l'objet ouvert, l'onglet, un filtre — jamais de lignes ; les faits vides sont omis, les longs coupés, 20 au
  plus). La conversation l'affiche comme sa pastille habituelle, l'envoie avec chaque question tant que cette
  page est à l'écran, et propose les questions de départ que l'application déclare pour la page
  (`[ai.<app>.screens.<page>]` dans `ai.toml`). « Où est-ce utilisé ? » n'a donc plus besoin de nom sur une
  page, pas plus que sur un écran.
- **Relevé par la relecture de la documentation, corrigé.** Le réglage `empty_on` d'un point d'accès (les refus
  qui signifient « aucune ligne ») se saisit dans l'éditeur de point d'accès, avec les autres réglages des
  lignes. Une entité de l'Explorateur sur un point d'accès API avec lignes se choisit dans le formulaire de
  l'entité (les connecteurs API qui en ont un sont proposés à côté des connecteurs SQL). Le Studio ne dit plus
  « rien ne l'ouvre » d'un écran qu'une entité de l'Explorateur ouvre. La carte Authentification d'un
  connecteur API nomme *Chaque utilisateur sous son nom* et signale l'absence de clé de signature ; `{USER}`
  figure dans la liste des marqueurs de l'étape de notification.
- **Vocabulaire.** Ce que le menu appelle un *Service* s'appelle ainsi partout (le titre du concepteur, « Servi
  par un service » sur un point d'accès, les listes de paquet et de dépendances). Les textes restés en anglais
  dans une interface en français sont traduits : les états des traitements dans toutes les listes, le résumé de
  la rétention, les durées relatives (« il y a 4 min », selon la langue de l'interface), la carte Exécution de
  la page En direct, les familles de dépendances, le résumé d'une règle de périmètre de données, le statut d'un
  passage de tests, les mots du formulaire commun (ajouter, par défaut, oui / non, les variantes du champ SQL).
  Les aides ne parlent plus de v1, de v2 ni de phases internes ; l'aide d'une condition dit ce qu'elle teste
  quelle que soit la condition ; l'aide des événements renvoie à l'étape Actions. Termes français alignés
  (*Concepteur d'écran*, *périmètre*, *Modèle du corps*, *point d'accès*, *Paquets de modifications*, les
  modèles d'états). **La page de connexion ne propose l'authentification unique que là où elle est
  configurée**, avec une aide destinée à l'utilisateur. Le mot de passe, le jeton et la clé de signature d'un
  connecteur API ont le bouton afficher / masquer qu'a le mot de passe d'un pool.
- **Un écran, ses onglets et ses actions dans la langue de l'utilisateur.** Un écran gagne `l` (son libellé par
  langue : l'onglet, la liste des écrans) et `description_l` (son titre de page) ; une action gagne `l` (une
  entrée de menu de ligne, un bouton de barre d'outils ou d'onglet, une étape d'une chaîne). Le serveur les
  envoie déjà dans la langue de la requête (`fr-FR` se rabat sur `fr`). Les trois se saisissent dans le
  concepteur : ceux de l'écran sur sa première étape (*Ce qu'il est*, sous le libellé et sous la description),
  ceux d'une action dans son onglet *Traductions*, ceux d'un onglet dans les *Réglages de l'onglet* du
  concepteur de formulaire — avec les deux indicateurs qui retirent un onglet à l'ajout ou à la modification
  d'un enregistrement. **Les traductions des onglets d'un dialogue, présentes dans la configuration mais
  jamais appliquées, le sont maintenant.**
- **Tout texte donné dans une autre langue se saisit dans son éditeur — aucun n'est laissé au fichier.** Trois
  ne l'étaient pas. **Tableaux de bord** : le titre et la description d'un tableau de bord, les textes d'une
  carte (libellé, sous-titre, ligne secondaire, unité, libellé du nombre, note, le Markdown d'une carte texte,
  et la colonne à lire quand une requête en retourne une par langue), le libellé et la description d'un lien
  et le libellé d'un filtre montrent chacun un bloc *Dans les autres langues* sous le champ — laissé vide, le
  texte tel qu'écrit est affiché. **Enregistrer un tableau de bord depuis l'éditeur perdait son titre et sa
  description dans les autres langues, et une carte de liens ceux de ses liens : ils sont conservés.** **Les
  questions de démarrage de l'assistant** (Liberty → IA) : un sélecteur *Langue* montre les questions telles
  qu'écrites ou dites dans une langue (une liste laissée vide y reprend celle telle qu'écrite), pour
  l'application, ses écrans — et ses **rubriques**, les questions groupées que le chat montre en premier, qui
  n'avaient aucun éditeur. Le bloc est un composant partagé (`common/LocalizedTexts`, logique dans
  `services/localized.ts`), la logique du sélecteur est `services/aiStarters.ts` ; les deux testés.
- **Data Explorer : une analyse ou un tableau de bord enregistré se retrouve quel que soit son modèle.** Un objet
  est enregistré sous un modèle et la page listait ceux du modèle affiché : un objet enregistré ailleurs se
  retrouvait en essayant chaque modèle. **Rechercher**, à côté d'*Analyses / Tableaux de bord*, liste tous les
  objets enregistrés des modèles que l'utilisateur peut utiliser — les partagés et les siens — sous leur
  application et leur modèle ; la saisie réduit la liste (nom, description, audience, propriétaire, modèle ;
  casse et accents ignorés), et choisir une ligne l'ouvre, en passant à son modèle quand c'en est un autre. Le
  sélecteur de modèle dit ce que chaque modèle contient (« 8 analyses · 1 tableau de bord »). Une seule route
  derrière, `GET /api/explorer/saved` (pas de définition dans la liste : l'ouverture la lit).
- **Le serveur d'un connecteur API est un pool lui aussi.** Un pool dont l'URL commence par `http://` ou
  `https://` est un serveur HTTP (type *HTTP server* dans Liberty → Pools) : son adresse avec son compte, son
  mot de passe — ou son jeton quand le serveur en prend un —, la clé qui signe un jeton par utilisateur et son
  certificat, le contrôle TLS. Un connecteur API le nomme avec **Serveur** (`server`), et chacun de ses
  environnements aussi ; l'URL de base et les champs d'identification quittent alors le connecteur, qui garde
  COMMENT il s'authentifie et ses endpoints. Ce qui appartient à l'installation est en un seul endroit, et un
  connecteur livré par une application n'en porte rien : une mise à jour le rafraîchit quelle que soit
  l'adresse (une adresse littérale modifiée sur le connecteur le rendait « modifié », conservé tel quel). Un
  connecteur qui ne nomme aucun serveur fonctionne comme avant. Un pool absent, ou livré sans son adresse,
  n'arrête pas l'installation : l'appel dit quoi régler. *Tester la connexion* sur un tel pool dit que le
  serveur répond ; le Test du connecteur vérifie le compte.
- **Un annuaire LDAP est un pool — un seul endroit pour toutes les connexions.** Un pool dont l'URL commence par
  `ldap://` ou `ldaps://` est un annuaire : créé dans Liberty → Pools comme une base (type *LDAP directory* :
  serveur, port, DN de base ; son compte saisi tel quel — un DN de liaison, `DOMAINE\utilisateur`,
  `utilisateur@domaine` ; son mot de passe conservé comme celui de tout pool, `ENC:` ou `${ENV}`), et *Tester
  la connexion* fait une liaison. Ce qui lit un annuaire nomme le pool au lieu de porter un serveur et un
  compte : l'étape `ldap_sync` gagne **Pool d'annuaire** (son propre serveur / DN / mot de passe restent pour
  les tâches qui les ont), et le code d'une application demande `connectors.pools.directory(nom)`. Un pool
  d'annuaire n'exécute pas de SQL et le dit par son nom ; un pool de base à qui l'on demande un annuaire aussi
  (`liberty/connectors/directory.py`). `connectors.pools.where(nom)` dit où pointe un pool — serveur, port,
  base — sans son compte : ce qu'un rapport imprime d'un système.
- **Un champ peut proposer les pools de l'installation.** Nouvelle règle de champ **POOL** (entrée de
  dictionnaire ou colonne d'écran) : le champ est une liste déroulante des pools — tous, ou ceux qu'un
  connecteur peut utiliser quand la règle en nomme un — partout où une énumération est dessinée (grille,
  formulaire, filtre). Un réglage qui nomme un pool n'a plus à être tapé.
- **Les paramètres de lancement d'une tâche se saisissent dans l'éditeur de tâche.** Ce qu'un utilisateur peut
  régler en lançant une tâche depuis sa page de menu (`user_params`) s'écrivait à la main dans `jobs.toml` ;
  l'éditeur a maintenant *Ce que l'utilisateur peut régler au lancement* : par paramètre son nom, son libellé
  et le libellé dans les autres langues, l'étape destinataire, ses choix (saisie libre, liste fixe, lignes
  d'une requête, modèles Explorer d'une application, suites de tests), une valeur par défaut, obligatoire,
  plusieurs valeurs — et **Une exécution par valeur de** (`for_each`). Le **délai maximal** de la tâche y est
  aussi, avec sa **position dans l'installation** (`install_step`) et **Garder cette tâche telle quelle à la
  mise à jour** (`override`) : chaque réglage d'une tâche a désormais son champ. L'enregistrement écrit exactement ce qui a été chargé, plus la modification (`services/jobParams.ts`,
  testé).
- **Studio et éditeurs, corrigés.** Le Studio dit d'un écran « rien ne l'ouvre » selon la règle même de
  l'Intégrité (une navigation depuis un menu de ligne, un onglet d'un autre formulaire et une entité de
  l'Explorateur comptent, comme là-bas) ; un tableau de bord qu'une entrée ouvre n'est plus marqué « hors du
  menu » ; *Modifier le menu* s'ouvre sur l'application affichée ; la colonne Menu compte les entrées, comme la
  vue d'ensemble (les dossiers ne sont pas des entrées). **Les paramètres fixes d'une entrée de menu sont
  transmis** quand un écran, une requête ou un point d'accès s'ouvre depuis elle, et le type d'entrée *Lien*
  (`url`) est proposé dans l'éditeur. *Générer depuis la base* n'affiche plus « introspection impossible »
  pendant qu'il attend un filtre de table. L'étape d'état d'un traitement liste ses périodes par leur nom,
  les règles de notification nomment leurs canaux et leurs types de destinataires, les étapes de l'assistant de
  création d'écran sont traduites. La ligne d'un connecteur compte séparément requêtes, séquences et lookups.
- **Intégrité : un écran qu'une entité de l'Explorateur ouvre n'est pas orphelin.** Une entité de
  l'Explorateur qui nomme un écran ouvre une ligne de détail dans la fenêtre de cet écran : l'écran est atteint
  même quand aucun menu n'y mène.
- **Une page livrée par une application : une ligne de sa grille peut être ouverte** — le contrat de page
  (version 3) donne à `Grid` une fonction `detail` : chaque ligne reçoit un chevron, et ce que la fonction
  renvoie est dessiné sous la ligne (les dépendances d'un objet, une liste imbriquée).
- **Un connecteur API peut faire chaque appel au nom de l'utilisateur connecté** — un nouveau mode
  d'authentification, *Chaque utilisateur sous son nom (jeton signé)* (`auth_type = "user_jwt"`), à côté du
  compte de service. Liberty signe un JSON Web Token de courte durée qui nomme l'utilisateur sur le serveur et
  l'envoie en `Authorization: Bearer` ; le serveur fait confiance au certificat de la clé de Liberty, donc
  **aucun mot de passe de l'utilisateur n'est conservé nulle part**. Fait pour JD Edwards AIS (la confiance JWT
  externe du serveur HTML), utilisable avec tout serveur qui accepte un jeton signé. Le nom de l'utilisateur
  sur le serveur vient d'un attribut de l'utilisateur (`jde_user` par défaut, renseigné par un administrateur ;
  vide = le nom Liberty). Réglages, tous dans l'éditeur du connecteur : la clé de signature (le chemin d'un
  fichier PEM ou le texte PEM, `ENC:` accepté), l'attribut, le champ du jeton qui porte l'utilisateur (`sub`),
  la signature (RS256), l'émetteur, l'audience, la validité (300 s), le certificat facultatif dont l'empreinte
  va dans le jeton (`x5t`), et que faire quand aucun utilisateur ne
  peut être nommé — un traitement, un utilisateur sans l'attribut : refuser l'appel (le défaut), ou utiliser le
  compte de service. C'est un choix par connecteur : rien ne change pour un connecteur laissé sur son compte de
  service.
- nomaflow — **un traitement envoie son résultat à celui qui l'a lancé ; les nombres d'un fichier sont lus comme
  le fichier les écrit.**
  - Le destinataire d'une étape **notify** peut être `user:{USER}` : la personne qui a lancé l'exécution
    (« envoyez-moi l'export que j'ai demandé »). Une exécution que personne n'a lancée (une planification)
    laisse ce destinataire de côté, et une étape sans plus aucun destinataire n'envoie rien et le dit, sans
    échouer. `{USER}` remplit aussi l'objet et le corps.
  - Une étape **file load** a un nouveau réglage, *Nombres écrits en texte* (`decimal_separator`) : `.`
    (1,234.56) ou `,` (1.234,56) nomme le séparateur décimal du fichier, l'autre étant un séparateur de
    milliers. Le défaut, *détecter*, lit maintenant ce qui n'est pas ambigu — `1.234,56` et `1,234.56` donnent
    tous deux 1234.56 (le premier donnait 1.23456), et `1,000` dans une colonne de nombres ENTIERS donne 1000
    (il donnait 1) — et lit toujours un `1,000` isolé dans une colonne décimale comme 1 : nommez le séparateur
    quand un fichier écrit les milliers ainsi. Les cellules typées d'un tableur ne changent pas.
- **Liberty Next a une licence : la Business Source License 1.1** (`LICENSE`, `NOTICE`). Code source
  disponible, pas Open Source : libre de lire, copier, modifier et forker, et d'utiliser en production pour
  votre organisation et vos propres applications — les applications, la configuration et les plugins que vous
  construisez dessus sont à vous, y compris pour les vendre. Vendre ou revendre Liberty Next lui-même (ou une
  version modifiée), ou l'offrir en service hébergé payant, demande l'accord écrit de Nomana-IT. Chaque version
  devient disponible sous GNU AGPL v3 ou ultérieure quatre ans après sa sortie. Elle s'applique à partir de
  cette version ; les versions antérieures ont été publiées sans licence. Les applications de Nomana-IT
  (nomasx1, nomajde…) sont des produits distincts, sous leurs propres conditions. Les contributions passent
  par des forks et des pull requests, sous un accord de contribution (`CONTRIBUTING.md`, `CLA.md`).
- **Sécurité — connecteurs API : un paramètre ne peut plus détourner un point d'accès.** Les
  `{{paramètres}}` d'un point d'accès étaient remplacés comme du texte brut, dans le chemin et dans le corps.
  Un appelant ayant la permission sur un point d'accès pouvait donc atteindre un autre chemin du même
  connecteur (une valeur comme `../autre/service`), ou ajouter des champs à un corps JSON (une valeur
  contenant un guillemet) — la permission `api:<connecteur>:<point d'accès>` valait en pratique pour tout le
  connecteur. Désormais :
  - dans un **chemin**, une valeur peut ajouter des segments (`report/execute`) mais un segment `.` / `..`
    est refusé — écrit tel quel, encodé en pourcent ou avec une barre oblique inversée — `?` et `#` sont
    encodés, et une valeur ne peut pas donner l'adresse de l'appel ; l'appel est refusé avant tout envoi
    (pas même une demande de jeton) ;
  - dans un **corps JSON**, une valeur placée dans une chaîne (`"name": "{{NAME}}"`) est insérée comme
    contenu de chaîne et ne peut pas fermer cette chaîne. Une valeur déjà échappée par l'appelant est
    conservée telle quelle ; une valeur qui ne l'était pas (un chemin Windows, un saut de ligne, un
    guillemet) est maintenant échappée au lieu de produire un corps invalide. Un paramètre écrit hors
    guillemets (`{{BODY}}`, un nombre) reste inséré tel quel : c'est le choix de l'auteur ;
  - dans un **corps encodé en formulaire**, la valeur d'une paire `nom=valeur` est encodée et ne peut pas
    ajouter une paire (`&admin=1`) ; une valeur déjà encodée est conservée ; un paramètre seul (`{{BODY}}`)
    reste inséré tel quel ;
  - le **fichier d'une partie multipart** (`file=@…`) : quand les valeurs viennent d'un utilisateur — la
    route HTTP, une action d'écran, l'assistant, une règle de notification, une modification rejouée — le
    point d'accès doit nommer le dossier (`@/data/out/{{NAME}}`) et la valeur reste dans ce dossier ;
    `@{{FILE}}` est alors refusé, car la permission sur le point d'accès permettrait d'envoyer n'importe quel
    fichier du serveur. Une tâche ou un plugin donne toujours le chemin qu'il veut. Une partie fichier
    illisible donne maintenant un appel en échec avec sa raison, et non une erreur 500 ;
  - une valeur n'est plus relue pour y remplacer des paramètres (une valeur contenant `{{token}}` reste ce
    texte).
  Les points d'accès existants continuent de fonctionner : seuls changent les appels qui sortaient de leur
  chemin, produisaient un corps invalide, ou laissaient un utilisateur choisir le fichier envoyé.

- **Connecteurs API : un paramètre dit ce qu'il attend.** Un paramètre de point d'accès (ou de requête) avait
  un nom, un libellé et une valeur par défaut. Il a maintenant aussi un texte d'**aide** et un **exemple**,
  saisis sur une seconde ligne sous chaque paramètre dans l'éditeur du point d'accès, affichés sous les champs
  dans l'exécuteur HTTP et dans le volet de test de l'éditeur, et transmis à l'assistant IA avec le point
  d'accès. Un paramètre JSON n'est plus à deviner.
  Un paramètre qui n'a que quelques valeurs possibles les liste (**valeurs autorisées**, un troisième champ
  sur cette ligne) : c'est alors une liste déroulante là où il est renseigné, et un point d'accès le contrôle
  — une autre valeur est refusée avant tout envoi, et la casse est corrigée (`VIEW` → `view`).
  Un paramètre déclaré que l'appelant ne renseigne pas, ou envoie vide, prend maintenant sa valeur par défaut
  (vide s'il n'en a pas) ; il restait auparavant dans la requête sous la forme du texte `{{NOM}}`, ou
  remplaçait la valeur par défaut par rien.
  Les points d'accès du connecteur sont listés par ordre alphabétique, dans l'onglet Points d'accès — avec
  une zone de recherche (nom, libellé, chemin, méthode, description) dès qu'il y en a plus de cinq — et dans
  l'onglet Test.

- **Connecteurs API : créer un point d'accès à partir de ce que le serveur décrit.** Un point d'accès générique
  (« lancer n'importe quel état », avec du JSON pour tout ce qui dépend de l'état) est difficile à renseigner.
  Un connecteur peut maintenant déclarer des **générateurs** (`[[connectors.<nom>.generators]]` : un id, un
  libellé, une fonction de plugin) : l'onglet Points d'accès propose alors un bouton **Créer à partir de…** —
  on cherche l'objet, on répond à quelques questions (quelles colonnes, quelles options), et le point d'accès
  est écrit avec une variable nommée par entrée, son libellé, son aide et sa valeur par défaut. Il est ajouté
  non enregistré et ouvert, pour relecture et renommage avant d'enregistrer ; il a sa propre permission
  `api:<connecteur>:<point d'accès>`, ce qui permet d'autoriser à un rôle un état ou une orchestration, et non
  tous.
  Le générateur appartient à l'application (une fonction `j_` sous plugins/, appelée en trois étapes :
  `search`, `options`, `build`) ; le framework l'exécute sur le connecteur enregistré
  (`POST /admin/config/api/generate`, super-utilisateur) et valide le point d'accès construit. Les générateurs
  du connecteur se modifient depuis l'onglet Points d'accès.
  Un point d'accès généré retient ce à partir de quoi il a été créé : **Actualiser depuis le serveur**, sur le
  point d'accès, le reconstruit et montre ce qui change avant de l'appliquer — l'adresse, le corps, la liste
  des paramètres suivent le serveur ; votre nom, votre libellé, votre description et ce que vous avez écrit
  sur un paramètre conservé sont gardés. **Vérifier les générés** interroge le serveur pour chaque point
  d'accès généré et liste ceux qui ne correspondent plus. Les contrôles d'intégrité signalent un point d'accès
  généré dont le générateur n'est plus déclaré sur le connecteur.

- **Assistant IA : un point d'accès API qui modifie des données ne s'appelle pas comme un point d'accès de
  lecture.** Avec l'outil API activé (`[ai] api_tool`), `api_call` appelait tout point d'accès autorisé à
  l'utilisateur — un état soumis, une orchestration lancée — sans carte, sans `ai:write`, et en MCP sans
  `[ai] mcp_changes`. Un point d'accès indique maintenant qu'il **modifie des données** (une case à cocher
  dans l'éditeur du point d'accès, `writable = true` ; une étiquette « modifie des données » dans la liste) :
  - `api_call` le refuse et le liste avec `changes_data` ;
  - un nouvel outil, **`api_run`**, l'appelle — proposé quand `[ai] api_tool` et `[ai] write_tools` sont
    tous deux activés, à un utilisateur ayant `ai:write` et la permission du point d'accès
    `api:<connecteur>:<point d'accès>`. Dans le chat Liberty, il contrôle tout (le point d'accès, la
    permission, chaque valeur) et propose une **carte** ; rien n'est envoyé tant que l'utilisateur ne l'applique
    pas (`POST /ai/api-run`). En MCP il effectue l'appel, et demande `[ai] mcp_changes` ;
  - l'appel figure dans le journal d'usage comme les autres modifications faites par l'assistant.
  Un point d'accès non marqué est traité comme une lecture, comme avant : **marquez les points d'accès qui
  écrivent** sur vos connecteurs API.

- **Connecteurs API : un serveur qui répond 200 avec ses erreurs à l'intérieur.** Certains serveurs signalent un
  refus dans le corps d'une réponse réussie (un formulaire JD Edwards qui refuse un enregistrement répond 200
  avec une liste `errors`). L'appel était alors un succès pour Liberty : le volet de test l'indiquait, une
  action passait à l'étape suivante. Un point d'accès nomme maintenant ses **champs d'erreur** (chemins à
  points, dans l'éditeur du point d'accès) : quand l'un d'eux contient quelque chose, l'appel est un échec et
  son erreur est ce contenu (« Alpha Name Cannot Be Blank »). La réponse complète reste retournée. Les
  **champs d'avertissement** fonctionnent de la même façon sans faire échouer l'appel : leur contenu est
  rapporté avec la réponse (`warnings`), dans l'exécuteur HTTP, le volet de test et à l'assistant. Un chemin
  peut se terminer par un filtre sur les éléments d'une liste, `result.errors[errorLevel=1]`, pour un serveur
  qui place ses erreurs et ses avertissements dans une même liste.

- **Un écran peut lire un point d'accès API.** Un écran lisait une requête nommée d'un connecteur SQL, rien
  d'autre ; la réponse d'un point d'accès était du JSON dans l'exécuteur HTTP. Un point d'accès dont la réponse
  contient une liste d'enregistrements indique maintenant où elle se trouve — **Lignes** dans l'éditeur du
  point d'accès (`rows_field`), avec la correspondance entre les clés des enregistrements et les noms de
  colonnes (`row_map`), l'emplacement des titres de colonnes (`labels_field`) et de l'indicateur « il y en a
  d'autres » du serveur (`more_field`) — et un écran le désigne comme sa lecture : `connector` = le connecteur
  API, `read_query` = le point d'accès. La grille ne change pas : la même adresse sert les deux, avec les
  mêmes colonnes, les libellés de l'écran, puis du dictionnaire, puis les titres du serveur.
  Ce qui diffère d'une requête, par conception : les **filtres de l'écran sont les paramètres du point
  d'accès** (un filtre sur une colonne pour laquelle le point d'accès n'a pas de paramètre n'est pas proposé ;
  les opérateurs du panneau de filtres ne sont pas traduits) ; la **limite de lignes est celle du point
  d'accès**, plafonnée à nouveau par l'écran, sans pagination — l'écran signale un résultat tronqué quand le
  serveur indique qu'il y en a d'autres ; un point d'accès peut désigner le paramètre qui
  porte sa limite (**Paramètre du nombre de lignes**, `limit_param`) : l'écran le remplit alors avec son
  propre « Max lignes » et ne l'affiche plus comme une saisie ; les autres paramètres restent au-dessus de la
  grille (leur exemple en indication, leur aide en infobulle) sauf si une colonne filtre du même nom les place
  dans le panneau de filtres ; une valeur choisie dans une liste est envoyée sans ses blancs de remplissage ; le tri et le regroupement se font dans le navigateur sur ce qui a été
  retourné ; le **périmètre de données** de l'appelant s'applique aux lignes retournées, chaque règle avec son
  propre mode comme pour une requête. La permission est celle du point d'accès
  (`api:<connecteur>:<point d'accès>`), dans la route de la grille, le catalogue des écrans et les menus.
  **Enregistrer par des points d'accès.** Les requêtes de mise à jour, d'insertion et de suppression de
  l'écran peuvent désigner des points d'accès marqués « Modifie des données » : la grille et la fiche
  enregistrent comme toujours, et les valeurs de la ligne vont aux variables du point d'accès par leur nom (la
  valeur que la ligne avait au chargement sous `<COLONNE>_ORIGINAL`, comme pour une requête). Il faut la
  permission du point d'accès ; le `editable_when` de l'écran est appliqué ; ce que le serveur refuse (ses
  champs d'erreur) est l'erreur de l'enregistrement, avec les mots du serveur ; ses avertissements reviennent
  avec la réponse ; une valeur que le point d'accès extrait de sa réponse (`response_map`) revient dans la
  fiche, comme un numéro attribué par une séquence ; les règles de notification se déclenchent. Contrôlé par
  le rapport d'intégrité. L'assistant lit les lignes d'un tel écran avec `sql_query` (les paramètres du point
  d'accès sont ses seuls filtres ; les colonnes sensibles sont écartées comme pour une requête), et ses outils
  d'écriture passent par le même enregistrement.
  Pas sur un écran API : l'import de lignes, l'export de classeur configuré (l'export de la grille
  fonctionne), le résumé côté serveur, le miroir d'audit, les paquets de changements sur ses enregistrements,
  les règles d'écriture du dictionnaire (SEQUENCE, LOGIN, SYSDATE — le serveur décide), le Data Explorer.
  Deux choses qu'un enregistrement par une API demande, toutes deux en place : **les paramètres de l'écran
  accompagnent chaque enregistrement** (les valeurs avec lesquelles il a été lu, sous celles de la ligne —
  l'en-tête d'un formulaire de détail : le code produit et le type auxquels appartient une ligne de codes ;
  dans la grille, la fiche et l'enregistrement côté serveur), et **un paramètre peut être obligatoire**
  (« Obligatoire » dans l'éditeur du point d'accès) : un appel sans lui est refusé avant tout envoi, au lieu
  que le serveur prenne un blanc et agisse dessus.
- **L'application sur téléphone et tablette.** Sous 768 px : le menu est un tiroir ouvert par un bouton en haut à
  gauche, les boutons de l'en-tête ont leur ligne au-dessus des onglets (qui défilent), chaque boîte de dialogue
  est en plein écran, les marges des pages se réduisent — et **une grille s'affiche en liste** : chaque ligne une
  carte, chaque colonne une ligne « libellé · valeur », avec la recherche, la pagination, le menu de ligne et la
  modification en masse (le tri et les filtres d'en-tête restent un geste d'écran large). Un formulaire montre
  ses champs sur une colonne, ses onglets défilent. Au-dessus de 768 px rien ne change à la souris ; les
  éditeurs de paramétrage et la construction dans l'Explorateur restent des mises en page de bureau.
- Sur un téléphone, **la carte d'une ligne a un titre** : les deux premières colonnes côte à côte, en plus
  grand, puis quatre lignes, et « +N » ouvre le reste — une valeur vide ne donne pas de ligne, et un champ
  montré par son code et son libellé tient sur UNE ligne (le libellé en lecture, sa liste en modification en
  masse). Une colonne en décide autrement avec son nouveau réglage **Carte** (`card` : `title` = dans le titre,
  `show` = toujours une ligne, `hide` = jamais). Les filtres avancés prennent toute la largeur, le choix d'une
  période montre ses raccourcis sur une ligne au-dessus d'un seul mois, un champ ne fait plus zoomer la page
  sous iOS.
- **Sur une tablette en portrait** (768 à 1100 px), le menu est la barre d'icônes quel que soit le mode
  enregistré, ouverte par-dessus la page par son bouton (un doigt ne survole pas) et refermée en touchant
  ailleurs ; les boutons de l'en-tête prennent leur forme courte pour laisser leur place aux onglets.
- **Le menu a la largeur que vous lui donnez** : faites glisser son bord droit (180 à 460 px, retenu sur ce
  navigateur ; un double-clic rend la largeur par défaut). Et **le libellé d'une entrée de menu prend deux
  lignes** au lieu d'être coupé après quelques mots (son texte complet reste l'infobulle). La page d'un écran qui lit un point d'accès d'API porte le libellé de l'écran, et
  non la description du point d'accès (une phrase).
- Un écran sur un point d'accès d'API — **ses filtres avancés portent sur chaque colonne qu'il marque.** Un
  filtre n'était proposé que là où le point d'accès avait un paramètre de ce nom ; toute autre colonne marquée
  est maintenant filtrée sur les lignes renvoyées, avec les mêmes opérateurs que pour une requête (contient,
  égal, différent, commence / finit par, un intervalle) — et une colonne dotée d'une énumération ou d'une liste
  de valeurs y est une liste à choisir, cette liste pouvant elle-même lire un point d'accès. Un **paramètre à
  liste fermée de valeurs** (`choices`) est une liste déroulante au-dessus de la grille, et non un champ de
  saisie. (Un point d'accès dont le serveur plafonne les lignes est filtré dans ce qu'il a renvoyé.)
- Connecteurs API — **un paramètre nommé `username` ou `password` est celui du point d'accès, pas
  l'identifiant du connecteur.** `{{username}}` / `{{password}}` remplissent une demande de jeton avec les
  identifiants du connecteur ; un point d'accès qui DÉCLARAIT un paramètre de ce nom les recevait aussi quand
  il était laissé vide — un filtre d'utilisateur partait avec l'identifiant du connecteur (réponse : « aucun
  utilisateur »), et un mot de passe laissé vide aurait porté celui du connecteur. Un paramètre déclaré laissé
  vide est maintenant vide.
- Connecteurs API — **un serveur qui refuse quand il n'a rien à lister.** Le nouveau réglage « vide si »
  (`empty_on`) d'un point d'accès nomme les refus qui veulent dire « aucune ligne » — une partie de l'erreur du
  serveur (« no active users »), ou son statut HTTP (`404`) : l'écran montre alors une liste vide au lieu d'une
  erreur. Une erreur HTTP porte maintenant **les mots du serveur** quand les champs d'erreur du point d'accès
  les trouvent (« HTTP 500 — There are no active users… », et non un simple « HTTP 500 »). Et une liste qui
  n'est **pas là où le point d'accès le dit** (`rows_field`) est une erreur qui nomme ce que la réponse
  contient, au lieu d'un écran qui reste vide sans raison visible.
- Un serveur d'API injoignable est **dit avec son adresse** : « cannot connect to https://host:8999 — check the
  connector's base URL », là où le texte du pilote (« nodename nor servname provided ») ne nommait ni l'un ni
  l'autre.
- Un PDF demandé sur une machine où **la bibliothèque Pango manque** (WeasyPrint installé, `brew install pango`
  non fait) répond 503 avec ce qu'il faut installer, au lieu d'un 500 et d'une trace dans le journal.
- **Un écran lu par une requête peut enregistrer par les points d'accès d'un autre connecteur** — **Enregistre
  par** (`save_connector`, Écrans → Requêtes). L'écran garde sa requête, ses colonnes, son formulaire ; ses
  requêtes de modification / ajout / suppression nomment des points d'accès d'un connecteur API : l'enregistrement
  passe par l'application propriétaire des données (un formulaire JD Edwards : ses règles, ses valeurs par
  défaut, ses messages) et la lecture reste rapide. Une variable du point d'accès prend la valeur de la colonne
  de son nom, sinon de la colonne qui porte cet élément du dictionnaire — son `dd`, ou son nom sans le
  `dd_prefix` du connecteur (`ALPH` ← `ABALPH`) : aucune liste de correspondances à écrire. Tout ce qu'a
  l'enregistrement d'un écran reste vrai : la permission du point d'accès, `editable_when`, les règles de
  notification, la grille et le formulaire inchangés, le `screen_write` de l'assistant. L'intégrité, la
  recherche d'usages, le renommage et les packages suivent le connecteur d'enregistrement. Les actions
  d'enregistrement (`on_update`…) n'étaient pas le bon endroit : elles s'exécutent après un enregistrement que
  l'écran doit déjà savoir faire.
- Enregistrement par un point d'accès — **« non fourni » n'est pas « vide ».** Une colonne que l'écran n'envoie
  pas laisse la variable du point d'accès de côté (une fonction qui sert le point d'accès y reçoit `None` et ne
  touche pas au champ) ; une colonne envoyée vide est donnée vide — l'utilisateur l'a effacée. Avant, les deux
  arrivaient vides, et un champ que l'écran ne lisait pas aurait été effacé. Et pour une **modification** servie
  par une fonction, une colonne qui porte encore ce que la ligne avait au chargement est laissée de côté aussi :
  seul ce que l'utilisateur a changé est saisi (un formulaire recontrôle un champ ressaisi — JDE signalait un nom
  en double à chaque enregistrement). Un enregistrement **nomme aussi son
  écran** (`?_screen=&_app=`) : deux écrans qui enregistrent par le même point d'accès gardent chacun leurs
  règles et leurs colonnes.
- « Créer à partir de… » — **un générateur peut construire plusieurs points d'accès d'un coup** sans écran
  (`{endpoints: […]}`) : l'éditeur les ajoute tous à la liste.
- « Créer à partir de… » → un écran — **les points d'accès qui existent déjà** ne sont plus un refus : ils sont
  conservés tels quels (le nouvel écran les utilise) ou, sur demande, réécrits à leur place (`existing_endpoints`
  sur la route de création : `refuse` par défaut, `keep`, `replace`).
- Connecteurs API — **les points d'accès sous un titre.** Un point d'accès a un **Groupe** (`group`) :
  l'éditeur du connecteur range ensemble les points d'accès d'un même groupe sous ce titre, repliable, avec
  leur nombre ; la recherche y regarde aussi. Pour un connecteur qui porte les points d'accès de plusieurs
  applications ou sujets. Affichage seulement ; un point d'accès sans groupe reste en tête, comme avant.
- Connecteurs API — **un paramètre de requête vide peut ne pas être envoyé.** Un point d'accès dont les
  filtres optionnels passent dans la chaîne de requête les envoyait vides (`?instanceName=`) quand ils
  n'étaient pas renseignés, ce que certains serveurs refusent ou lisent comme un filtre sur rien. L'option
  « Ne pas envoyer un paramètre de requête dont la valeur est vide » de l'éditeur du point d'accès
  (`skip_blank_query`) n'envoie que ceux qui ont une valeur. Désactivée par défaut : les points d'accès
  existants ne changent pas.
- **Un générateur peut construire un écran entier.** « Créer à partir de… » écrivait un point d'accès. Le
  générateur d'un connecteur peut maintenant répondre par un écran : les points d'accès par lesquels il lit et
  enregistre, et l'écran lui-même. La boîte de dialogue demande alors l'application, l'identifiant et le titre
  de l'écran et s'il faut l'ajouter au menu, puis crée le tout en une passe validée (la route de l'Assistant
  d'écran, `POST /admin/assistant/scaffold`, qui accepte maintenant `endpoints`) : rien n'est écrit si quoi que
  ce soit est invalide ou si le nom d'un point d'accès est pris. Chaque point d'accès garde ce dont il a été
  construit : « Actualiser depuis le serveur » fonctionne dessus. Dans la liste, un point d'accès servi par une
  fonction affiche `FN` à la place d'une méthode.
- **Un point d'accès servi par une fonction.** Un seul appel HTTP ne peut pas tout faire : modifier une ligne
  qu'un serveur n'expose que par un formulaire, c'est la trouver, vérifier qu'il n'y en a qu'une, puis agir —
  plusieurs appels dans une session. Un point d'accès peut maintenant désigner une fonction du plugin d'une
  application (**Servi par une fonction**, `callable`) qui répond à la place d'un appel HTTP. Ses arguments
  sont les paramètres du point d'accès, ou l'objet JSON que donne le corps une fois ses `{{variables}}`
  remplies (arguments fixes et variables se mélangent, et la valeur d'un utilisateur reste dans sa chaîne) ;
  sa réponse est traitée comme une réponse — lignes, champs d'erreur et d'avertissement, champ et
  correspondance de réponse, « Modifie des données » — si bien qu'un écran, une action, un job ou l'assistant
  l'utilisent comme n'importe quel point d'accès. Seule une fonction découverte sous `plugins/` (`j_*`) peut
  être désignée ; une exception est l'échec de l'appel ; le rapport d'intégrité nomme un point d'accès dont la
  fonction n'est pas installée.
- **Un texte long garde ses lignes.** Une colonne au format Texte long (`textarea`) se saisissait dans une
  zone d'une ligne, dans la fiche comme dans le mode édition de la grille : ses retours à la ligne n'étaient
  pas affichés, et perdus dès que la valeur était modifiée. C'est maintenant une zone de plusieurs lignes dans
  les deux (celle de la fiche grandit avec le texte).
- **Une action de ligne dit ce qu'elle a fait.** Le message d'une étape `notify` dans une action du menu
  d'une ligne n'était écrit que dans la console du navigateur ; il s'affiche maintenant dans le bandeau d'état
  de la grille, comme celui d'une action de la barre d'outils.
- **Un champ de lignes `nom = valeur`, affiché en champs.** Un nouveau format, **Liste nom = valeur** (`pairs`) :
  dans la fiche, le texte est une liste de lignes nom / valeur (ajouter, retirer), le texte lui-même restant à
  un clic. Avec l'indication de colonne **`params_of`** — la colonne de l'écran qui nomme un point d'accès du
  connecteur de l'écran — il devient le formulaire de ce point d'accès : un champ libellé par paramètre
  déclaré, son aide en dessous, une liste pour ses valeurs fixes, la marque d'obligation ; un nom que le point
  d'accès ne déclare pas reste affiché. Pour tout écran qui garde les paramètres d'un appel à remplir.
- Une fiche ouverte depuis une autre fiche (la ligne d'une table imbriquée) **ne la déborde plus** : quand son
  contenu est plus haut que la fiche derrière, elle défile — son titre et son bouton Enregistrer restent
  visibles.
- `liberty.connectors.api_rows.answer_rows(endpoint, answer)` : les lignes de la réponse d'un point d'accès comme
  un écran les lit (`rows_field`, `row_map`), pour le code d'une application qui vérifie une réponse.
- **Un point d'accès servi par une action partagée — des étapes composées en un seul appel.** Un point d'accès
  d'API peut maintenant désigner une action partagée (**Servi par une action**, `action` ; elle se construit
  dans Paramètres → Actions) : ses étapes — requêtes, autres points d'accès, fonctions de plugin, conditions,
  boucles — s'exécutent sur le serveur et répondent comme UN point d'accès, qu'un écran, une action, un job,
  l'assistant ou un appelant extérieur utilise comme un autre. Les paramètres du point d'accès (ou l'objet JSON
  que donne son corps une fois rempli) sont les entrées de l'action (`INPUT.<nom>` ; une entrée non fournie
  prend la valeur par défaut de l'action) ; ce que l'action retourne (`return`) est la réponse, ses messages
  `notify` arrivent dans `messages` ; une étape en échec est l'erreur du point d'accès. **Elle s'exécute avec
  la permission du point d'accès** : qui détient `api:<connecteur>:<point d'accès>` exécute ses étapes, qui ne
  sont pas revérifiées pour l'appelant — un service composé s'accorde en entier, comme une orchestration. Le
  périmètre de données de l'appelant s'applique toujours à chaque requête. Une action qui appelle le point
  d'accès qu'elle sert est refusée ; le rapport d'intégrité nomme un point d'accès dont l'action n'est pas
  définie ; « Rechercher les utilisations » d'une action partagée liste les points d'accès qu'elle sert et son
  renommage les suit. Dans la liste des points d'accès, un tel point d'accès affiche `ACT`.
- **Une étape lit les lignes d'un point d'accès par nom de colonne.** Quand une étape `call_api` (dans une
  action d'écran ou une action partagée) appelle un point d'accès qu'un écran peut lire — qui dit où sont ses
  lignes (`rows_field`) et nomme ses colonnes (`row_map`) — elle récupère ces lignes : l'étape suivante lit
  `<étape>.first_row.<COLONNE>` et `<étape>.rows`, au lieu d'un chemin dans la réponse brute du serveur. Un
  point d'accès sans `rows_field`, ou avec un `response_field`, donne ce qu'il donnait. `POST /api/http/...`
  renvoie les mêmes lignes dans `rows`.
- **Le Studio — une application construite sans quitter la page.** Une nouvelle première page du menu
  Liberty, **Studio**. Choisissez une application : sa **carte** montre, côte à côte, son menu, ses écrans,
  les données que chaque écran utilise (requêtes et points d'accès) et les services que ses écrans appellent.
  Sélectionnez un élément et ce à quoi il est lié s'éclaire, les liens tracés d'une colonne à l'autre — une
  entrée de menu et l'écran qu'elle ouvre, un écran et ce qu'il lit, ce par quoi il enregistre et ce qu'il
  appelle, les écrans de sa fiche, un point d'accès et le service qui le sert — pendant que le reste s'estompe.
  Le panneau de droite dit ce qu'est l'élément et ce qui l'utilise, et **le modifie sur place** : le
  concepteur d'écran, l'éditeur de requête et le concepteur de service s'ouvrent par-dessus la carte et y
  reviennent (un double-clic sur un écran ou un service fait de même). Ce que rien n'utilise est montré comme
  tel : un écran qu'aucune entrée de menu ni aucune fiche n'ouvre, les requêtes et points d'accès de
  l'application qu'aucun écran n'utilise, une référence à ce qui n'existe plus. Une recherche resserre chaque
  colonne ; le résultat du contrôle d'intégrité est à un clic. `GET /admin/studio/map`,
  `GET /admin/studio/overview`.
  Une sélection suit les liens jusqu'au bout : une requête éclaire les écrans qui l'utilisent et leurs entrées
  de menu, une entrée de menu tout ce à quoi son écran mène. Un **point d'accès** se modifie aussi sur place
  (l'éditeur de la page du connecteur, dans une fenêtre), comme le **menu** et les **tableaux de bord** (leurs
  pages, ouvertes par-dessus la carte).
- **Les jobs et les points d'accès se modifient comme les services : le flux est l'espace de travail.**
  L'**éditeur de job** est maintenant le flux du job — le début, une carte par étape avec sa nature, son nom et
  ce qu'elle fait, la fin — avec ce qui est choisi modifié à côté : les champs d'une étape (la déplacer, la
  dupliquer, la supprimer s'y trouvent), ou le job lui-même au début (son planning, ses préréglages, ses
  reprises, ses alertes, ses paramètres). Un **+** sur un lien insère une étape à cet endroit (une étape ne
  pouvait s'ajouter qu'à la fin). L'**éditeur de point d'accès** montre un point d'accès en quatre temps — ce
  qu'il est → ses entrées → l'appel (la requête HTTP, ou la fonction ou le service qui le sert) → la réponse
  (où sont ses lignes, ses colonnes) — et les champs du temps choisi à côté. Un **paramètre** est une ligne
  (son nom, son libellé, sa valeur par défaut, « obligatoire ») qu'on ouvre pour modifier ses champs libellés,
  au lieu de deux rangées de cases sans libellé.
- **Une seule présentation pour les champs de tous les éditeurs.** Les champs d'un connecteur d'API, d'un point
  d'accès, d'un job et d'une étape de job portent maintenant leur libellé au-dessus du champ, comme une étape
  de service et le concepteur d'écran.
- **Tests : les tests de non-régression d'une application, dans le framework.** Une nouvelle page,
  Construire → **Tests**. Une suite désigne un connecteur d'API et contient des cas ; un **cas est dessiné
  comme un flux d'appels** — chaque carte le point d'accès appelé et ce qui est attendu, colorée par son
  dernier résultat — et ce qui est choisi se modifie à côté : le cas, ou une étape — son point d'accès (la
  liste du connecteur), ses paramètres dans le formulaire du point d'accès, ce qu'elle attend (l'appel
  fonctionne ou doit être refusé, un nombre de lignes, les valeurs de la première ligne par nom de colonne ;
  les chemins dans la réponse brute sous Avancé). **Remplir depuis la réponse** joue l'appel et propose ce
  qu'il faut attendre. **Jouer ce cas** / **Jouer la suite** vérifient les cas et les comparent à l'exécution
  de référence ; **Enregistrer la référence** garde ce que les étapes gardent (`keep`) ; un cas qui modifie
  des données est ignoré sauf si l'exécution l'autorise. Les suites sont des fichiers TOML
  (`<config>/tests/<suite>.toml`, empaquetés et versionnés avec la configuration), les dernières exécutions de
  chaque cas et la référence sont gardées à côté. `liberty.apptests` (exécution, stockage), `/admin/tests`.
  Né comme les tests JD Edwards de l'application nomajde ; rien n'y est propre à JD Edwards, et les points
  d'accès de n'importe quelle application se testent.
- **Résultats des tests.** Exploiter → **Résultats des tests** : combien de cas réussis, en échec, modifiés ou
  jamais joués, et par suite ses dernières exécutions en barres (la plus récente à droite) avec qui les a
  lancées et le temps pris, puis chaque cas avec ses derniers résultats en bande, sa dernière exécution, sa
  durée et ce qui a été trouvé ; un cas s'ouvre dans la page Tests. La vue d'ensemble montre les mêmes totaux
  et y mène. `GET /admin/test-results`.
- Le formulaire de lancement d'un job peut lister les suites de tests : `choices_from = "test_suites"` (ou
  `"test_suites:<connecteur>"`).
- **Les tests ont leurs propres permissions**, pour qu'une équipe fonctionnelle les utilise sans être
  administratrice : `tests:view` (les suites et les résultats), `tests:run` (les jouer) et `tests:edit` (les
  écrire) ; chacune inclut la précédente, un superutilisateur les détient toutes. Elles sont dans l'éditeur de
  rôles (Autres accès → Tests), et le menu d'une application peut porter les deux pages — `type = "page"`,
  `target = "/liberty/test-results"` ou `"/liberty/tests"` — montrées à qui détient `tests:view`.
- **Le menu Liberty, dans l'ordre où les choses se construisent.** Construire avait quinze entrées ; c'est
  maintenant **Construire** (Studio, assistant), **Données** (connecteurs, dictionnaire), **Écrans** (écrans,
  menus), **Logique** (services, tests, notifications, IA) et **Analyse** (tableaux de bord, graphiques,
  explorateur, modèles de rapport). L'intégrité ouvre le dossier Déployer : vérifier, puis livrer.
- **Les longs flux passent à la ligne, et se zooment.** Le flux d'un service, d'un job et d'un point d'accès
  continue sur la ligne suivante au lieu de partir à droite, et chaque canevas a un zoom (− / % / +, gardé par
  nature de flux sur l'appareil).
- **Le tableau de l'Explorer est la grille commune, et le résultat peut prendre la page.** La vue tableau et
  les lignes de détail sont dessinées par la grille des écrans de données : recherche, un filtre par colonne,
  tri sur plusieurs colonnes, regroupement, choix des colonnes et son propre export CSV / Excel de ce qui est
  affiché ; le code d'une colonne reste à côté de son en-tête ; une ligne ouvre toujours son détail, une ligne
  de détail sa fiche. Le détail reste paginé par le serveur — la pagination de la grille montre la page et le
  total du serveur (`serverPaging` sur la grille commune). Un bouton **Définition** à côté du choix de
  l'analyse masque les champs et les étagères : le résultat prend la page, avec la vue, la période, le Top et
  Exécuter sur une ligne. Une analyse enregistrée s'ouvre ainsi, une nouvelle sur sa définition ; le bouton
  reste à la même place dans les deux états. Un tableau dans une tuile de tableau de bord est la même grille
  sans sa barre d'outils.
- **Une application peut livrer sa propre page.** Un écran configuré est une grille et un formulaire ; ce qui
  n'est ni l'un ni l'autre — une structure à parcourir, un parcours guidé — une application le livre désormais
  comme une page : un module JavaScript construit par page, `plugins/<app>/pages/<page>.js`. Une entrée de menu
  de type `page` dont la cible est `/app/<app>/<page>` l'ouvre dans un onglet ; le cadre sert le module
  (`GET /api/pages/<app>/<page>`, listé par `GET /api/pages`) et lui remet ce dont ses propres pages sont
  faites — React, les composants communs, le client d'API, le thème, un `call` qui exécute une fonction de
  l'application — si bien que la page n'importe rien et ressemble au reste. La permission est
  `page:<app>:<page>`, vérifiée avant de chercher le fichier et demandée aussi à l'entrée de menu ; l'éditeur de
  rôles la connaît. Le contrat est `frontend/src/pages/AppPage/sdk.ts` (version 1 : des champs s'ajoutent, aucun
  n'est renommé).
- **Une entité de l'Explorer peut être un point d'accès d'API.** Une entité était une requête ou une table d'un
  connecteur SQL ; elle peut maintenant désigner un point d'accès à lignes d'un connecteur d'API
  (`connector = "<connecteur d'API>"`, `query = "<point d'accès>"` — ceux qu'un écran sait lire). Ses champs sont
  découverts depuis les colonnes du point d'accès, libellés par le dictionnaire comme ceux d'un écran ; le moteur
  lit les lignes — sous le périmètre de données de l'appelant — et les filtre, regroupe, mesure, trie et pagine
  lui-même : la page, les analyses enregistrées, les tableaux de bord, les exports et les outils de l'assistant
  fonctionnent dessus sans changement. Un filtre « égal » sur un champ qui est un paramètre du point d'accès lui
  est aussi envoyé (un serveur qui ne liste rien sans lui, ou qui réduit ce qui est lu). Ce qu'une telle entité
  ne peut pas faire : être jointe à une autre entité, et porter un champ calculé — les deux sont refusés avec
  la raison. Chaque demande appelle le point d'accès : le coût est celui de la lecture, plafonnée à 50 000 lignes.
- **Une analyse ou un tableau de bord de l'Explorer va dans un menu.** Sur une analyse ou un tableau de bord
  enregistré et partagé, **Ajouter à un menu** (pour un super-utilisateur : les menus sont de la configuration)
  demande le menu de quelle application, quel dossier et quel libellé, et ajoute l'entrée. Un clic dessus ouvre
  l'Explorer sur cette analyse — son résultat aussitôt, la définition à un clic — ou sur ce tableau de bord.
  L'entrée est montrée à qui peut utiliser le modèle (`explorer:<app>:<modèle>`), ce que demande désormais aussi
  un lien vers un modèle entier (`/explorer/<app>/<modèle>`) ; un objet privé est refusé tant qu'il n'est pas
  partagé ; une entrée dont l'analyse a été supprimée le dit. Route : `POST /admin/menus/publish` ; cibles
  `/explorer/<app>/<modèle>/a/<id>` et `…/d/<id>`.
- **Un point d'accès généré se modifie là où il a été créé.** « Créer depuis… » rendait un point d'accès facile à
  ajouter ; lui ajouter ensuite une colonne ou un paramètre demandait de modifier à la main son corps, sa
  correspondance de colonnes et ses paramètres. **Modifier…** sur un point d'accès généré rouvre le dialogue sur
  ce dont il a été construit, ses choix tels qu'ils étaient — cochez une colonne, un champ, un filtre — et ce que
  le générateur construit est fusionné avec ce que vous avez : votre nom, votre libellé et les textes de vos
  paramètres sont gardés, les différences sont listées avant toute application, et les points d'accès lire /
  ajouter / modifier / supprimer d'une application suivent ensemble. Pour tout point d'accès, les colonnes de ses
  lignes sont maintenant une liste (une colonne, la clé d'une ligne dont elle est lue) au lieu d'une ligne de
  texte, et **Colonnes depuis une réponse** appelle le point d'accès une fois et propose à cliquer les clés de sa
  première ligne.
- **Un lien peut ouvrir une page sur quelque chose.** `/job/<id>?<paramètre>=<valeur>` ouvre la page d'un
  traitement avec ces valeurs remplies ; `/liberty/connectors?connector=<nom>` ouvre la page Connecteurs sur ce
  connecteur, et avec `&create=<générateur>&q=<texte>` son dialogue « Créer depuis… » sur ce générateur, le texte
  déjà cherché. Pour une page livrée par une application, une notification, un document. Le contrat des pages
  gagne `useCan` (l'appelant détient-il une permission — pour ne montrer un bouton qu'à qui peut s'en servir).
- **Un point d'accès DELETE envoie le corps qu'il déclare.** Un connecteur d'API retirait le corps d'une requête
  DELETE, comme pour un GET. Certains serveurs nomment ce qu'il faut supprimer dans un corps JSON — le Server
  Manager de JD Edwards vide un cache ainsi — et répondaient « champ obligatoire manquant ». Un point d'accès
  `DELETE` avec un `body` l'envoie maintenant (avec son type de contenu) ; sans corps déclaré rien ne change, et
  un GET / HEAD n'en porte jamais.
- **L'intégrité et « Rechercher les utilisations » lisent les procédures de l'assistant.** Une procédure
  (`ai.toml`) est un texte que l'assistant suit — « query `list_runs` on the `nomaflow` connector » — donc une
  requête ou un point d'accès qu'elle nomme sera appelé par l'assistant ; rien d'autre dans la configuration ne
  le désigne, et l'intégrité signalait une telle requête comme *inutilisée*, la recherche d'utilisations comme
  « 0 référence — suppression sans risque ». Les deux comptent maintenant un nom écrit entre accents graves
  dans une procédure lorsqu'il est une requête ou un point d'accès du connecteur écrit avec lui
  (`` `nomaflow.list_runs` ``), de l'application de la procédure, ou d'un connecteur que le texte nomme ; le
  connecteur est lui aussi utilisé. Dans l'autre sens, une nouvelle erreur, **Assistant playbook** : une étape
  qui dit « query `x` » alors qu'aucun connecteur que la procédure peut désigner n'a de requête ou de point
  d'accès de ce nom — l'étape échouerait.
- **Une page livrée par une application peut utiliser la grille partagée.** Le contrat des pages (version 2)
  gagne `Grid` : la grille des écrans de données — recherche, filtres par colonne, tri, regroupement, choix des
  colonnes, export, vues enregistrées de l'utilisateur — pour une liste de lignes que la page lui donne. La page
  décrit ses colonnes dans une petite forme propre au contrat (`{ key, label, type?, mono?, muted?, value?,
  render? }` : une cellule peut dessiner un lien ou une étiquette, la colonne trie, filtre et exporte toujours
  sur sa valeur) et donne à la grille une boîte qui a une hauteur. Chargée avec la première page qui en dessine
  une : le paquet d'entrée ne grossit pas.
- **Une requête et un connecteur d'API se dessinent en étapes.** Une requête, une séquence ou une liste de
  valeurs s'ouvre en trois cartes — **Ce que c'est** (libellé, description), **Instruction** (son premier mot,
  les bases pour lesquelles elle est écrite, en orange quand elle est vide ou qu'elle écrit sans être marquée
  modifiable) et **Paramètres** (combien sont déclarés, les `:paramètres` de l'instruction) — chacune montrant
  sa partie du formulaire ; elles remplacent les onglets du formulaire. Les six onglets d'un connecteur d'API
  sont les mêmes cartes : l'hôte du serveur, le type d'authentification et ce qui lui manque encore, les
  environnements, les points d'accès et combien écrivent, les webhooks, le test. La ligne d'un point d'accès a
  un bouton qui ouvre son éditeur sur toute la fenêtre — pour celui qui a beaucoup d'étapes ou un long corps ;
  c'est le même éditeur sur le même brouillon, écrit par Enregistrer de la page.
- **Une analyse exportée par le serveur suit libellé / code / les deux.** Les exports Excel et PDF — les
  boutons de la page, un tableau de bord d'analyses, l'étape rapport d'un traitement — écrivaient les codes
  bruts. Ils écrivent maintenant ce que l'analyse montre : le libellé par défaut, le code, ou les deux (deux
  colonnes dans un tableau, `code · libellé` dans un tableau croisé ou un graphique). Une liste de valeurs est
  lue avec la permission et le périmètre de l'appelant ; celle qui ne peut pas être lue laisse les codes.
  **Un rapport planifié d'une analyse ayant une colonne codée montre donc des libellés à partir de cette
  version** — réglez le champ sur *Code* pour garder les codes.
- **La page Tests montre les boutons que l'appelant peut utiliser.** Enregistrer et les boutons de création /
  suppression demandent `tests:edit` ; Exécuter, Enregistrer la référence et « Remplir » demandent `tests:run`
  (ou `tests:edit`). Un utilisateur qui ne peut que lire n'en voit aucun, et une ligne le dit. Les routes
  refusaient déjà ; la page ne propose plus ce qu'elles refusent.
- **Une colonne codée d'une analyse montre son libellé, son code, ou les deux.** Dans l'Explorer, la pastille
  d'un champ lu par une énumération ou une liste de valeurs porte le choix : **Libellé** (comme avant),
  **Code + libellé**, **Code**. Dans le tableau, *Code + libellé* donne deux colonnes comme sur un écran de
  données — `Société (ID)` puis `Société` — chacune triée, filtrée et exportée pour elle-même ; le tableau
  croisé écrit `101 · Alpine Foods SA` dans son unique cellule de libellé, et un graphique garde les libellés
  sur son axe sauf si le champ est réglé sur son code. Le choix est enregistré avec l'analyse et suivi par les
  tuiles des tableaux de bord. Deux conséquences d'une lecture unique pour toutes les vues : le tableau croisé,
  qui montrait les codes bruts, montre maintenant les libellés par défaut, et un code qui est un nombre (un
  numéro de société) est lu par sa règle dans le tableau aussi, au lieu d'être écrit comme un chiffre.
- **Un tableau de bord d'analyses se met en page comme les tableaux de bord.** Dans **Modifier la
  disposition** de l'Explorer, une tuile se déplace par glisser-déposer — sa poignée, une barre montrant où elle
  arrive — et se dimensionne par son coin : des colonnes entières (1 à 4) et la plus proche des trois hauteurs.
  La poignée prend aussi le clavier (flèches : déplacer ; Maj + flèches : dimensionner). Les quatre petits
  boutons (gauche, droite, largeur, hauteur) disparaissent.
- **La pagination d'une grille compte tout le résultat.** À partir de la deuxième page, la ligne sous une
  grille disait « 51–50 sur 50 » : son total était celui des lignes de la page affichée. Elle compte maintenant
  toutes les lignes réparties entre les pages, après les filtres et le regroupement (« 51–100 sur 5000 »).
- **Un export coupé par le Top de l'analyse le dit.** Un tableau limité à ses 20 premiers groupes se
  terminait, dans le classeur et le PDF, par « truncated at 3000 rows » — le plafond de l'export, qui n'était
  pas atteint. Il dit maintenant « 20 premiers groupes sur 44 » ; la ligne des 3000 lignes reste pour le
  plafond de l'export. La ligne du classeur suit la langue du lecteur comme celle du PDF.
- **La page Explorer a l'allure des éditeurs.** Ce dont une analyse est faite se lit en cinq cartes, chacune
  avec son icône et son titre en couleur — **Vue**, **Période**, **Lignes**, **Mesures**, **Filtres** (et
  **Options** pour un tableau croisé ou un graphique) — avec ses pastilles dans sa couleur ; le résultat est un
  panneau dont l'en-tête dit la vue et ce que l'exécution a répondu (groupes, lignes, troncature) ;
  Enregistrer, Enregistrer sous, Supprimer, Excel et PDF sont dans l'en-tête de la page à côté du choix du
  modèle. Les tableaux de bord d'analyses prennent la même carte de période. Rien ne se comporte autrement :
  les champs se cliquent ou se glissent toujours sur une étagère, les pastilles se réordonnent toujours en
  glissant. L'en-tête du tableau de résultat et du tableau croisé cache les lignes qui défilent dessous (son
  fond laissait voir au travers).
- **Un modèle de l'Explorer est dessiné.** L'éditeur de l'Explorer montre le modèle en schéma : le pivot, les
  entités qu'il atteint placées selon leur distance, chaque relation un trait portant les colonnes de la
  jointure — et, à part en orange, les entités qui n'atteignent **pas** le pivot (une analyse ne peut pas les
  utiliser) et les relations qui n'ont pas encore de paire de colonnes. Un clic sur une entité montre ce
  qu'elle est (sa requête ou sa table, sa clé, ses mesures), ses relations, et Modifier, En faire le pivot,
  Supprimer ; un clic sur un trait modifie les paires de colonnes de cette relation ; sans rien de choisi, le
  panneau porte les réglages du modèle (libellé, pivot, description, préréglage). La disposition est calculée
  à partir du modèle — rien n'est placé à la main — et le canevas se zoome.
- **Un écran qui lit ou enregistre par une API voyage en entier.** Dans un paquet et dans l'historique d'un
  écran, les points d'accès qu'un écran lit (ses lignes) ou par lesquels il enregistre (ceux de son
  connecteur, ou de son connecteur « Enregistre par ») étaient cherchés comme des requêtes SQL sur le
  connecteur d'API, non trouvés, et listés comme **références manquantes**. Ils sont maintenant ce qu'ils
  sont — des points d'accès d'API de l'écran : listés sous « Points d'accès API », cochés par défaut comme ses
  requêtes, et emportés dans le paquet ; un point d'accès servi par une action partagée emmène cette action.
  Un écran enregistré désormais les consigne dans son historique (une entrée plus ancienne garde ce qu'elle
  avait consigné).
- **Menus : glisser une entrée là où elle va.** Dans l'éditeur de menu, une ligne se glisse sur une autre :
  au-dessus, en dessous, ou dedans quand c'est un dossier — avec tout ce qu'elle contient ; un trait ou une
  surbrillance montre où elle se posera. Chaque ligne a l'icône de ce qu'elle ouvre (écran, tableau de bord,
  traitement, requête, point d'accès, page), l'arbre et l'entrée choisie sont deux panneaux qui commencent sur
  la même ligne, les actions de l'entrée (Cloner, Rechercher les usages, Rechercher les dépendances) sont sur
  son panneau, et Dossier, Élément, Annuler et Enregistrer sont dans l'en-tête de la page.
- **Connecteurs : le SQL est là où l'on regarde.** Avec une table ou une requête ouverte, les sections du
  connecteur et les étapes de la table se replient sur une ligne chacune et les actions de la table sur une
  rangée d'icônes : l'instruction commence bien plus haut dans la page. Les dialogues **Construire un
  SELECT / INSERT / UPDATE / DELETE** sont plus larges et leur aperçu prend la hauteur que le dialogue laisse,
  au lieu d'une petite boîte au-dessus d'un vide.
- **Changements, Notifications, IA : le même cadre.** Changements : les paquets et le paquet choisi sont deux
  panneaux (la liste défile seule), Nouveau paquet et Actualiser sont dans l'en-tête. Notifications : Ajouter
  une règle est dans l'en-tête, la liste commence donc sur la même ligne que la règle ; une page vide dit
  comment commencer. IA : Annuler et Enregistrer sont dans l'en-tête.
- **Les notes de version se lisent une version à la fois.** Les versions sont un panneau à gauche, chacune
  avec son nombre d'entrées ; la version choisie montre chaque entrée comme une carte titrée par la phrase qui
  l'ouvre, sur toute la largeur du panneau. Une recherche trouve une entrée par ses mots **dans toutes les versions**
  et dit à quelle version elle appartient.
- **Tableaux de bord, Graphiques, Explorer, Modèles de rapport : les boutons là où les autres les ont.** Ajouter
  un tableau de bord, Ajouter un graphique, Ajouter / Supprimer un modèle et Enregistrer, Nouveau modèle sont
  dans l'en-tête de la page à côté de « Recharger la config » ; les messages sont des bandeaux en dessous.
- **Historique et Rapports de documentation : le même cadre.** Historique : les fichiers, écrans et mises à
  niveau sont un panneau comme toutes les listes des éditeurs, qui défile seul. Rapports de documentation : la
  carte Réglages a la hauteur de la carte Contenu à côté d'elle.
- **La page Connecteurs, côté SQL : plus rien ne cache la liste.** La ligne d'un connecteur dit ce qu'il
  contient (`sql · 117 tables · 34 requêtes`, `api · 68 points d'accès`). Ses sections sont des cartes
  d'étape avec leur compte — Réglages (son pool), Tables, Requêtes, Séquences, Listes de valeurs. **Ouvrir une
  table garde la liste à côté** : la liste se réduit à une colonne (les quatre instructions de chaque table en
  points) et la table s'ouvre à côté, si bien que passer d'une table à la suivante est un clic ; de même pour
  une requête, une séquence, une liste de valeurs. Une table est dessinée en étapes — Général, puis **Lecture,
  Mise à jour, Insertion, Suppression** — chaque carte disant si l'instruction est réglée, et en orange quand
  une instruction d'écriture est là sans être marquée inscriptible (elle serait refusée à l'exécution).
  Connecteur, Annuler et Enregistrer sont dans l'en-tête de la page. Les champs sont ceux qu'ils étaient.
- **La page Dictionnaire : un enregistrement dit ce qu'il est dans la liste.** La ligne d'une entrée porte son
  format et sa règle (`LOOKUP` — sa cible dans l'infobulle de la pastille), celle d'une énumération le nombre de ses valeurs, celle d'une liste
  de valeurs ou d'une séquence l'autre connecteur où elle lit ; le filtre trouve un enregistrement par son nom, son
  libellé ou l'un de ces éléments (saisir `lookup` montre toutes les entrées réglées par une liste de
  valeurs). L'onglet de chaque type dit combien d'enregistrements le périmètre contient, le bouton
  **Rechercher les usages** de l'enregistrement choisi dit en combien d'endroits il est utilisé, la liste est
  un panneau qui commence sur la même ligne que le formulaire, et Analyser une table, Exporter, Annuler et
  Enregistrer sont dans l'en-tête de la page. Le formulaire d'un enregistrement est inchangé.
- **Tableaux de bord : les cartes se déplacent par glisser-déposer et se dimensionnent par leur coin.** Dans
  l'éditeur de tableau de bord, la poignée d'une carte se glisse sur une autre carte — une barre montre de
  quel côté elle se posera — et son coin inférieur droit la dimensionne, la carte suivant le pointeur en
  colonnes et lignes entières avec sa taille écrite près de la poignée (`6 × 2`). Les huit petits boutons
  (L− L+ H− H+ ← →) ont disparu ; la poignée prend le clavier à leur place : les flèches déplacent la carte,
  Maj + flèches la dimensionnent.
- **La page Pools : une adresse saisie comme une adresse, et une connexion que l'on peut tester.** La ligne
  d'un pool dans la liste dit à quoi il se connecte (`postgresql · hôte:5432 / base`). Le pool choisi est
  dessiné en étapes — **Base de données**, **Compte**, **Schémas**, **Liens de base**, **Réglages fins** —
  chaque carte disant ce qu'elle contient. L'adresse de la base se saisit selon ce que son type demande, sur
  une ligne : le **type de base**, l'hôte, le port et le seul nom qui dit quelle base — une base, un **nom de
  service** Oracle (un SID quand l'URL est écrite avec), un fichier SQLite. Choisir un autre type y fait passer
  le pool : son pilote, son port habituel, et le nom porté d'une base à un nom de service ou l'inverse. Le
  pilote (une liste), les options et l'URL SQLAlchemy — composée à partir des champs, toujours modifiable —
  sont repliés sous **Avancé**. Une URL que la
  page ne sait pas lire champ par champ (tout ce qu'elle ne saurait pas réécrire à l'identique) est montrée
  seule et jamais réécrite ; les références `${VAR}` sont gardées telles quelles. Un mot de passe écrit dans
  l'URL est signalé, avec un bouton qui le déplace dans le champ mot de passe chiffré. **Tester la connexion**
  ouvre une connexion avec le pool tel qu'il est sur la page — enregistré ou non — et répond par le temps pris
  et la version du serveur, ou par les mots du pilote (`POST /admin/config/pools/test` ; rien n'est
  enregistré, les pools en service ne sont pas touchés). Ajouter, Annuler et Enregistrer sont dans l'en-tête
  de la page.
- **La page App est une liste de sections avec, à côté, celle qui est choisie.** Les dix à treize accordéons en
  ordre alphabétique sont maintenant quatre groupes dans l'ordre où une installation se règle —
  **L'installation** (serveur, affichage, adresses externes, charte des PDF, licence), **La connexion**
  (comptes, OpenID Connect), **Ce qui est activé** (assistant IA, notifications par e-mail, nomaflow, paquets
  de changements), **L'exploitation** (journal du serveur, ce que le déploiement fixe) — chaque ligne disant
  son état (le modèle, « désactivé », « pas de SMTP », « redémarrage après un changement »). Une section est
  ouverte à la fois, sur toute la hauteur ; la page retient laquelle. Chaque réglage est toujours là, et **les
  champs s'alignent** : une seule grille de colonnes pour toutes les sections, chaque libellé au-dessus de son
  champ, à la place de lignes de champs dimensionnés un par un. Un libellé redevient court : l'explication
  qu'il portait entre parenthèses est une ligne sous le champ, en texte simple.
- **Enregistrer et Annuler sont dans l'en-tête de la page**, à côté de « Recharger la config », sur les pages
  App et Thème (et sur chaque éditeur au fur et à mesure qu'il est refait) — plus sur une ligne à part dans la
  page (`common/HeaderActions` : une page montrée sans en-tête les garde sur une ligne).
- **La page Thème montre ce qu'elle change.** Les palettes sont des pastilles à cliquer, les polices des cartes
  écrites dans leur propre police, et l'aperçu est un petit morceau de l'application — son menu, des chiffres,
  une grille avec une ligne choisie, un champ actif, les boutons — dessiné **en sombre et en clair** côte à
  côte, quel que soit le mode où vous êtes. Les deux listes natives ont disparu. **Avancé : variables CSS**
  modifie les variables brutes de `theme.toml` (`[theme.vars]`), que la page ne montrait pas — et **perdait à
  chaque enregistrement** : une variable réglée à la main est maintenant conservée, listée et modifiable.
- **L'intégrité et « Rechercher les usages » voient ce que nomment les traitements, les modèles de l'Explorer
  et les règles de notification.** Une requête que seul un traitement exécute (la requête d'une étape, le
  `refuse_query` d'un chargement de fichier, les choix d'un paramètre de lancement), qu'une entité de
  l'Explorer lit ou que l'action d'une règle de notification appelle était signalée **inutilisée** — et
  « Rechercher les usages » répondait « 0 référence », une invitation à supprimer une requête dont un
  traitement a besoin. Ce sont maintenant des références, chacune listée avec son traitement et son étape, son
  modèle et son entité, ou sa règle ; un connecteur que seul un traitement nomme (la source ou la cible d'une
  copie, un connecteur passé à une étape python) n'est plus « inutilisé » non plus. Les requêtes que « Analyser
  une table » du dictionnaire lit par leur nom comptent comme utilisées par lui. **Une liste de valeurs qui lit
  un point d'accès d'API** (ses lignes, comme un écran les lit) n'est plus une erreur « requête manquante » ; un
  point d'accès qui n'existe pas, ou qui ne renvoie pas de lignes, en est une. « Rechercher les usages » sur un
  point d'accès liste aussi les écrans qui le lisent ou enregistrent par lui, les listes de valeurs et les
  règles de notification.
- **Le concepteur d'écran se lit comme l'écran.** Ses neuf onglets sont maintenant **six étapes dessinées en
  flux** — Ce qu'il est → Données → Grille → Fiche → Actions → Sortie — et chaque carte dit ce que l'écran y
  contient : la requête qu'il lit et par combien il enregistre (en orange quand aucune n'est réglée), les
  colonnes et les filtres, les onglets et les champs de la fiche, les actions de la barre d'outils et du menu
  de ligne, l'export. Une étape à plusieurs sections les montre en dessous (Grille : Colonnes, Vues,
  Synthèse ; Actions : Actions, Menu de ligne). Chaque section est celle qu'elle était : aucun réglage n'a
  bougé ni disparu.
  **Les colonnes sont une liste avec, à côté, les réglages de la colonne choisie**, comme un service montre
  son flux et l'étape choisie : chaque ligne donne le nom de la colonne, son libellé (celui de l'écran, sinon
  celui du dictionnaire) et ce qui mérite d'être vu sans l'ouvrir — clé, filtre, masquée, obligatoire,
  lecture seule, sensible, sa règle. Glisser pour réordonner, filtrer la liste, ajouter, retirer ; les
  réglages sont le même formulaire, ses règles imbriquées s'ouvrent dans le panneau.
- **Une page de vue d'ensemble.** Le menu Liberty s'ouvre maintenant sur **Vue d'ensemble** : les applications
  de l'installation, chacune avec ses chiffres et ce qui y est détaché (elle s'ouvre dans le Studio sur cette
  application), et **comment une application se construit** — huit étapes dans l'ordre (connecter les données,
  nommer les champs, construire les écrans, organiser le menu, ajouter la logique, montrer les chiffres, donner
  l'accès, vérifier et livrer), chacune avec une phrase, ce que l'installation en contient déjà et le chemin
  pour y aller. « Un nouvel écran, avec l'assistant » part de là.
- **Les services, et leur flux.** La page Actions devient **Services** : une action partagée est un service.
  Son concepteur s'ouvre sur une **vue graphique** — les étapes dessinées comme un flux lu de gauche à droite :
  le début avec les entrées, une carte par étape (requête, point d'accès, fonction, service, message…), une
  condition qui se sépare en voies Vrai et Faux, une boucle ou un groupe qui encadre ses étapes, la réponse à
  la fin. Un clic sur une carte modifie cette étape dans le panneau latéral (sa cible, la correspondance de
  ses entrées) ; un **+** sur un lien ajoute une étape à cet endroit ; l'ancienne liste reste à un clic
  (Flux / Liste). La disposition suit la structure de l'action : rien n'est placé à la main.
  Sur chacun : **Exécuter** — remplir ses entrées, voir la réponse qu'il donnerait comme point
  d'accès, les étapes exécutées et le temps pris (les étapes s'exécutent réellement) ; **Exposer** — créer le
  point d'accès d'API qu'il sert, sur un connecteur d'API de l'installation ou sur celui du studio (`studio`,
  créé au premier usage), avec les entrées du service comme paramètres du point d'accès (une entrée lue par les
  étapes sous `INPUT.<nom>` compte même si l'action ne la déclare pas). Les points d'accès qu'un service sert
  déjà sont listés sur lui. Routes : `GET /admin/studio/services`, `POST /admin/studio/run`,
  `POST /admin/studio/expose` (superutilisateur).
- **Choisir et renseigner, en plus simple.** Une passe sur ce qui était difficile à régler pour une personne
  qui n'écrit pas de code :
  - **Un seul sélecteur pour une fonction d'application**, le même partout où une fonction se choisit (l'étape
    fonction d'un traitement, l'étape plugin d'un service, un point d'accès servi par une fonction, un outil de
    l'assistant, les étapes lancées après un paquet de modifications) : la liste est **groupée par application
    et par module**, chaque ligne donne le nom de la fonction et ce qu'elle fait en mots simples, classée par
    nom — l'application de la fonction déjà choisie en premier. Sous le champ, ce qui est enregistré
    (`module:fonction`) et la description entière ; un nom absent de la liste est signalé.
  - **L'étape « charger un fichier » d'un traitement se lit en cinq questions** — d'où vient le fichier (donné
    par la personne qui lance le traitement, un fichier sur le serveur, un dossier surveillé : un seul choix,
    qui n'affiche que ses propres champs), comment le lire, la table qu'il alimente, ce que deviennent les
    lignes déjà présentes, ce qui est contrôlé. Les libellés tiennent en quelques mots, l'usage d'un champ est
    écrit dessous. Les colonnes nommées autrement dans le fichier et les valeurs écrites sur chaque ligne sont
    des lignes à colonnes titrées, avec des exemples ; **les colonnes de la table sont proposées en liste** dès
    que la table est nommée (aussi pour les colonnes de remplacement et la colonne à totaliser), et **la
    requête qui refuse le fichier se choisit** parmi les requêtes du connecteur.
  - **Toutes les listes déroulantes sont la liste partagée.** Les dernières listes natives (les formulaires
    d'étape d'un traitement, la reprise d'un traitement, les préréglages et le niveau de journal de la fenêtre
    de lancement, les modèles de rapport, le clic sur une ligne d'un écran, les étapes après un paquet de
    modifications, le format d'un rapport) sont remplacées : recherche, thème, même aspect.
  - **Une liste prend le clavier à l'ouverture** : la zone de recherche a le focus, la saisie filtre aussitôt
    (il fallait d'abord cliquer dedans).
  - **Une liste de lignes « code — description » est classée sur le code**, non sur la description (les codes
    sortaient mélangés) ; une description se retrouve en la saisissant.
  - Les lignes nom = valeur des éditeurs de traitement portent leurs exemples dans la langue de l'utilisateur.
- **Corrections dans les éditeurs.**
  - **L'étape Notification d'un service se règle** : la règle se choisit parmi les règles de notification
    déclenchées « par une action » (une règle désactivée ou inconnue est signalée), et les valeurs dont son
    message a besoin en plus de l'enregistrement courant se donnent dessous. L'étape pouvait être ajoutée mais
    aucun de ses deux champs n'était affiché.
  - **Explorateur → une entité garde les valeurs fixes des paramètres de sa requête et « conserver à la mise à
    niveau »** : ce sont maintenant des champs de la fenêtre de l'entité, qui les perdait à l'enregistrement.
  - **Explorateur → un modèle sans entité n'est plus écarté de l'enregistrement en silence** : celui qui nomme un
    préréglage est conservé (et la page le dessine en proposant de le remplir — elle ne s'affichait plus) ;
    celui qui n'en nomme aucun est refusé, nommément.
  - **Tableaux de bord et graphiques portent « conserver à la mise à niveau »** en case à cocher (cela ne se
    réglait que dans le fichier), et un filtre de tableau de bord laissé incomplet est refusé au lieu d'être
    perdu.
- **Les rôles suivent les menus : lecture, ou lecture et modification.** Dans l'éditeur de rôle, un dossier
  ou une entrée de menu se règle sur *Suit son dossier*, **Lecture**, **Lecture et modification** ou *Masqué*,
  et c'est tout ce que le rôle enregistre (`menu:<app>:<id>`, et `edit:<app>:<id>` pour la modification). **Le
  serveur détermine ce dont les écrans concernés ont besoin** : leur requête de lecture, les listes de leurs
  listes déroulantes, les onglets de leur fiche, les requêtes de leurs tableaux de bord — et, pour *Lecture et
  modification*, ce qui écrit : la mise à jour / l'ajout / la suppression de l'écran, les requêtes et points
  d'accès marqués comme modifiant des données que ses actions lancent, et les fonctions qu'elles appellent.
  Auparavant, autoriser une entrée ne donnait que sa requête de lecture ; les écritures, les listes et les
  cibles des actions devaient être ajoutées une à une sous forme de permissions.
  - **Un rôle tient en quelques lignes** quelle que soit la taille de l'application (un rôle « données de
    base, lecture et modification » sur les menus JD Edwards de démonstration : 7 lignes), et **il suit son
    dossier** : un écran qu'une mise à niveau ajoute à un dossier autorisé est couvert sans toucher au rôle.
  - Chaque entrée indique ce qu'une coche donne (« 4 en lecture · 22 en modification », les noms au survol).
  - Le choix le plus proche décide : une entrée en *Lecture* dans un dossier en *Lecture et modification*
    reste en lecture seule, une entrée *Masquée* est retirée d'un dossier autorisé. Le refus d'une permission
    par son nom l'emporte toujours.
  - Suivre un clic sur une ligne vers un autre écran ne donne que la lecture de cet écran : le modifier
    demande sa propre entrée.
  - **Les rôles existants continuent de fonctionner** et se lisent comme les mêmes choix ; réenregistrés
    depuis l'éditeur, ils sont écrits sous la forme courte. **Ce qui change pour eux** : un rôle qui autorise
    un dossier ou une entrée de menu reçoit aussi les listes et les onglets de ces écrans (ils étaient refusés
    sauf ajout à la main) et les écrans ajoutés plus tard à un dossier autorisé.
  - Non couvert : une page livrée par une application donne la page, pas les fonctions qu'elle appelle (elles
    ne sont déclarées nulle part) — ajoutez `plugin:<module>:*` dans *Au-delà des menus*.
  - **Un rôle se duplique** : *Dupliquer* ouvre un nouveau rôle avec les mêmes droits et le même périmètre de
    données.
  - `GET /auth/me` indique au navigateur ce que les menus donnent (`implied`), pour qu'un bouton qu'une page
    affiche ou masque soit d'accord avec le serveur.
- **Des rôles prédéfinis, livrés par les applications.** Une application livre ses rôles dans `roles.toml` (un
  libellé et une description par langue, les dossiers de menu en lecture ou en lecture et modification, les
  quelques règles au-delà des menus). **Accès → Rôles → *Ajouter un rôle prédéfini*** les liste par
  application ; en choisir un l'ouvre comme un nouveau rôle, prêt à enregistrer — il appartient alors au
  client, qui le modifie comme un autre (un rôle déjà ajouté s'ouvre tel qu'il est). L'installation d'une
  application ajoute les nouveaux et rafraîchit ceux que personne n'a modifiés dans le fichier.
  - **Une personne peut avoir plusieurs rôles : leurs droits s'additionnent** — un responsable sécurité qui
    est aussi gestionnaire des licences. Un rôle prédéfini ne fait donc que donner : celui qui contient une
    règle qui retire est refusé à la lecture du fichier.
  - **L'application entière a son propre choix dans l'éditeur de rôle** (au-dessus de son menu : rien,
    *Lecture*, *Lecture et modification*, *Masqué*), que chaque dossier suit sauf indication contraire —
    « l'application en lecture, ce dossier en modification » tient en deux coches, et le serveur lit une règle
    sur toute une application comme la plus extérieure.
  - **Lancer un job fait partie de *Lecture et modification*** : lire ne lance jamais rien. Une entrée de job
    est affichée à qui peut le lancer (elle l'était pour un rôle qui nommait l'entrée sans le job).
- **Une page livrée par une application peut remettre un fichier à l'utilisateur** (contrat de page version 6 :
  `sdk.download(path, name, body)`) : un rapport en PDF, un export — le fichier que répond une route du serveur,
  enregistré sous le nom que le serveur lui donne. Les pages des applications s'en servent pour leurs documents (le
  rapport de plateforme, l'estimation OCI, le rapport hebdomadaire de montée de version).

- **Une page livrée par une application peut dessiner un schéma** (contrat de page version 5 : `sdk.Diagram`) :
  les niveaux en colonnes, les hôtes en cadres, une carte par élément avec son état — un contour en pointillés
  pour ce qui n'est pas déclaré —, les liens sur leur tracé avec la preuve qui justifie chacun, une légende, le
  zoom. Le dessin est **disposé une seule fois sur le serveur** (`liberty.diagram` : le modèle, la disposition)
  et peint deux fois à partir des mêmes coordonnées : dans la page, et en SVG pour un rapport PDF
  (`render_svg` : couleurs d'impression, l'état en marque et en mot, texte coupé à la largeur). Le canevas des
  flux rejoint les composants partagés (`common/flowKit`).
- **Rapports : une image sur une page en paysage a cette page pour elle seule.** Le chapitre qui suit commence
  maintenant sur une nouvelle page en portrait (il continuait sous l'image), et le titre écrit juste au-dessus
  de l'image passe sur la page en paysage avec son numéro — il restait seul au pied de la page précédente,
  tandis que la page en paysage le répétait sans son numéro. La table des matières pointe toujours dessus.

## 7.0.83 — 2026-11-19

- **Corrections d'affichage après la passe de documentation.** Les réglages de l'extension Claude Desktop
  (adresse, jeton, dossier de fichiers, certificat) et sa description sont en français quand le profil est en
  français au téléchargement. Surveillance → Usage de l'IA : le coût estimé suit la langue (`38,20 $` en
  français) et la liste s'intitule *Dernière activité* (elle contient aussi les cartes appliquées et les appels
  MCP). Un paquet de modifications affiche « Assistant IA » pour les écritures de l'assistant. Le réglage
  *Outils d'écriture* et la permission `ai:write` disent qu'ils couvrent aussi les actions d'un écran et le
  lancement d'une tâche. L'onglet Jetons d'accès dit ce que fait **Mettre fin à l'accès** pour un client
  connecté par authentification. Dans ces notes, chaque version publiée porte sa date au lieu de « non publiée ».

## 7.0.82 — 2026-11-19

- **Assistant IA : plusieurs enregistrements sur une seule carte — `screen_write_many`.** « Crée ces cinq
  utilisateurs », « passe ces douze lignes au statut validé » : l'assistant propose une carte qui liste tous
  les enregistrements (50 au plus, d'un même écran) au lieu d'une carte par enregistrement, et un seul
  Appliquer les enregistre dans l'ordre, chacun exactement comme `screen_write` (règles, listes de valeurs,
  hooks, audit, paquet de modifications, verrou d'enregistrement). Tous les enregistrements sont contrôlés avant
  d'écrire le premier : si l'un est refusé, rien n'est écrit et la réponse dit lequel et pourquoi. Si une
  écriture échoue malgré tout en cours de route, le traitement s'arrête là et indique combien sont écrits.
  Même option et mêmes permissions que `screen_write`.
- **MCP : les clients connectés par authentification sont listés, et l'on peut mettre fin à l'un d'eux.** Un
  client connecté par OAuth (Claude Desktop, Claude Code, claude.ai) détenait des jetons que personne ne
  pouvait reprendre, sauf à changer le mot de passe — ce qui les terminait tous. Chaque consentement est
  désormais enregistré (`ly2_oauth_grant`, sur le pool d'authentification : le nom du client, la date de
  connexion, le dernier usage, le jour de fin — jamais un jeton) : Profil → Jetons d'accès liste les vôtres
  avec **Mettre fin à l'accès**, refusé dès l'appel suivant du client (`GET /oauth/grants`,
  `DELETE /oauth/grants/{id}` ; un super-utilisateur voit ceux de tous avec `?everyone=1`). Un client connecté
  avant cette version continue de fonctionner jusqu'à la fin de son accès, sans figurer dans la liste ; se
  reconnecter pour l'y voir.

- **MCP : plusieurs serveurs Liberty dans un même Claude Desktop.** Claude Desktop distingue les extensions par
  leur nom, et toutes les extensions Liberty portaient le même : installer l'extension d'un second serveur
  (production et test, un autre client) remplaçait la première. L'extension porte désormais le nom de son
  instance — l'hôte de son adresse et l'environnement de l'installation (`[app] environment`, Administrer →
  App) : « Liberty Next – Test · liberty-test.acme.com » — elles s'installent donc côte à côte ; le fichier
  téléchargé porte le même nom. Le serveur indique aussi de quelle instance il s'agit, dans son titre et en tête
  de ses instructions à Claude (« utilise les outils de l'instance que l'utilisateur nomme, et dis quelle instance
  une réponse ou une modification concerne ») — lu au démarrage du serveur. Une extension installée avant cette
  version continue de fonctionner ; téléchargez-la de nouveau pour qu'elle porte son propre nom.

- **Assistant IA : lancer une tâche.** Deux outils d'écriture de plus (`[ai] write_tools`, `ai:write`) : `job_form`
  montre une tâche comme sa page la montre à l'utilisateur — ce qu'elle fait, les paramètres qu'un utilisateur peut
  fixer avec leurs choix, ses préréglages, si elle est en cours, ses dernières exécutions avec leur état et leur
  erreur — et `job_run` est « Exécuter maintenant » : uniquement les paramètres déclarés et les préréglages de la
  tâche, sous `job:<id>`, par les fonctions des routes de la page de la tâche. Dans le chat c'est une carte ;
  l'exécution est mise en file et se poursuit en arrière-plan, et `job_form` la suit. Une tâche qui
  charge un fichier apporté par l'utilisateur le demande **sur la carte** : un sélecteur par étape de fichier, les
  types de fichier acceptés par le dépôt de la tâche ; Appliquer envoie le fichier par le dépôt de la tâche et
  lance la tâche avec — le fichier ne passe jamais par le modèle. Depuis Claude Desktop, le fichier vient
  du dossier de l'extension (ci-dessous).
- **Extension Claude Desktop : envoyer un fichier pour une tâche.** Un nouveau réglage facultatif de l'extension,
  **Dossier de fichiers** : avec lui l'extension propose deux outils qui s'exécutent sur l'ordinateur de
  l'utilisateur — `local_files` (les classeurs et fichiers délimités de ce dossier, et d'aucun autre) et
  `send_file` (l'un d'eux vers Liberty, pour une tâche) — et `job_run` nomme ensuite le fichier. Le fichier arrive
  dans la zone de dépôt de la tâche (`POST /mcp/files`, le jeton personnel ; les mêmes types de fichier et la
  même limite de taille que la page de la tâche ; `ai:write`, `job:<id>` et `[ai] mcp_changes`). Rien ne
  s'exécute au dépôt. Téléchargez de nouveau l'extension pour obtenir le réglage. Pas pour le connecteur par
  connexion, qui n'a pas accès au disque de l'utilisateur. Tracé comme les
  autres modifications (canal `apply`) ; en MCP, il faut `[ai] mcp_changes`.
- **Surveillance → Usage de l'IA, refondu.**
  - *Coût* : une estimation au prix public (USD) sur la période, par utilisateur, par jour et par modèle — un
    modèle sans prix connu est écarté et nommé. Les prix sont ceux de la version (`liberty/ai/catalog.py`).
  - *Canaux distincts des modèles* : un outil appelé en MCP et une carte appliquée apparaissaient comme des
    modèles nommés « mcp » et « apply ». « Par modèle » contient désormais ce qui a répondu aux questions du chat,
    et un nouveau panneau « Par canal » compte le chat, les clients externes et les cartes appliquées.
  - *Modifications faites par l'assistant* : un panneau les liste — qui, quand, par quel canal, quoi (l'écran,
    l'opération, la clé de l'enregistrement, la tâche) et la raison d'un refus.
  - *Dernière activité* : une série d'appels d'outils MCP d'un même utilisateur tient en une ligne (c'était une
    ligne par appel), ses appels s'affichant à l'ouverture ; un filtre par canal et « échecs seulement ».
  - Six panneaux sur deux colonnes, sans demi-ligne vide.
- **Données sensibles, corrections** (trouvées en rédigeant la documentation) :
  - les messages des actions qu'un écran exécute après une écriture (`on_insert`…) étaient remplis avec les
    valeurs sensibles ; ils sont masqués comme ceux d'une action ;
  - un champ sensible ne se filtre plus que sur une valeur entière donnée par l'utilisateur (égalité) : une plage
    ou un « contient » permettait de retrouver ses valeurs décompte après décompte — dans l'Explorateur et dans
    `sql_query` ; et toute mesure autre qu'un décompte est refusée (la moyenne aussi, que la note 7.0.81 omettait) ;
  - l'option **Sensible** d'une colonne d'écran a trois états dans l'éditeur (comme l'élément / oui / non) : la
    case à cocher écrivait « non » dès qu'on la décochait, sans retour possible — toute option facultative
    oui / non des éditeurs y gagne.
- Les outils d'écriture de l'assistant respectent `[ai] allowed_connectors` : un écran dont les données sont sur
  un autre connecteur n'existe pas pour eux.
- La page de consentement OAuth dit ce que le client pourra faire sur CE serveur — lire, et modifier seulement si
  `[ai] mcp_changes` l'autorise — et combien de temps l'accès dure.
- Le registre d'usage ne conserve plus le texte d'une note proposée par l'assistant.
- Le modèle par défaut d'une nouvelle installation est `claude-opus-5-5` (`claude-opus-4-8` auparavant) ; une
  installation qui fixe son modèle garde le sien.
- Assistant IA, `screen_write` : **une valeur choisie dans une liste renseigne ses colonnes associées**, comme dans
  le formulaire. Là où la liste d'une colonne d'écran renseigne d'autres champs à partir de la ligne choisie
  (`return_binds` — dans le Security Workbench, l'objet donne son code produit), l'écran les renseigne désormais
  quand l'assistant écrit la valeur ; une colonne associée fournie par l'appelant reste la sienne. `screen_form`
  les nomme (`also_fills`), la carte les affiche.
- **MCP : les modifications ont leur propre interrupteur — `[ai] mcp_changes`, désactivé par défaut.** Dans le chat
  Liberty une modification est une carte que l'utilisateur applique ; en MCP le seul garde-fou est l'approbation du
  client, que son utilisateur peut régler sur « toujours autoriser ». Un outil qui enregistre quelque chose — un
  enregistrement par son écran, une action, **et une analyse ou un tableau de bord sauvegardé de l'Explorateur** —
  n'est désormais proposé à un client externe, et exécuté pour lui, que si un administrateur l'autorise
  (Administrer → App → Assistant IA → « Autoriser les modifications en MCP » ; lu à chaque requête). **À la mise à
  jour :** un client Claude qui sauvegardait des analyses en MCP ne le peut plus tant que l'interrupteur est
  désactivé ; la lecture ne change pas.
- **Ce que l'assistant a modifié est tracé.** Une carte appliquée (un enregistrement écrit, une action lancée) est
  conservée dans le registre d'usage sous le canal `apply` : qui, l'écran, l'opération ou l'action, la clé de
  l'enregistrement, et la raison en cas de refus — jamais les valeurs. Avec les lignes MCP des mêmes outils (qui
  portent maintenant aussi la clé de l'enregistrement), Surveillance → Usage de l'IA liste toute modification faite
  par l'assistant. Sur un écran suivi, le paquet de modifications nomme ces entrées « AI assistant », comme il
  nomme celles d'une action.

## 7.0.81 — 2026-11-19

- **Assistant IA : les données sensibles ne sont pas envoyées.** Une installation décide de ce qui est sensible et
  Liberty le tient hors de portée de l'assistant — dans le chat comme en MCP.
  - *Ce qui est sensible* revient à l'installation (rien n'est marqué dans ce que livrent les applications) : une
    nouvelle option **Sensible** sur un élément du dictionnaire (Dictionnaire → une entrée → Règle) couvre toute
    colonne portant l'élément, sur chaque écran, requête et modèle de l'Explorateur — trouvée comme le périmètre
    de données trouve ses colonnes (l'élément de la colonne d'écran, le nom de la colonne, le nom sans le préfixe
    JDE). La même option sur une colonne d'écran couvre une colonne sans élément, ou en exempte une (`false`).
  - *L'interrupteur* est `[ai] hide_sensitive` (Administrer → App → Assistant IA), désactivé par défaut.
  - *Ce qui est alors écarté* : les colonnes marquées des lignes lues par `sql_query` (la réponse nomme les
    colonnes masquées, pour que l'assistant puisse le dire) ; les valeurs d'un enregistrement sur la carte d'une
    écriture ou d'une action (« avant », l'enregistrement d'une suppression, la confirmation et les messages de
    l'écran — la valeur que l'utilisateur a demandé d'écrire est la sienne et s'affiche) ; le contexte de page
    (la ligne cliquée, la liste des colonnes, un filtre saisi sur une telle colonne) ; dans l'Explorateur, un
    champ marqué ne peut être ni un en-tête de ligne ni lu par une mesure autre qu'un décompte — il peut être
    compté, et filtré sur une valeur donnée par l'utilisateur. Les écrans eux-mêmes ne changent pas.
  - *Ce que cela ne couvre pas* — à savoir avant de s'y fier : ce qu'un utilisateur saisit dans une question ou
    joint ; une colonne de texte libre non marquée ; ce que renvoient un point d'accès API (`api_call`), un outil
    propre à une application ou les outils d'exploitation, dont Liberty ne connaît pas les colonnes.

- Assistant IA, écriture par un écran :
  - **Un enregistrement ouvert dans son formulaire n'est pas modifié.** Le formulaire verrouille l'enregistrement
    qu'il affiche ; `screen_write` refuse désormais la modification ou la suppression d'un enregistrement que
    quelqu'un a ouvert — l'autre utilisateur, nommé, ou le formulaire ouvert de l'utilisateur lui-même, qui
    réécrirait sinon ses anciennes valeurs à sa prochaine sauvegarde. Dit sur la carte avant toute proposition.
  - **Une valeur située loin dans une longue liste n'est plus refusée.** Une liste de recherche plus longue que
    la limite de lignes de son pool revient coupée, comme dans le formulaire ; quand la valeur contrôlée n'est
    pas dans la partie lue, la liste est relue restreinte à cette valeur avant de décider.
- `[ai] max_iterations` — les tours d'outils qu'une question peut utiliser — vaut **15** par défaut (8 auparavant) :
  une procédure qui écrit plusieurs enregistrements par ses écrans demande plus de tours qu'une question (créer un
  utilisateur JDE : une dizaine d'appels d'outils). Une installation dont `app.toml` fixe la valeur garde la sienne.
- Le filtre de colonne d'un écran et le périmètre de données d'un rôle sur une colonne de résultat nommée comme un
  mot réservé (`ULUSER "USER"` sur JD Edwards) échouaient comme le filtre de l'assistant en 7.0.80 (ORA-01747, et
  ORA-01745 pour le paramètre) : la colonne est maintenant désignée entre guillemets dans les trois enveloppes,
  avec un nom de paramètre propre dans le filtre d'écran.
- Supervision → Rétention : le même écrasement que celui de l'Usage de l'IA dans une fenêtre basse — la liste
  garde sa hauteur et la page défile.

## 7.0.80 — 2026-11-19

- **Assistant IA : écrire par un écran.** Trois nouveaux outils, désactivés par défaut : `screen_form` (ce qu'un
  écran laisse ajouter, modifier, supprimer et lancer : la clé, chaque colonne avec son libellé, si elle est
  obligatoire ou verrouillée, sa valeur par défaut et les valeurs qu'elle accepte, et les actions de l'écran),
  `screen_write` (ajouter, modifier ou supprimer UN enregistrement) et `screen_action` (lancer UNE action de
  l'écran — « Valider » / « Clôturer » du menu de ligne, un bouton de la barre d'outils ou d'un onglet du
  formulaire). Rien n'est fait par un autre chemin que celui de l'écran :
  - un enregistrement est d'abord lu par la requête de lecture de l'écran, les règles du formulaire sont
    appliquées — une colonne obligatoire vide, une valeur hors de sa liste, une colonne ou un enregistrement que
    l'écran tient en lecture seule (`editable_when`), une colonne qui ne s'applique pas à l'enregistrement sont
    refusées avec la raison — et chaque instruction passe par la fonction de la sauvegarde de l'écran : règles du
    dictionnaire, séquences, tables liées 1:1, table d'audit, périmètre de données, paquet de modifications,
    règles de notification ;
  - les actions de sauvegarde de l'écran (`on_insert` / `on_update` / `on_delete`, `on_save` du formulaire) et
    ses actions s'exécutent sur le serveur comme le navigateur les exécute — `run_query`, `call_api`,
    `call_plugin`, actions partagées (`call_action`), `chain` / `if` / `loop` / `return`, paramètres pris dans
    l'enregistrement, une étape précédente ou une valeur intégrée (`#LOGIN_USER#`…) — chaque étape sous sa propre
    permission et avec la capture du paquet de modifications de l'écran. Un `confirm` revient à l'utilisateur
    (ci-dessous) et son message est affiché ; le message d'un `notify` est renvoyé ; une valeur demandée par une
    action est fournie d'avance (absente et obligatoire : rien ne s'exécute) ; ce que seul un navigateur fait
    (`navigate`, `open_url`, `refresh`) est signalé, et une action qui ne fait que cela n'est pas proposée.
  Trois verrous, tous nécessaires : `[ai] write_tools` (Administrer → App → Assistant IA), la nouvelle permission
  `ai:write` (Accès → un rôle → Au-delà des menus → IA) et la permission de chaque requête, point d'accès ou plugin exécuté,
  comme dans l'écran. **Qui confirme :** dans le chat Liberty les outils ne font que proposer — l'utilisateur
  reçoit une carte (l'enregistrement avant et après, ou l'action avec la confirmation de l'écran et ce qu'elle
  exécute) et rien ne se passe avant Appliquer ; en MCP le client (Claude) demande à son utilisateur avant
  d'appeler un outil qui n'est pas en lecture seule. Comme dans l'écran, une sauvegarde, ses tables liées et ses
  actions sont des instructions séparées : une action ou une étape qui échoue laisse ce qui a été fait avant, et
  la réponse le dit. Une valeur issue d'une requête (une liste de recherche) est contrôlée par rapport à
  sa liste comme le fait l'import de la grille — la règle et les paramètres qui s'appliquent à cet enregistrement,
  une liste illisible étant refusée. Pas encore : un formulaire qui exécute des actions à son ouverture
  (`on_load`) est refusé avec cette raison.

- **MCP : une extension Claude Desktop, pour un serveur qui n'est pas sur Internet.** Un connecteur personnalisé
  est appelé depuis les serveurs d'Anthropic et exige donc une adresse publique. L'onglet Jetons d'accès du profil
  propose désormais le bouton **Extension Claude Desktop** (`liberty.mcpb`) : ouverte avec Claude Desktop, elle exécute sur
  l'ordinateur de l'utilisateur une petite passerelle qui relaie les messages de Claude vers `/mcp` avec le jeton
  d'accès personnel de l'utilisateur — le serveur n'a qu'à être joignable depuis cet ordinateur (une adresse
  interne, un VPN). Le fichier est construit au téléchargement avec l'adresse du serveur renseignée et ne contient
  aucun secret : l'utilisateur y colle un jeton créé dans le même onglet ; une option accepte un certificat
  auto-signé ou d'entreprise. Rien à installer (Claude Desktop fournit Node). Les mêmes droits que tout accès
  MCP : `mcp:use`, les permissions et le périmètre de données de l'utilisateur. `GET /auth/mcp/extension`.

- Un filtre donné par colonne ou par élément du dictionnaire (les `filters` de `sql_query` de l'assistant, le filtre
  d'un tableau de bord) échouait sur une colonne de résultat nommée comme un mot réservé — `ULUSER "USER"` sur
  JD Edwards : ORA-01747. La colonne est maintenant désignée entre guillemets, sous le nom que la base lui donne.
- `screen_write` sur un écran qui est un onglet du formulaire d'un autre enregistrement (Relations de rôles sous un
  utilisateur) : la colonne qui le relie au parent — masquée et verrouillée dans le formulaire, qui la renseigne —
  doit maintenant être fournie à l'insertion et est acceptée ; auparavant, la fournir était refusé et l'omettre
  écrivait un enregistrement n'appartenant à personne. Un enregistrement dont la clé contient une partie vide peut
  être désigné (la partie vide donnée comme chaîne vide), donc modifié ou supprimé.
- Assistant IA : une question qui avait utilisé tous ses tours d'outils (`[ai] max_iterations`, 8 par défaut) se
  terminait sur « pas de réponse » et une erreur — rien pour ce que les tours avaient coûté. Elle se termine
  maintenant sur une réponse de clôture, demandée outils désactivés : ce qui a été fait, ce qui a été trouvé, ce
  qui reste, et que l'utilisateur peut demander de continuer. Surveillance → Usage de l'IA affiche un tel tour comme
  « Limite de tours ». Une procédure qui écrit plusieurs enregistrements demande plus de tours qu'une question :
  augmentez `max_iterations` (Administrer → App → Assistant IA) là où les outils d'écriture sont activés.
 dans une fenêtre trop basse pour toute la page, les panneaux étaient écrasés au lieu
  que la page défile — la liste des outils coupée, les dernières questions invisibles sauf à dézoomer le navigateur.

## 7.0.79 — 2026-11-19

- **Point d'accès MCP : se connecter au lieu de coller un jeton (OAuth).** Un client à qui l'on ne donne que
  l'adresse de `/mcp` — un connecteur personnalisé dans Claude Desktop ou claude.ai — trouve désormais la connexion
  par lui-même : le navigateur ouvre Liberty, l'utilisateur se connecte comme d'habitude (mot de passe ou SSO) et
  autorise le client sur une page de consentement ; rien à créer, rien à coller. Liberty est son propre serveur
  d'autorisation (OAuth 2.1 tel que la spécification MCP le décrit : découverte sous `/.well-known/`,
  enregistrement du client, code d'autorisation avec PKCE, jeton de rafraîchissement tournant), et rien n'est
  stocké : l'enregistrement du client, le code et le jeton de rafraîchissement sont des jetons signés. L'accès est
  le même qu'avec un jeton collé — les permissions et le périmètre de données de l'utilisateur, relus à chaque
  appel, permission `mcp:use` — et prend fin de la même façon : changement de mot de passe, compte désactivé ou
  perte de `mcp:use`. Le consentement dure `[ai] mcp_token_max_days` ; ensuite l'utilisateur autorise de nouveau
  le client. Un jeton d'accès personnel collé en en-tête de requête fonctionne toujours (Claude Code, scripts).
  Derrière un proxy, renseignez `[app] public_url` (Administrer → App) avec l'adresse à laquelle les utilisateurs
  joignent le serveur : les adresses publiées par la connexion sont construites dessus.

## 7.0.78 — 2026-11-18

- **Rapport d'usage de la licence.** Une installation sous licence signale une fois par jour à l'outil de gestion des
  licences quel environnement elle est, sa version — celle du framework (`liberty-next`) et, quand les applications
  sont installées, la leur (`liberty-apps`), un rapport chacune — et son nombre de comptes actifs — rien d'autre : aucun chiffre des
  applications, aucun nom, aucune donnée. Il est envoyé par une tâche nomaflow livrée par le framework,
  `liberty-usage-report`, volontairement visible : elle figure sous Nomaflow → Tâches, chaque exécution montre ce
  qui a été envoyé et la réponse de l'outil, un envoi refusé ou impossible est l'erreur de l'exécution, et elle se
  lance, se met en pause ou se replanifie comme toute tâche (sa première modification l'écrit dans `jobs.toml`). La
  tâche n'existe que là où il y a une clé de licence ; `[license] usage_url` (Administrer → App → Licence) est
  l'adresse du rapport — vide, rien n'est envoyé.
- `[app] environment` (Administrer → App) : ce qu'est l'installation — « production », « test »… — nommé dans ce
  rapport.
- nomaflow : le framework peut livrer ses propres tâches (`liberty.jobs.builtin`), ajoutées à la liste sauf si
  `jobs.toml` contient une tâche du même identifiant.
- Assistant IA : **joindre un fichier à une question**. Un trombone dans le chat permet de donner à l'assistant un
  fichier à lire : une image (une capture d'écran d'erreur), un PDF (une procédure), un classeur ou un CSV (une
  liste à comparer avec ce que contient l'installation), un fichier texte ou un journal. Une image et un PDF sont
  transmis tels quels au modèle ; un classeur, un CSV et un fichier texte le sont sous forme de texte — la première
  feuille, le séparateur détecté, coupés au-delà d'une taille avec une marque sur le fichier. L'assistant ne fait
  que le lire : rien n'est chargé dans une table, rien n'est conservé. Le fichier reste avec la conversation tant
  qu'elle est ouverte ; la conversation enregistrée n'en garde que le nom, et une question reprise indique que son
  fichier n'est plus là. `[ai] attachment_max_mb` (10 ; Administrer → App → Assistant IA ; 0 = aucune pièce jointe).
  Un fichier compte en jetons d'entrée à chaque question de sa conversation.
- Un serveur lancé depuis une copie du dépôt des applications (développement) connaît désormais la version des
  applications — d'après le `pyproject.toml` du dépôt — alors qu'il ne la connaissait que pour un wheel installé ou
  un bundle matérialisé : le rapport d'usage, le journal des mises à niveau et la page des notes de version la
  nomment.
- **Point d'accès MCP : `/mcp` était inaccessible sur un vrai serveur.** Le point d'accès ne répondait qu'à `/mcp/` ;
  `/mcp` sans barre finale — l'adresse donnée à un client — tombait sur la page de l'application, qui refuse un POST
  (405) : la vérification du connecteur de Claude indiquait « Connecting to the server — 405 ». Le défaut est passé
  inaperçu parce que les tests tournaient sans la page et suivaient la redirection qui existe alors. Le point d'accès
  est désormais routé sur `/mcp` lui-même, avant la page. En 7.0.77, donner au connecteur `https://<serveur>/mcp/`
  avec la barre finale. Les adresses de découverte OAuth (`/.well-known/oauth-protected-resource`,
  `oauth-authorization-server`) répondent maintenant un simple 404 au lieu de la page.

## 7.0.77 — 2026-11-18

- **Point d'accès MCP** (`/mcp`) — les outils de l'assistant depuis un client externe : Claude Desktop, claude.ai ou
  Claude Code atteignent une installation Liberty par un connecteur personnalisé et agissent en tant qu'utilisateur
  Liberty. Rien des outils n'est réécrit : le client se voit proposer ce que l'utilisateur a dans le chat, un appel
  passe par les mêmes contrôles de permission et le même périmètre de données, et chaque appel figure dans
  l'enregistrement d'usage (Surveillance → Usage de l'IA) sous le canal `mcp`. Les outils dont le résultat est une
  carte du chat Liberty (les propositions de génération) ne sont pas proposés ; un outil qui enregistre quelque
  chose le signale au client. Désactivé par défaut : `[ai] mcp_enabled` (Paramètres → App → IA, appliqué sans
  redémarrage). Nécessite le nouvel extra `mcp` — le paquet officiel `mcp` — inclus dans `liberty-next[all]` et
  dans l'image.
- **Jetons d'accès personnels** — ce qu'un utilisateur donne au connecteur à la place d'une connexion. Un
  utilisateur détenant la nouvelle permission `mcp:use` en crée un dans son profil (le nouvel onglet **Jetons
  d'accès**, ou `POST /auth/tokens`) : il n'est affiché qu'une fois et n'est pas conservé, valable 90 jours par
  défaut et `[ai] mcp_token_max_days` (366) au plus. Le compte est relu à chaque appel : le jeton porte les droits
  de l'utilisateur à l'instant, jamais plus ; il prend fin à son expiration, quand le compte est désactivé ou perd
  `mcp:use`, et quand le mot de passe du compte change — c'est ainsi qu'on met fin à un jeton qui a fuité (il n'y a
  pas de liste de jetons à révoquer un par un). Un jeton personnel n'ouvre que le point d'accès MCP ; le reste de
  l'API le refuse. Pour connecter Claude : un connecteur personnalisé sur `https://<serveur>/mcp` avec l'en-tête de
  requête `Authorization: Bearer <jeton>`.
- Assistant IA : `sql_query` exécute une requête comme le fait son écran. Depuis sa première version l'outil appelait
  le connecteur directement — un « simple exécuteur SQL », selon la documentation même de la route — et tout ce
  qu'apporte un écran manquait : les libellés et formats des colonnes, les filtres de l'écran, les filtres par
  dictionnaire, l'environnement de la page. Il passe désormais par la même fonction que la route des écrans
  (`web/connectors.select_events`, extraite de la route en flux, qui l'utilise aussi). L'outil accepte `filters` —
  `{colonne: valeur}`, transmis comme les liaisons de dictionnaire du framework (ce qu'envoie un filtre de tableau de
  bord) : le connecteur trouve la colonne, type et nettoie la valeur, avec ou sans écran ; une plage s'écrit
  `<colonne>_from` / `<colonne>_to`. Un filtre qui ne correspond à aucune colonne est refusé au lieu d'être ignoré.
  Sur une installation JD Edwards, « les types UDC du système 01 » ou « l'élément de données AN8 » devient un seul
  appel, au lieu de lire la table 200 lignes à la fois.
- `describe_instance` et `search_catalog` indiquent le connecteur d'un écran quand ce n'est pas celui de
  l'application (l'assistant appelait `nomajde.f0004_get` pour une requête située sur `jdedwards`).
- Assistant IA : les applications livrent des outils. `ai.toml` accepte `[ai.<app>.tools.<id>]` — une fonction des
  plugins de l'application (`callable = "module:fonction"`, un des points d'entrée `j_`), la description d'après
  laquelle le modèle le choisit, et la permission requise pour l'utilisateur (`plugin:<callable>` sauf si une autre
  est indiquée). Le modèle le voit sous le nom `<app>_<id>`, avec pour arguments les paramètres de la fonction (types
  d'après les annotations, descriptions d'après la docstring) ; `connectors`, `settings` et `ctx` sont fournis par le
  serveur, jamais par le modèle. Un outil n'est proposé qu'à un utilisateur détenant sa permission, seulement quand
  son application est chargée (un connecteur sous licence sans sa clé ne livre rien) et ouverte à l'assistant ; une
  fonction qui n'est pas un point d'entrée de plugin, ou qui ne peut pas être importée, est écartée avec un
  avertissement. En lecture seule par contrat. Édités sous **IA → Outils**, appliqués au rechargement sans
  redémarrage ; `[ai] app_tools = false` (Paramètres → App → IA) les désactive tous.
- Paramètres → IA : un enregistrement ne supprime plus ce que la page n'affiche pas — les questions de démarrage par
  langue (`l.fr`) étaient perdues à chaque enregistrement, les groupes de questions d'un écran quand ses questions
  étaient modifiées.
- La vue Synthèse de la grille fonctionne sur une requête Oracle : sa colonne de décompte s'appelle `_count`, nom
  qu'Oracle refuse sans guillemets (ORA-00911) — toute synthèse sur un pool Oracle échouait. Le nom est désormais
  entre guillemets dans le SQL généré.
- Assistant IA : les conversations sont conservées pour l'utilisateur. Le volet de chat enregistre chaque
  conversation sur le serveur (le stockage des vues enregistrées par utilisateur, un nouveau type `chat`) et non plus
  seulement dans le navigateur : un bouton **historique** les liste — reprendre, supprimer — et elles suivent
  l'utilisateur d'un appareil à l'autre. Ce qui est conservé est ce que l'utilisateur a vu (les questions et les
  réponses) ; une conversation reprise relit ses données. 30 conversations par utilisateur au plus, les plus
  anciennes supprimées.
- Assistant IA : les **notes**. Demandez à l'assistant de retenir quelque chose pour les conversations suivantes —
  une convention, une préférence, la définition d'un chiffre — et il propose une note sur une carte ; rien n'est
  enregistré tant que l'utilisateur ne l'accepte pas. Les notes de l'utilisateur pour l'application de la page (et
  celles valables pour toutes les applications) accompagnent ensuite ses questions. Elles sont privées,
  listées et supprimées dans le même panneau que les conversations (type `ai_note` du stockage des vues
  enregistrées).

## 7.0.76 — 2026-11-18

- Menus : une application est listée pour ce que l'utilisateur peut y ouvrir. **Un changement de comportement pour
  les utilisateurs restreints** : une entrée de tableau de bord était affichée dès que le tableau de bord existait et
  la page Explorateur de données à tout le monde ; un utilisateur ayant les permissions d'une seule application
  voyait donc toutes les applications dans le sélecteur — chacune avec un tableau de bord vide et un Explorateur sans
  modèle. Désormais une entrée de tableau de bord est affichée à qui peut lire au moins un de ses widgets de données
  (ou détient `dashboard:<id>` ou le `menu:<app>:<id>` de l'entrée ; un tableau de bord fait seulement de textes et de
  liens reste affiché), la page Explorateur de données à qui peut utiliser un modèle de cette application
  (`explorer:<app>:<modèle>`), et les liens sans permission (une page ouverte, une adresse externe) ne suffisent plus
  à lister une application. Rien ne change pour un super-utilisateur ou un rôle détenant `*`. Pour vérifier un rôle :
  Paramètres → Accès montre ce qu'il voit — l'éditeur de rôle suit la même règle (`GET /admin/access/menu-rules`).
  L'assistant IA, qui nomme les applications selon cette règle, suit.
- Image : les correctifs de sécurité du système de base sont appliqués à la construction (`apt-get upgrade` : apt,
  zlib) et `pyasn1` passe en 0.6.5 — l'analyse de l'image à la publication refusait 7 alertes HIGH, toutes corrigées
  en amont.
- Assistant IA : un enregistrement d'audit et d'usage. Chaque question posée à l'assistant est conservée dans
  `ly2_ai_call` (créée au démarrage, sur le pool d'authentification) : qui a demandé, depuis la page de quelle
  application, le modèle, les jetons (entrée, sortie, lus depuis / écrits dans le cache), la durée, l'issue, et
  chaque appel d'outil — son nom, sur quoi il a été appelé (le connecteur et la requête, le modèle, les mots-clés),
  s'il a échoué et pourquoi, sa taille et sa durée. **Jamais la question, la réponse ni une ligne renvoyée par un
  outil.** Une question abandonnée en cours de route est enregistrée avec ce qui s'était passé ; un stockage en
  panne n'interrompt jamais une conversation.
- **Surveillance → Usage de l'IA** (super-utilisateurs) : la période en chiffres — questions, utilisateurs, jetons
  avec la part lue depuis le cache, appels d'outils et échecs, durée moyenne — par utilisateur, jour, modèle et
  outil, et les dernières questions avec leurs appels d'outils (un clic sur un utilisateur les restreint).
  `GET /admin/ai-usage`.
- `[ai] usage_retention_days` (90 ; Paramètres → App → IA ; 0 conserve tout) : les questions plus anciennes sont
  supprimées avec la purge des notifications, et le stockage figure dans **Supervision → Rétention** (taille,
  aperçu, purge).
- Assistant IA : les outils répondent pour l'utilisateur connecté. **Un changement de comportement** : jusqu'ici
  `ai:chat` seul permettait à l'assistant d'exécuter toutes les requêtes de lecture des connecteurs qui lui sont
  ouverts (le périmètre de données s'appliquait, pas les permissions). Chaque outil vérifie maintenant ce que
  vérifient les écrans : `sql_query` demande `sql:<connecteur>:<requête>`, `api_call` `api:<connecteur>:<endpoint>`,
  les outils de l'Explorateur de données `explorer:<app>:<modèle>` ; `list_connectors`, `describe_instance`,
  `search_catalog` et les playbooks ne montrent que ce que l'utilisateur peut ouvrir (un écran par sa requête de
  lecture, une entrée de menu selon la règle du menu, une tâche par `job:<id>`) — une application sans rien pour
  l'utilisateur n'est pas nommée du tout, et un refus est le même pour une requête qui existe et une qui n'existe
  pas. Les outils d'exploitation et de génération sont proposés aux super-utilisateurs uniquement. Un utilisateur
  qui avait `ai:chat` sans les permissions `sql:` / `explorer:` d'une application obtient moins de réponses de
  l'assistant : les accorder, comme pour les écrans.
- Assistant IA : trouver une requête ou un écran ne demande plus de lire tout le catalogue. `list_connectors` ne liste
  que les requêtes de lecture (une requête d'écriture était listée alors que l'assistant ne peut jamais l'exécuter)
  et, sur une installation trop grande pour être listée en une fois, renvoie une vue d'ensemble — le modèle précise
  ensuite avec `connector` (la liste d'un connecteur) ou `search` (mots-clés sur le nom, le libellé ou la
  description). `describe_instance` accepte une `app`, et un nouvel outil, `search_catalog`, trouve un écran, une
  entrée de menu, un tableau de bord, un modèle de l'explorateur, une tâche ou un playbook par mot-clé. Sur une grande
  installation la liste complète était coupée à la limite des résultats d'outil — le modèle ne voyait pas une partie
  des requêtes — et repayée à chaque tour de la conversation.
- Assistant IA : la conversation est mise en cache à mesure qu'elle grandit. Dans une même question, chaque tour
  d'outils renvoyait les tours précédents — surtout leurs résultats d'outils — au plein tarif d'entrée ; ils sont
  maintenant lus depuis le cache de prompt (cache automatique sur la requête, en plus du point de cache du prompt
  système). L'outil d'évaluation affiche la part de l'entrée lue depuis le cache.
- Assistant IA : un jeu d'évaluation. `python -m liberty.ai.evals <fichiers de cas>` joue des questions sur un serveur
  en marche (le compte de `LIBERTY_E2E_USER` / `LIBERTY_E2E_PASSWORD` : les permissions et le périmètre de données
  font donc partie de ce qui est mesuré) et vérifie chaque réponse : les outils appelés, les textes et les chiffres
  qu'elle doit contenir, aucun appel d'outil en échec. Il donne le taux de réussite, les appels d'outils, les jetons
  et la durée ; `--out` conserve les résultats complets comme référence. À lancer à la main avant et après un
  changement du prompt, du modèle ou d'un outil ; les applications livrent leurs cas.
- Assistant IA : enregistrer Paramètres → App ne retire plus une partie des outils de l'assistant. L'enregistrement
  reconstruisait l'assistant sans les outils d'instance — `describe_instance`, les playbooks, l'Explorateur de
  données et les outils d'exploitation — si bien que jusqu'au redémarrage ou rechargement suivant il ne répondait
  qu'à partir des requêtes des connecteurs.
- Assistant IA : `sql_query` a son propre plafond de lignes — `[ai] sql_max_rows` (200 par défaut, Paramètres → App →
  IA). Il héritait du `max_rows` du pool, dimensionné pour la grille (lignes en flux) : sur un pool à 500 000, une
  question pouvait lire une table entière dans un seul résultat d'outil. Au-delà du plafond le résultat indique
  `truncated` et demande au modèle de ne pas compter ni additionner les lignes reçues ; le modèle peut en demander
  moins avec `limit`.
- Pools : `[connectors] pools_path` dans app.toml désigne un fichier local dont les `[pools.*]` remplacent les pools
  de même nom de connectors.toml (un pool qu'il ne cite pas vient toujours de là) — pour le serveur, les CLI
  (`liberty-ops` sauvegarde / doctor, `liberty-admin`, `liberty-connectors`) et le rechargement à chaud ; l'éditeur
  des pools enregistre alors dans ce fichier. Pour un poste de développement dont connectors.toml est celui du dépôt
  des applications : ses propres hôtes et mots de passe restent hors du fichier partagé, les connecteurs qu'on y
  modifie sont toujours commités. Non renseigné (par défaut), rien ne change.
- Les éditeurs des pools et des connecteurs n'aplatissent plus les références `${VAR}` à l'enregistrement : l'éditeur
  lit les valeurs résolues, l'enregistrement réécrivait donc la valeur résolue — `${POSTGRES_HOST:-pg}` devenait
  l'hôte vers lequel il pointait, et un changement ultérieur de l'environnement restait sans effet sur ce pool. Une
  valeur laissée telle quelle est désormais réécrite sous forme de référence ; une valeur modifiée est écrite telle
  que saisie. Un mot de passe donné par une référence `${VAR}` n'est plus chiffré en une copie `ENC:` de la référence.
- `./start.sh` charge `config/app-dev.toml` quand il existe et que `LIBERTY_APP_CONFIG` n'est pas défini — les
  réglages propres d'un développeur (ignorés par git), le `config/app.toml` commité reste tel que livré.

## 7.0.70 — 2026-10-30

- nomaflow : le détail d'une exécution a un bouton **Retour** — vers la page d'où elle a été ouverte (la liste des
  tâches par le statut d'une tâche, la liste des exécutions, une exécution parente) ; ouverte depuis un lien, vers la
  liste des tâches.

## 7.0.69 — 2026-10-30

- Comptes : un nouveau mot de passe à la première connexion. Un compte créé — ou réinitialisé par un administrateur —
  avec un mot de passe temporaire (« Demander un nouveau mot de passe à la prochaine connexion » dans Paramètres →
  Accès, coché par défaut pour un nouvel utilisateur ; `liberty-admin create-user / set-password --must-change`)
  s'ouvre sur une page « Choisissez votre mot de passe » ; tant que ce n'est pas fait, le serveur refuse tout appel
  sauf le changement lui-même (403 « password change required » — imposé par le serveur, pas seulement par la page).
  Comptes locaux uniquement : un compte SSO n'est jamais concerné.
- Connexion : « Mot de passe oublié ? ». L'utilisateur indique son identifiant et l'e-mail du compte ; quand les deux
  correspondent à un compte local, un lien est envoyé — valable une heure, et une seule fois (il est lié au mot de
  passe pour lequel il a été émis). La réponse est la même qu'ils correspondent ou non : elle ne révèle jamais qui a
  un compte ; les demandes sont limitées par adresse. Proposé quand le SMTP est configuré (`[notify]`) ; le lien pointe
  vers la nouvelle `[app] public_url` (Paramètres → App), sinon l'adresse du navigateur. Nouvelles routes publiques :
  `POST /auth/forgot-password`, `POST /auth/reset-password`.
- nomaflow : une étape peut être désactivée pour une installation — `disabled_steps = ["SECURITY_LDAP"]` sur le job,
  une case à cocher dans l'éditeur d'étape. Elle ne s'exécute jamais, même quand une exécution ou un préréglage
  sélectionne toutes les étapes (la boîte d'exécution la montre désactivée et non sélectionnable) ; elle est
  enregistrée comme ignorée, pas en échec. Un réglage de l'exploitant comme la planification : l'installateur des
  applications le conserve, et le job ne paraît pas modifié (les corrections de l'éditeur sur ses autres étapes
  arrivent donc toujours) — contrairement au `enabled` d'une étape, valeur par défaut de l'éditeur qu'une exécution
  peut remplacer.
- `./liberty apps` et `./liberty upgrade --apps` redémarrent liberty-next après l'installation du wheel quand la pile
  tournait déjà : `docker compose up -d` ne recrée qu'un conteneur dont la configuration a changé, donc lors d'une mise
  à jour le serveur gardait les plugins et la configuration chargés avant, jusqu'à un `./liberty restart` manuel. Une
  première installation (le conteneur créé par ce même `up -d`) n'est pas redémarrée deux fois.

## 7.0.68 — 2026-10-29

- nomaflow : une étape peut laisser le job continuer quand elle échoue — `continue_on_failure = true` (sur l'étape, ou
  pour toutes les étapes avec les `step_defaults` du job ; une case à cocher dans l'éditeur d'étape). Après ses
  tentatives, l'étape est enregistrée en échec, les suivantes s'exécutent et l'exécution finit en échec avec « N
  step(s) failed, the others ran — <étape> : <erreur> ». Pour un job qui enchaîne des traitements indépendants, où
  l'échec d'une partie ne doit pas sauter les autres. Par défaut, rien ne change : une étape en échec arrête le job.
- Connecteurs API : un serveur par environnement. Avec plusieurs environnements JDE sur un même connecteur SQL
  (`pools`), ses appels AIS vont à l'AIS de l'environnement à l'écran — `pool` nomme l'environnement du serveur du
  connecteur, `targets` donne les serveurs des autres environnements (URL, utilisateur, mot de passe, jeton,
  vérification TLS ; les points d'accès restent partagés). Personne ne choisit le serveur : il suit l'environnement
  choisi dans le menu, le `pool` d'une étape de job (tout type d'étape désormais), et couvre les actions (`call_api`),
  les plugins (`nomajde/ais.py`), `/api/http` et l'assistant. Un appel pour un environnement de ces connecteurs sans
  serveur est refusé (« no target for pool … »), jamais envoyé au serveur par défaut (souvent la production).
  Paramètres → Connecteurs → Environnements les édite (mots de passe chiffrés à l'enregistrement) et signale un
  environnement sans serveur ; Paramètres → Intégrité aussi. L'installateur des applications conserve le `pool` /
  les `targets` d'une installation comme ses pools, et apporte quand même les nouveaux points d'accès de l'éditeur.
- Actions : une étape `confirm` pose de nouveau sa question. Aucun écran ne transmettait la boîte de dialogue au
  moteur d'actions (le formulaire, le menu de ligne, la barre d'outils, l'édition en masse) : un `confirm` ne faisait
  qu'ajouter un avertissement et la chaîne continuait sans demander — dont « Close this period? » / « Reopen this
  period? » de nomademo.
- Actions : le message d'un `confirm` ou d'un `notify` se remplit comme un modèle `open_url` — `{CHAMP}`,
  `{INPUT.x}`, un chemin de la chaîne, les variables intégrées — et `#POOL#` nomme l'environnement de l'écran : le
  pool choisi dans le menu quand le connecteur de l'écran l'a, sinon le pool de ce connecteur — celui où vont ses
  appels AIS. « Reset the password of {ULUSER} on #POOL#? ». (`/api/connectors` donne le nom du pool par défaut de
  chaque connecteur SQL avec ses noms de pools.)

## 7.0.67 — 2026-10-29

- Formulaire : un champ date-heure (format `datetime` / `timestamp`) se modifie avec son jour et son heure — le
  sélecteur de date et un champ heure (`hh:mm` ou `hh:mm:ss`) — au lieu du seul jour, qui l'enregistrait à minuit
  (`common/DateTimePicker`). En lecture seule, une date-heure avec fuseau s'affiche à l'heure locale, comme la grille
  (elle affichait la valeur UTC brute).
- Écritures : un horodatage `SYSDATE` prend le format date / heure du dictionnaire quand l'écran affiche la colonne
  dans un autre format — une heure JDE affichée en simple `number` (F00950.FSUPMT, F95921.RLUPMT, F0004.DTUPMJ…)
  recevait la date-heure brute, refusée par Oracle pour la colonne NUMBER (ORA-00932). Tout import « Mettre à jour ou
  insérer » de F00950 échouait ainsi (sa vérification par mise à jour n'envoie pas l'heure) ; depuis juin.
- Import : le contrôle des règles charge les listes de valeurs dont chaque ligne a besoin — une liste que la grille
  n'avait pas encore chargée (un import ouvert dès l'ouverture de l'écran) ou une liste restreinte par les valeurs de
  la ligne — au lieu de l'ignorer et de déclarer la ligne valide (`ZZ` passait comme langue). Une liste impossible à
  charger met la ligne en erreur.
- Formulaire : quand une action du cycle de vie échoue après l'écriture de la ligne (un appel d'API d'`on_insert` en
  erreur, avec `stop_on_error`), le formulaire reste ouvert avec l'erreur — le rafraîchissement le fermait et
  masquait le message. `onSaved` ne fait plus que rafraîchir ; le formulaire se ferme lui-même après un
  enregistrement ou une suppression réussis. Une action d'onglet demandant un rafraîchissement ferme toujours le
  formulaire (laissé ouvert, il garderait les valeurs chargées et un Enregistrer suivant les réécrirait).
- Formulaire : une action d'onglet dont la saisie est annulée n'affiche plus rien — elle affichait « <action> · OK ».
- Édition en masse : « Cloner la ligne » et le collage gardent toutes les valeurs, clés comprises, sauf une colonne
  remplie par une `SEQUENCE` (ses `rules`) : laissée vide, l'insertion en prend une nouvelle — et les lignes liées
  1:1 suivent la nouvelle clé (l'enregistrement cherchait la clé parente dans la mauvaise casse et l'insertion liée
  échouait sur sa clé étrangère). Les colonnes portent `sequence`.
- Éditeur SQL (et toute lecture) : une valeur binaire (un BLOB Oracle) revient en `(binary, N bytes)` — l'encodeur
  JSON échouait et la requête finissait en HTTP 500 brut ; l'éditeur SQL répond à toute autre erreur du pilote par
  son message.
- Un lien ouvert dans un navigateur neuf (aucune application mémorisée) ouvre sa page, son application
  sélectionnée — il arrivait sur l'accueil de la première application.
- Formats `url` / `email` / `color` (entrée du dictionnaire ou colonne) : la grille affiche un lien ouvert dans un
  nouvel onglet, un `mailto:`, une pastille de couleur à côté du code ; la saisie du formulaire reçoit un bouton
  d'ouverture, ou une pastille ouvrant le sélecteur de couleur du système. Seules les valeurs sûres : un lien est
  `http(s)` uniquement (`www.…` reçoit `https://`), un e-mail doit ressembler à une adresse, une couleur est un code
  hexadécimal ou `rgb()` — le reste reste du texte. Tri, filtre et export gardent la valeur brute.
- Dates : un sélecteur de date aux couleurs du thème (`common/DatePicker`) remplace le calendrier du navigateur —
  blanc, et différent d'un navigateur à l'autre — dans le formulaire, l'édition en masse de la grille, les filtres de
  colonne de la grille et les filtres du Data Explorer : un champ où une date peut encore être saisie (un jour
  impossible revient à la valeur) et le calendrier du sélecteur de période, avec Aujourd'hui et Effacer. La valeur
  reste une date ISO. Le calendrier est partagé (`common/MonthGrid`) ; son titre ouvre un choix du mois et de l'année
  (les 12 mois, l'année par flèches ou 12 à la fois) — dans le sélecteur de période aussi — : une date à un an d'ici
  en trois clics, pas douze. Un filtre de colonne sur une date-heure avec fuseau compare le jour local, celui
  qu'affiche la grille. Les champs date-heure du Data Explorer filtrent aussi avec lui (au jour).
- Data Explorer : un jour dans un filtre sur un champ date ou date-heure est ce jour entier — `≤` / la fin d'un
  « entre » gardent les lignes de ce jour après 00:00, `=` / `≠` veulent dire dans / hors de ce jour (ils comparaient à
  minuit).
- Dates : une date-heure portant son fuseau (un `timestamptz` PostgreSQL, `…+00:00`) s'affiche à l'heure locale du
  navigateur (`2026-10-29 00:54:08`), comme les jours du filtre de période — elle s'affichait en UTC brut, un contrôle
  fait à 00:54 à Paris se lisant la veille. Les valeurs sans fuseau (`DATE` Oracle, dates JD Edwards) restent telles
  quelles.
- La période des filtres avancés remplit son champ comme les autres saisies, à leur hauteur (elle laissait un vide et
  se plaçait plus haut que ses voisines).
- Écrans : une colonne date des filtres avancés est une période — le sélecteur de dates des tableaux de bord
  (préréglages et calendrier sur deux mois), envoyée en `<COL>_from` / `<COL>_to` — au lieu d'une date exacte. Le
  nouveau `filter_period` d'une colonne (groupe Filtre du Visual Designer) fixe le préréglage à l'ouverture de l'écran
  (`last7`… ; vide : toutes les lignes) ; le premier chargement automatique l'applique déjà. Un lien ou un rebond
  passant une date sur une colonne date ouvre ce jour-là.
- Périodes sur une colonne date : une période finissant un jour couvre tout ce jour (`< le lendemain`) — colonne
  date-heure, ou colonne date portant une heure (`DATE` Oracle, horodatage déclaré en date). Elle s'arrêtait à 00:00 — une période finissant aujourd'hui, ou un seul jour, perdait les lignes de ce jour — sur les
  écrans comme sur les tableaux de bord.
- Développement : des tests de non-régression de bout en bout (`frontend/e2e/`, Playwright, `npm run e2e`) pilotent les
  écrans de données sur un serveur réel et vérifient ce qu'ils enregistrent en base — le formulaire (ajout sur
  plusieurs onglets, duplication, suppression), l'édition en masse (ajout, modification, clonage, suppression), les
  actions du cycle de vie et le menu de ligne ; uniquement des enregistrements de test, jamais lancés en CI.
- Verrou d'enregistrement : un enregistrement ouvert dans un autre onglet ou par un autre utilisateur s'ouvre désormais
  en lecture seule avec le bandeau « verrouillé par », même quand cet onglet s'est connecté après la prise du verrou.
  Le serveur refusait bien le second verrou, mais le navigateur ne connaissait que les verrous pris pendant sa
  connexion : le formulaire restait modifiable.
- Visual Designer : un enregistrement ne réécrit que les écrans modifiés. Les autres gardent leur table telle qu'elle
  est dans `screens.toml` (les clés que le modèle ignore — un `l` au niveau de l'écran —, un `key_columns` explicite),
  et l'écran modifié est écrit sans ses valeurs par défaut, dans l'ordre des clés du fichier — modifier un libellé
  change une ligne. L'enregistrement écrivait toutes les valeurs par défaut de tous les écrans (le fichier grossissait
  de 15 % : 30 724 → 35 300 lignes sur celui des applications) et perdait les clés que le modèle ignore.
- Interne (aucun changement de comportement) : `liberty/web/admin.py` (3 800 lignes) devient le paquet
  `liberty/web/admin/`, un module par section (versions, éditeurs, assistant, catalogues de modules, thème, jobs,
  paramètres de l'application, usages / paquets, propositions, clonage, suppression, renommage…) — les routes
  s'enregistrent dans le même ordre, chaque nom reste importable depuis `liberty.web.admin` ; les fonctions de texte
  SQL du connecteur (découpage de l'ORDER BY, enveloppes d'agrégat / de filtre, marqueurs de schéma / dblink) sont dans
  `liberty/connectors/sqltext.py`. Interface : l'analyseur et le générateur de l'assistant SQL sont dans
  `services/sqlParse.ts`, les fonctions de colonne de la grille dans `resultColumns.ts` et sa cellule d'édition dans
  `EditCell.tsx` (tous testés), son menu de ligne dans le hook `useRowMenu.tsx`, son édition en masse (modifications en attente, lignes
  nouvelles / supprimées / cochées, presse-papiers, l'enregistrement et ses actions de ligne) dans le hook
  `useBatchEdit.ts`, son import (fichier, boîte d'import, collage : correspondance des en-têtes, contrôle des
  règles, report des lookups) dans le hook `useImport.ts` ; le verrou d'enregistrement du formulaire est le hook
  `useRecordLock.ts` ; la saisie avant action (`prompt_fields`), copiée dans les deux, est un seul hook
  `useActionPrompt.tsx`, et les éditeurs partagent leur cadre, leur barre d'outils et leur ligne vide
  (`common/builderShell.ts`).

## 7.0.66 — 2026-10-29

- Référence développeur → Impact : chaque entité de la configuration (pools, connecteurs, requêtes, endpoints API,
  éléments du dictionnaire, écrans, éléments de menu, graphiques, tableaux de bord, actions partagées, modèles
  Explorer, jobs, règles de notification, blocs IA) avec ce qu'elle utilise et ce qui l'utilise, de proche en
  proche — ce qu'atteint une modification, compté par type (une requête → ses écrans → les éléments de menu qui les
  ouvrent, les graphiques → leurs tableaux de bord, les jobs et actions qui l'exécutent) ; l'arbre « utilisée par »,
  les utilisations directes et tout ce dont l'entité a besoin ; un nœud recentre la vue (avec Retour), « Ouvrir dans
  l'éditeur » mène à son éditeur ; les entités que rien ne référence (points d'entrée exceptés) et les références
  vers des entités non définies sont listées (`/admin/dev/impact`). Les liens sont le parcours des dépendances de
  Package & Deploy.
- Package & Deploy / promotion : un élément de menu emporte désormais sa cible — le parcours ne suivait que les
  types d'élément de la v1 (table / form / chart), un élément `screen`, `query`, `endpoint` ou `job` n'atteignait
  que son connecteur ; un tableau de bord nommé `<app>.<id>` (comme les menus le nomment) se résout dans son
  application et non dans la première qui porte cet id (`overview` existe dans plusieurs) ; une règle de
  notification emporte l'écran ou les jobs que nomme son déclencheur.
- Référence développeur → Ligne de commande : chaque commande installée avec le paquet, lue depuis ses points
  d'entrée et son analyseur d'arguments — son rôle, son usage (à copier), les options de toutes les commandes, chaque
  sous-commande avec ses arguments (valeur, défaut, choix, obligatoire, répétable) ; à gauche, les commandes avec une
  recherche (`/admin/dev/cli`). La section ligne de commande du rapport technique en est tirée et liste désormais les
  arguments de chaque commande. `liberty-crypto` et `liberty-license` construisent leur analyseur dans
  `build_parser()` comme les autres commandes.
- Référence développeur → Impact : les groupes de gauche démarrent repliés, avec Tout déplier / Tout replier ; une
  recherche ou le filtre des inutilisées ouvre les groupes qui ont des résultats.
- Documentation de l'API : les réponses des principales routes de lecture — connecteurs (liste, description,
  exécution d'une requête, appel d'un endpoint, schémas, import), menus, écrans, adresses externes, Data Explorer
  (modèles, champs d'un modèle, requêtes agrégées et détail, analyses / tableaux de bord enregistrés) et nomaflow
  (jobs, exécution immédiate, exécutions, détail d'une exécution) — sont
  documentées (`/docs`, Référence développeur → API : la section Réponse). De la documentation seulement : déclarées à
  côté des réponses d'erreur, les routes renvoient exactement la même chose ; un test valide le JSON de chaque route
  contre son modèle pour que la documentation ne puisse pas diverger.
- Référence développeur → Ligne de commande : les commandes à gauche démarrent repliées, avec Tout déplier / Tout
  replier.
- `liberty-crypto` n'a plus de commande `decrypt` : un secret n'est jamais réaffiché en clair depuis la ligne de
  commande (un terminal, un journal, l'historique du shell gardant `--master-key`). Rien ne l'utilisait — le serveur,
  les pools et les jobs (les étapes LDAP et piste d'audit de nomasx1 qui lisent `settings_applications`) déchiffrent
  dans leur propre processus ; `encrypt` et `is-encrypted` restent. Pour changer un secret, chiffrer la nouvelle valeur.
- Rapports de documentation : chaque rapport généré est conservé sur le serveur (`<dossier de config>/.reports/`, à
  côté de `.versions/`, donc dans une sauvegarde) avec qui l'a produit, la langue et les sections ; la page du rapport
  liste ses copies pour les télécharger à nouveau ou les supprimer (`/admin/dev/report-copies`), la page Rétention
  montre leur nombre et leur taille. Une copie qui ne peut pas être écrite ne bloque jamais le téléchargement.
- Référence développeur → API : l'exemple de requête / de réponse d'une route n'est plus écrasé sur une ligne dans son
  détail (le bloc rétrécissait quand le détail défilait) ; de même pour la liste d'erreurs de l'import Excel de la
  grille.

## 7.0.65 — 2026-10-29

- Référence développeur (une nouvelle page dans la barre latérale, superutilisateur ; de la
  documentation, rien ne s'y modifie) : chaque paramètre de app.toml, lu depuis le code en cours
  d'exécution — les sections à gauche avec ce qui n'est pas encore dans l'interface, la grille à
  droite (type, l'écran qui le modifie ou pourquoi il reste dans le fichier / l'environnement, les
  modules qui le lisent, défaut ; filtres, export), et une ligne ouvre le détail avec chaque ligne de
  code qui le lit (`/admin/dev/config`).
- Paramètres → App : chaque paramètre de app.toml se règle maintenant depuis l'écran — nouvelles
  sections Journal du serveur (format console, le fichier sur disque ou désactivé, sa taille et sa
  rotation), Connexion (stockage des comptes et son pool, émetteur et durées des jetons, limitation
  des connexions), nomaflow (actif ou non, pool, lignes de journal par exécution, espace de travail,
  téléversement maximal) et Paquets de changements (actif ou non, pool, rétention) ; le sous-chemin
  (`base_path`), les attributs OIDC lus depuis les claims et le secret de session (stocké chiffré),
  les outils Explorateur de l'assistant, le pool de la boîte de réception. Ce qui reste dans le
  fichier — les chemins des fichiers de configuration, l'algorithme de signature, la clé maîtresse
  et le secret JWT — est listé en lecture seule avec la raison. Un test échoue désormais quand un
  nouveau paramètre n'est ni modifiable ni expliqué.
- Paramètres → App : modifier seulement les paramètres de notification active maintenant
  Enregistrer (ils n'entraient pas dans la détection des modifications).
- Référence développeur → API : chaque route du serveur en cours d'exécution — méthode, chemin,
  résumé, le module auquel elle appartient (par catégorie : Accès, Espace de travail,
  Fonctionnalités, nomaflow et déploiement, Paramètres, Exploitation, Assistant) et l'accès qu'elle
  exige, lu depuis le code (public, tout utilisateur connecté, superutilisateur, ou la permission
  vérifiée comme `sql:{connector}:{query}`) ; une route s'ouvre sur son gestionnaire (fichier:ligne),
  sa description, ses paramètres, sa requête (ses champs et un exemple JSON) et sa réponse (depuis
  les modèles déclarés) ; liens vers /docs et /redoc (`/admin/dev/api`). La
  Configuration affiche maintenant le libellé de chaque paramètre tel que dans son écran.
- Référence développeur → Modèle de données : les tables du framework (comptes, nomaflow, paquets de
  changements, vues enregistrées, notifications — depuis leurs modèles : colonnes, types, clés,
  références) et les tables déclarées par chaque connecteur — la table physique de sa requête de
  lecture, sa clé, ses requêtes, les écrans / tableaux de bord / graphiques / tâches / modèles de l'Explorateur qui l'utilisent, les
  tables liées (les tables imbriquées des écrans, cliquables) et ses colonnes avec les libellés du
  dictionnaire et les écrans qui les montrent (une table qu'aucun écran ne montre — la requête d'un
  tableau de bord — lit ses colonnes dans la liste du SELECT de son SQL) (`/admin/dev/data`). Configuration : l'en-tête compte ce
  qui se modifie dans un écran, ce qui reste dans le fichier / l'environnement et ce qui n'est pas
  dans l'interface, et un filtre d'état remplace la case à cocher.
- L'espace Liberty Next (superutilisateur) : les pages du framework ne sont plus listées sous le menu de chaque
  application — elles forment un espace à part, choisi dans le sélecteur d'applications comme une application ou par le
  nouveau bouton de la barre du haut (qui ramène à la dernière application). La page Paramètres est éclatée : chaque
  éditeur est sa propre page (`/liberty/<page>`, chacune avec le bouton « recharger la configuration »), regroupées par
  usage — Construire, dans l'ordre où se monte une application (assistant d'écrans, connecteurs, dictionnaire, écrans,
  menus, actions, graphiques, tableaux de bord, modèles de l'Explorateur, modèles de rapport, règles de notification,
  IA, intégrité), Administrer (app, pools, accès,
  thème), Exploiter (supervision, tâches), Déployer (paquet, modifications, historique), Documenter (référence
  développeur, rapports de documentation, notes de version). Paquet, Modifications et Intégrité quittent l'application
  nomaflow (liberty-apps 0.1.3). Les anciens liens `/settings?tab=…` et `/nomaflow/package | changes | integrity`
  redirigent vers les nouvelles pages ; les éditeurs s'ouvrent sur la dernière application utilisée ; les messages qui
  renvoyaient à « Paramètres → … » nomment le nouvel emplacement.
- Liberty Next → Documenter → Rapports de documentation (superutilisateur) : le rapport d'implémentation et le rapport
  technique, choisis par deux cartes ; les sections à inclure, la langue, le libellé de date de la page de garde, PDF ou Markdown
  (`/admin/dev/reports`). Le rapport technique documente la version à partir du code en cours d'exécution
  (architecture, modèle de données, référence de configuration et ses écarts, API avec l'accès de chaque route, lignes
  de commande, paquetage, références dans le code) ; le rapport d'implémentation documente l'installation (composants
  actifs, applications et menus, écrans, connecteurs et pools avec leur état de chargement, tableaux de bord /
  graphiques / modèles de l'Explorateur, tâches, règles de notification, rôles et utilisateurs, dictionnaire, réglages
  et API en annexe), secrets masqués.
- Rapports PDF : un tableau aux identifiants longs (noms de requêtes, chemins) ne dépasse plus la marge
  droite — les cellules les coupent après `_`, `.` ou `/`. Référence développeur → Configuration et le rapport
  technique affichent un chemin par défaut sous la forme `${LIBERTY_APPS_DIR}/…` au lieu du chemin absolu du serveur.
- Installable comme une application (PWA) : Chrome / Edge proposent « Installer » et Safari « Ajouter au Dock » —
  Liberty Next s'ouvre dans sa propre fenêtre, au nom de l'instance (le nom d'application du thème). Le service
  worker ne met rien en cache : chaque requête part au serveur comme dans le navigateur, une nouvelle version est donc
  prise au chargement suivant et aucune donnée ne reste sur le poste. Nécessite HTTPS (ou localhost) ; fonctionne
  sous `[app] base_path`. Icônes 192 / 512 px, maskable et Apple.
- nomaflow sans superutilisateur : `nomaflow:view` suit les tâches (liste, planning, exécutions avec leur journal et
  leurs fichiers), `job:<id>` (`job:*` pour toutes) lance une tâche, dépose son fichier et annule ses exécutions — la
  permission qu'une entrée de menu de tâche demande déjà — et `nomaflow:edit` crée, modifie, supprime, suspend et
  reprend les tâches et applique le changement (`POST /admin/jobs/reload`, la partie tâches du rechargement) ; edit
  inclut view. Les politiques de rétention / d'exécutions manquées, leurs lancements manuels et l'export d'une tâche
  restent au superutilisateur. Accordé dans Accès → Autres accès → nomaflow ; les pages nomaflow du menu n'apparaissent
  qu'à qui détient view (ou une autorisation de menu), et l'application nomaflow apparaît dans le sélecteur avec son
  connecteur (`sql:nomaflow:*`). Modifier les tâches est un droit fort : leurs étapes exécutent du SQL et du Python
  autorisé sans restriction de lignes. La fenêtre « Lancer avec paramètres » ne lit que la tâche lancée
  (`GET /admin/jobs/{id}/definition`).
- Catalogues de modules (catalogue v2, étape 1) : un bloc `[[modules]]` à côté des presets décrit un module
  d'application entier — un écran par table avec sa clé, ses colonnes de grille, ses onglets de dialogue et ses onglets
  de détail (l'écran enfant et la clé qu'il hérite), et le dossier de menu — colonnes nommées par élément de données, le
  préfixe JDE résolu plus tard depuis le schéma réel (`liberty/modules.py` : modèle, chargement, validation du graphe
  des détails). Appliquer un module (`/admin/assistant/modules`, `…/{id}/preview`, `…/{id}/apply`,
  superutilisateur) : l'aperçu lit les tables réelles et donne, par écran, le préfixe trouvé, les colonnes, les éléments
  de données absents de la table, ce qui est nouveau et ce qui existe ; l'application écrit les nouvelles requêtes de
  lecture (`<écran>_get`, triées par la clé), les écrans en lecture seule avec leurs onglets de détail (filtrés sur la
  clé héritée, masquée), le dossier et les entrées de menu — en ajout, l'existant n'est jamais écrasé, les trois
  fichiers validés avant toute écriture — puis les entrées de dictionnaire de ses tables sous le périmètre de
  l'application (libellés JDE, formats, listes UDC) et un rechargement. Une table ou une colonne clé introuvable le
  bloque. Un détail peut être un-à-un (`cardinality = "one"` : le formulaire de l'enfant en onglet, pas une grille) ;
  un écran peut joindre une table de référence pour quelques colonnes (`[[modules.screens.joins]]` — le nom de
  l'adresse sur la liste des clients), placées dans l'ordre de colonnes du module ; `filters` nomme les colonnes du
  panneau de filtres avancés (filtrées en base avant le chargement des lignes, colonnes jointes comprises) ;
  `?replace=1` réécrit sur place les
  requêtes, écrans et entrées de menu du module.
- Un écran `read_only` avec un dialogue l'ouvre de nouveau sur une ligne (en consultation : champs désactivés, ni
  Enregistrer ni Supprimer, ses onglets de détail en lecture seule) — la grille n'ouvrait le dialogue que si l'écran
  avait une requête de modification ou de création.
- Assistant d'écrans → Un module : le catalogue des modules (recherche, groupes), l'aperçu lu sur les tables réelles
  (par écran, en arbre de ses détails : table, préfixe, colonnes, éléments de données absents de la table, nouveau /
  existe / remplacé ; le menu ; ce qui bloque), Remplacer avec son avertissement, Appliquer — la barre latérale
  rafraîchie, puis Ouvrir le premier écran du module.
- Les onglets de détail (table / formulaire imbriqués) prennent leurs valeurs de lien dans toute la ligne chargée, pas
  seulement dans les champs du dialogue — une colonne de lien tenue hors du formulaire (la clé d'un détail) était
  perdue, et l'onglet filtrait alors sur une partie de sa clé et montrait les lignes d'autres enregistrements (Contacts →
  E-mail listait l'e-mail de ligne 1 de toutes les adresses) ; un onglet au lien incomplet ne charge plus rien.
- Un écran `read_only` ne pose plus de verrou d'enregistrement (il n'écrit rien ; son dialogue affichait « Verrouillé
  par … » au lecteur suivant).
- Un champ de liste en lecture seule affiche sa description à côté du code, et une cellule de liste dans la grille
  trouve sa description quand le code stocké est plus court que la clé UDC JDE (`"C"` contre `"       C"`) — la
  comparaison tolérante aux espaces que la liste déroulante appliquait déjà (`matchOption`).
- Une vue de grille partagée qui liste une colonne LOOKUP / ENUM garde sa colonne de description juste après
  (`<col>__lookup`), sauf si la vue la place elle-même — une vue nommant le code masquait le libellé que la grille
  affiche à côté par défaut.
- Appliquer un module : les colonnes de la grille vont dans une vue par défaut ; les colonnes du seul dialogue ne sont
  plus `hidden` (le dialogue retirait le champ d'une colonne masquée — les onglets Indicateurs / Codes catégorie /
  Adresses liées étaient vides).
- Action `open_url` : ouvrir une adresse externe depuis un menu de ligne, un bouton de barre d'outils, un onglet de
  dialogue, une colonne d'exploration ou une chaîne — `url` est un modèle (`{COLONNE}` depuis la ligne / le formulaire,
  les champs de saisie, les chemins de chaîne, encodés ; `#LOGIN_USER#` et les autres variables ; un premier
  paramètre est l'adresse elle-même), `new_tab` (activé par défaut), la saisie avant
  exécution de `navigate`. Seules les adresses http(s) et les chemins de ce serveur s'ouvrent — refusé au chargement et
  vérifié de nouveau sur l'URL remplie. Un `open_url` seul dans un menu de ligne part de la poignée de la ligne. Une
  entrée de menu `url` ouvre une adresse dans un nouvel onglet (affichée sauf refus du menu). Les éditeurs d'actions la
  proposent.
- Liberty Next → Administrer → App : les réglages `[app]` en trois groupes — Serveur (nom, hôte, port, niveau de
  journal, rechargement à chaud, mode Oracle thick, sous-chemin), Affichage (langue et période par défaut, taille de
  page, cache des tableaux de bord, onglets, explorations) et Adresses externes ; app.toml inchangé. La page range
  ses sections par ordre alphabétique (de la langue courante), la liste en lecture seule du déploiement en dernier.
- Adresses externes (`[app] external_urls`, Liberty Next → Administrer → App) : les adresses nommées des systèmes vers
  lesquels l'installation renvoie — `JDE_WEB = "https://jde:8080/jde"` — employées en `#URL.JDE_WEB#` au début d'un
  `open_url` / d'une entrée de menu `url`, pour que les écrans livrés ne portent aucune adresse client ; servies aux
  utilisateurs connectés (`/api/external-urls`), actives dès l'enregistrement. Une adresse non renseignée ne donne
  aucune URL (refusée, jamais ouverte comme chemin local).
- Catalogues de modules : le `row_menu` d'un écran (comme dans screens.toml) ; un paramètre `{ÉLÉMENT}` d'un `open_url`
  nomme un élément de données et devient la colonne physique (`{AN8}` → `{ABAN8}`).
- Éditeur de jobs nomaflow : enregistrer un job ne réécrit que les jobs modifiés. L'éditeur reçoit chaque job avec
  ses références `${…}` résolues, et un enregistrement les réécrivait toutes — les chemins d'un serveur
  (`${LIBERTY_APPS_DIR}/…` devenu `/srv/…`) se retrouvaient dans tous les autres jobs du fichier ; les jobs inchangés
  gardent maintenant leur texte tel qu'il est sur disque (commentaires, `${…}`, `step_defaults`), et le job modifié
  retrouve ses références `${…}` là où la valeur correspond encore.

## 7.0.64 — 2026-10-28

- Paquets et déploiement : un import peut être prévisualisé (`/admin/import-package?dry_run=true`) :
  le plan liste chaque élément — nouveau, modifié (avec ses champs avant / après), identique,
  conservé (`override = true` ici), ignoré, supprimé — avec des avertissements quand le paquet
  vient d'un framework plus récent ou porte des valeurs `ENC:` que la clé maîtresse de cette
  instance ne sait pas déchiffrer. Une application renvoie le même plan.
- Paquets et déploiement : un paquet porte aussi les actions partagées, les modèles de
  l'Explorateur de données (avec leurs analyses), les règles de notification, les tâches nomaflow
  et les questions de départ et procédures de l'assistant d'une application. Une tâche qui existe
  déjà sur la cible garde sa planification, son activation, son fuseau, ses préréglages, ses
  alertes, ses reprises, son niveau de journal et son délai ; une nouvelle tâche arrive désactivée.
- Paquets et déploiement : un paquet est construit à partir des fichiers tels qu'écrits (valeurs
  non renseignées et références `${VAR}` conservées), et les requêtes, tables, séquences, listes de
  valeurs et points d'accès d'un connecteur sont importés un par un — importer un paquet ne
  remplace plus un connecteur entier (ses autres requêtes étaient perdues), et les requêtes d'un
  écran partent même quand son connecteur n'est pas sélectionné. `connectors.toml` et `jobs.toml`
  gardent leurs commentaires à l'import.
- Paramètres → Paquet : Importer prévisualise le paquet dès qu'il est choisi (et à nouveau quand la
  stratégie change) : le nombre par état, les avertissements, puis les éléments de chaque fichier —
  ce qui change d'abord, les identiques sur demande — et un élément modifié s'ouvre sur ses champs,
  ici maintenant / après l'import ; « Appliquer N changement(s) » l'écrit ensuite et affiche le
  résultat. Construire propose les nouveaux types : modèles de l'Explorateur, tâches nomaflow,
  règles de notification, actions partagées, l'assistant par application.
- Promotion vers une autre instance (API ; les écrans suivent) : `[promotion.targets.<nom>]`
  dans app.toml — l'URL de la cible (avec son sous-chemin) et un compte local superutilisateur
  là-bas, le mot de passe stocké chiffré (`/admin/promotion/targets`, un test de connexion par
  cible). `POST /admin/promotion/push` construit un paquet de configuration (la sélection de
  Paquet ; connecteurs, pools et points d'accès d'API restent ceux de la cible sauf s'ils sont
  choisis) ou prend un paquet de changements approuvé, se connecte à la cible et renvoie son aperçu
  — ou l'y applique. Une promotion appliquée est gardée dans un historique (`<config>/.promotion/`,
  `/admin/promotion/history`) et marque le paquet de changements comme exporté.
- « Promouvoir vers… » dans Paramètres → Paquet (Construire) et sur un paquet de changements
  approuvé (nomaflow → Changements) : choisir une instance cible — elle prévisualise aussitôt (le plan
  du paquet avec ses différences, ou le rapport du paquet de changements où un conflit ou un
  changement invérifiable peut être forcé) — puis « Appliquer sur <cible> ». Paquet → Promotion
  édite les instances cibles (Tester s'y connecte) et liste les promotions appliquées depuis ici ;
  une ligne s'ouvre sur le rapport de la cible.
- Changements → Appliquer : un changement dont la dérive ne peut pas être vérifiée (pas de requête
  de lecture) peut être forcé — il ne s'appliquait jamais, la case Forcer n'apparaissait que sur
  les conflits.
- Déploiement : la base de données peut vivre sur un serveur PostgreSQL hors de la pile. À
  l'installation, `./liberty install full --db external --db-host H [--db-port P] [--db-user U]
  [--db-name D] [--db-password-env VAR]` ne démarre aucun Postgres embarqué ; plus tard,
  `./liberty db external --host H …` déplace une installation (le pool par défaut réécrit, les
  pools qui nommaient le serveur embarqué — ceux des applications — déplacés, le Postgres embarqué
  arrêté avec son volume conservé) et `./liberty db embedded` revient en arrière. Enregistré dans la
  chaîne compose (`docker-compose.external-db.yml`, `docker-compose.no-embedded-db.yml`) et `.env`,
  donc démarrage / mise à niveau / sauvegarde le suivent ; `./liberty db dump` fait un
  `pg_dumpall` du Postgres embarqué pour transporter les données ; `status`, `doctor` et `backup`
  indiquent où est la base. Nouvelles commandes `liberty-admin set-default-pool` et
  `retarget-pools`.

## 7.0.63 — 2026-10-28

- Supervision → Journal du serveur : le journal du serveur est désormais conservé sur disque — un
  fichier JSON-lines à rotation par taille (`[app] log_file`, par défaut
  `<dossier de config>/.logs/liberty.log` ; `log_file_max_mb` 10, `log_file_backups` 5) alimenté
  par le framework, les applications et les avertissements des bibliothèques, quel que soit le
  lanceur du serveur ; une rafale du même message est écrite une fois avec « repeated N times ».
  La page le recherche (niveau, module, texte du message / module / exception / identifiant de
  requête, période), ouvre une exception, filtre sur une requête, exporte les résultats en texte
  et télécharge les fichiers ; les niveaux par module changent aussitôt et sont enregistrés dans
  `[app] log_levels` (`/admin/logs`, super-utilisateur). La vue en direct reste le premier onglet.
- Supervision → Rétention : tous les stockages que le serveur fait grossir au même endroit —
  exécutions et fichiers des tâches, notifications, versions de configuration, paquets de
  modifications, vues enregistrées, journal du serveur — avec ce qu'ils gardent, où c'est réglé,
  leur taille, un Aperçu (simulation : ce qui partirait, rien n'est supprimé) et Purger
  (`/admin/retention`, super-utilisateur). Les paquets de modifications ont une politique :
  `[changesets] retention_days` (0 = garder, par défaut) supprime les paquets exportés / promus et
  les journaux d'import plus anciens, contrôlé avec la rétention des notifications toutes les six
  heures ; les brouillons ne sont jamais touchés. Les vues enregistrées sont le travail des
  utilisateurs : affichées, jamais purgées.
- Barre latérale : « Ouvrir au survol » — le menu se replie sur ses icônes et s'ouvre par-dessus
  la page quand la souris passe dessus (choisir une page le replie) ; « Garder ouvert » revient au
  menu fixe ; mémorisé par navigateur.
- Menus : une page d'accueil par rôle — `home_by_role = { auditor = "<élément de menu>" }` sur le
  connecteur d'une application : l'utilisateur arrive sur l'élément de son premier rôle listé,
  sinon sur `home`.
- Un manifeste d'application web installable (`/manifest.webmanifest`, public) au nom de
  l'instance (le nom d'application du thème, sinon `[app] name`).
- Profil : plus d'onglet Sécurité pour une session en authentification unique (pas de mot de
  passe local).
- Listes déroulantes : les options d'un groupe se rangent sous un en-tête par groupe — les modèles
  de l'Explorateur par module de préréglage (« JDE · Accounts Payable » : le `group` du préréglage,
  ou celui du modèle), sinon par application (la liste fermée montre aussi le groupe), les colonnes
  d'une règle de périmètre par connecteur ; un × facultatif efface ; une taille compacte. Une liste à plusieurs
  valeurs (puces sur le déclencheur, « Tout ce qui est affiché », Effacer), utilisée d'abord pour
  les tâches d'une règle de notification.
- Un sélecteur de variables à côté des champs à modèle : le bouton { } liste les variables et
  insère celle choisie au curseur — sujet, corps et lien d'une règle de notification (les champs
  de l'événement de tâche ou d'écran), sujet et corps d'une étape de notification.
- Filtres de colonne des grilles : une colonne codée (une énumération) choisit plusieurs valeurs à
  la fois et accepte un code saisi hors de sa liste ; une colonne à liste de valeurs garde son
  sélecteur simple. Une vue enregistrée avec une seule valeur s'ouvre toujours.
- Grilles : `wrap = true` sur une colonne d'écran renvoie le texte long à la ligne au lieu de le
  couper ; le `page_size` d'un écran fixe les lignes par page de sa grille (sinon
  `[app] default_page_size`) ; le choix des lignes par page est la liste déroulante du thème.
- Menu Vues : « Rétablir la version livrée » ramène la grille à la vue partagée par défaut de l'écran,
  sinon à sa mise en page de base.
- Service sous un sous-chemin derrière un proxy inverse : `[app] base_path = "/liberty"`
  (redémarrage) — la page, ses ressources, l'API, les téléchargements, la connexion temps réel et
  les liens se résolvent sous ce préfixe, que le proxy le retire ou non ; les adresses construites
  par le serveur (le retour d'authentification unique) le portent. Tous les téléchargements et
  envois passent désormais par le client d'API (le rafraîchissement de session s'applique).
- Correction : nomaflow → Tâches → Exporter télécharge de nouveau le paquet de la tâche (l'appel
  visait une mauvaise adresse, sans la session, et ne faisait rien).
- Supervision, Paramètres → Paquet et Paramètres → Accès choisissent leurs vues dans une rangée de
  cartes — une icône, le nom et une ligne sur l'usage de la vue — au lieu de simples onglets.

## 7.0.62 — 2026-10-28

- nomaflow : le classeur / CSV téléversé pour une exécution peut être retéléchargé — sous l'étape
  `file_load` du détail d'exécution, et sur la page de tâche de l'utilisateur (« Fichier
  chargé »). Les fichiers téléversés restent dans l'espace de travail de la tâche ;
  `GET /admin/jobs/runs/{run}/inputs/{step}` et `GET /api/jobs/{job}/runs/{run}/inputs/{step}`
  les servent.
- nomaflow : le balayage de rétention supprime aussi les anciens fichiers de l'espace de travail
  des tâches — fichiers téléversés, rapports de rejets, rapports, exports et archives `done/` /
  `failed/` des dossiers surveillés par file_load — plus anciens que `[meta.retention] files_days`
  (vide = les `days` des exécutions, 30 par défaut ; 0 = garder les fichiers). **À la mise à jour,
  les fichiers de plus de 30 jours partent au premier balayage** si `files_days` n'est pas réglé ;
  la copie d'un export dans son `export_dir` n'est jamais touchée. Réglage dans le panneau
  Rétention ; le balayage indique les fichiers et octets supprimés. L'enregistrement de la
  politique de rétention n'échoue plus sur un champ vide.

## 7.0.61 — 2026-10-28

- Tâches : une étape de rapport de plugin (`report:<scope>:<id>`) reçoit les paramètres de la
  tâche et les paramètres utilisateur de l'exécution par-dessus ses propres `params`, typés selon
  les paramètres déclarés du rapport.
- Tableaux de bord : la page grandit et défile jusqu'en bas ; une carte de liens pleine largeur
  montre tous ses liens ; plus d'icônes de barre latérale pour les menus des applications.
- Tâches : un paramètre utilisateur sans `step` est un paramètre de la tâche, passé à toutes les
  étapes ; ses choix peuvent venir d'une requête de lecture
  (`choices_from = "query:<connecteur>/<requête>:<valeur>:<libellé>"`). La boîte « Exécuter avec
  paramètres » de l'administration propose les mêmes listes.
- nomaflow : la liste des tâches se cherche (id, description, étiquette), se filtre par
  application, statut et étiquette (mémorisés par navigateur), se groupe par application en
  groupes repliables, une ligne par tâche avec des actions en icônes.
- Tâches : un élément de menu `job` peut fixer un des préréglages de la tâche
  (`params = { preset = "…" }`) ; la page de l'utilisateur la lance avec les paramètres et les
  étapes de ce préréglage.
- nomaflow : la page Planning montre les prochaines exécutions jour par jour, la planification en
  clair (« chaque jour à 03:00 »), puis les planifications désactivées ; les tâches lancées à la
  main uniquement sont repliées. Plus de bouton « Retour aux tâches ». La barre latérale ne
  surligne plus Tâches sur la page Planning.
- nomaflow : choisir un préréglage dans « Exécuter avec paramètres » part des valeurs enregistrées
  de la tâche, comme le planificateur ; il ne garde plus les étapes désactivées par le préréglage
  précédent. Les tâches étiquetées `main` sont listées en premier, dans un groupe « Tâches
  principales ».
- Fusion de configuration : `merge_jobs` / `merge_jobs_file` fusionnent un `jobs.toml` livré
  tâche par tâche — étapes du produit mises à jour, champs de l'opérateur (activation,
  planification, fuseau, préréglages, alertes, reprises, niveau de log, délai, valeurs de
  paramètres) conservés ; une tâche reçoit un indicateur `override`. Utilisé par l'installateur
  des applications.
- Tâches : `for_each = "<param>"` lance une tâche une fois par valeur quand ce paramètre en
  porte plusieurs (une liste, `"1,3"`, ou `"all"` = tous les choix du paramètre utilisateur de ce
  nom), une exécution après l'autre, chacune avec une seule valeur ; une planification ou un
  préréglage avec `"all"` couvre toutes les valeurs. Un paramètre utilisateur `multiple = true`
  s'affiche en cases à cocher avec « Tout », sur la page de l'utilisateur et dans « Exécuter avec
  paramètres ».
- nomaflow : une page Exécutions (`/nomaflow/runs`) remplace la grille générique : recherche,
  filtres tâche, période et état (les pastilles d'état comptent les exécutions), exécutions
  groupées par jour avec leurs paramètres (l'application d'une exécution par application),
  déclencheur, durée, lignes, l'erreur sous une exécution en échec et une barre de progression
  pendant l'exécution ; elle se rafraîchit seule tant qu'une exécution tourne. S'appuie sur
  `GET /admin/jobs/runs`. La page Détail d'exécution perd ses boutons retour.
- Barre latérale : une icône de menu `shieldalert`.
- Connecteurs : un champ peut porter une référence `${ENV}` même booléen ou numérique
  (`verify_ssl = "${JDE_AIS_VERIFY_SSL:-true}"`) : l'enregistrement des connecteurs dans les
  Paramètres, la suppression avec dépendances, la génération et le test d'API valident désormais
  les valeurs telles que l'exécution les résout (le fichier était refusé avant). L'éditeur de
  connecteur API affiche et conserve une telle référence pour la vérification TLS.
- Fusion de configuration (mise à jour des applications, Package & Deploy) : une valeur livrée
  qui est entièrement une référence `${VAR}` ou `${VAR:-défaut}` appartient à l'installation —
  la valeur en place l'emporte, booléens, nombres et référence propre à l'installation compris
  (plusieurs connexions AIS, chacune sur sa variable). Avant, une vérification TLS
  désactivée dans les Paramètres était réactivée.
- Tâches : une échéance — `alerts.finish_by = "07:00"` (fuseau de la tâche). Un jour où la tâche
  est planifiée, une exécution réussie doit être terminée à cette heure ; sinon le nouvel
  événement de tâche `late` part vers les règles de notification et les destinataires d'alerte de
  la tâche, en disant si l'exécution tourne encore, a échoué ou n'a pas démarré. Contrôlé avec les
  planifications manquées ; réglé dans l'éditeur de tâche (Alertes).
- Tableaux de bord : les graphiques et tableaux portent leur titre et leur description dans leur
  carte, comme les autres widgets.
- nomaflow : un rechargement ne laisse plus le « Tout » d'une exécution par valeur sur les
  connecteurs précédents.
- Tableaux de bord : un widget `jobs` — les tâches nomaflow (les ids listés, ou toutes les tâches
  planifiées, par étiquette) avec la prochaine exécution ou « en pause », la planification en
  clair, le dernier état, et Exécuter / Pause / Reprendre. Réservé aux super-utilisateurs (retiré
  pour les autres) ; l'éditeur de tableau de bord le propose.
- nomaflow : mettre en pause ou reprendre une tâche (`POST /admin/jobs/{id}/enabled`) modifie
  cette tâche dans jobs.toml et réenregistre sa planification, sans rechargement complet ; la page
  Tâches l'utilise aussi. Le bloc Alertes de l'éditeur de tâche est de nouveau aligné.
- Tâches : une étape `file_export` — une requête de lecture nommée écrite dans un fichier xlsx ou
  csv de l'espace de travail de l'exécution (l'étape `notify` le joint, le détail d'exécution le
  télécharge), copié en option dans `export_dir`. Paramètres liés depuis ceux de l'exécution et
  des `params` avec modèles ; le nom du fichier et le dossier acceptent `${params.x}` /
  `${run.id}` ; les lignes arrivent en flux depuis la base, les en-têtes sont les libellés des
  colonnes. Un formulaire dans l'éditeur d'étapes.
- nomaflow : sur la page de tâche d'un utilisateur, le bouton Exécuter est aligné sur les champs.

## 7.0.60 — 2026-10-28

**Explorateur de données : modèles fournis par les préréglages, entrées de dictionnaire en un clic**
- Un préréglage de l'assistant écran portant `app` + `explorer = true` fournit un modèle
  d'explorateur par défaut (`explorer.<app>.<id du préréglage>`) : listé avec les autres,
  construit depuis le préréglage à la première utilisation, jamais écrit dans `explorer.toml`.
  Déclarez un modèle sur le même préréglage pour le personnaliser. Une table du préréglage
  accepte un `label` (le libellé de l'entité) et une `cardinality` (`one` pour une table de
  référence jointe à un pivot transactionnel : une simple jointure LEFT).
- Le catalogue JDE reçoit huit nouveaux fichiers de préréglages — Comptabilité générale,
  Fournisseurs, Clients, Stocks, Ventes, Production, Données techniques, Coûts de revient —
  issus des modèles de données Oracle E1 ; les quinze préréglages « complets » (Carnet d'adresses
  compris) fournissent leur modèle.
- Appliquer un préréglage dans Paramètres → Explorateur crée les entrées de dictionnaire qui
  manquent à ses tables (l'étape Dictionnaire de l'assistant, rangées sous l'application : une
  source JDE reçoit les descriptions de son dictionnaire de données). Sur la page Explorateur,
  un superutilisateur voit combien de colonnes affichent leur nom brut et crée les entrées en un
  clic (`POST /admin/explorer/{app}/{model}/dictionary`).

**Montants JDE : les décimales du dictionnaire de données**
- Nouveau format de dictionnaire `jdenumber` avec un champ `decimals` sur l'entrée : un montant
  JD Edwards stocké sans point décimal (F9210.FRCDEC) se lit en valeur réelle, se réécrit en
  entier stocké, et les filtres / bornes de l'explorateur sont liés en unités réelles ; les
  sommes et colonnes de détail de l'explorateur sont mises à l'échelle en SQL, les colonnes de
  résultat portent `decimals` et la table de l'explorateur affiche exactement ce nombre de
  décimales. Sur les autres formats numériques, `decimals` est le nombre de décimales affichées.
- L'analyse du dictionnaire (assistant, page dédiée, chemin des préréglages de l'explorateur) lit
  `DD_DECIMALS` dans la requête JDE par table ; les tables de revue reçoivent une colonne
  Décimales. La requête `dictionary_data_items_for_table_get` des applications émet désormais les
  types `jdenumber` / `jdedate` / `integer`, les décimales, la taille et la règle de justification
  à côté de la règle de recherche UDC.

**Des tâches pour les utilisateurs : un élément de menu qui lance une tâche et montre son journal**
- Type d'élément de menu `job` (cible = l'identifiant de la tâche nomaflow, permission
  `job:<id>`, `!job:<id>` le masque) : la feuille ouvre la page de la tâche — la description, un
  sélecteur de fichier par étape `file_load`, Lancer, le journal suivi en direct, les exécutions
  précédentes avec leur état, leur durée et leurs fichiers. Routes sous `/api/jobs/{id}` (la
  tâche, l'envoi de fichier, le lancement avec les seuls fichiers envoyés, le détail et les
  fichiers d'une exécution) ; rien d'autre du plan de contrôle nomaflow n'est exposé.
  Paramètres → Menus propose les tâches comme cibles ; Paramètres → Accès a une famille de
  règles Tâche.
- Les applications livrent les menus : nomademo reçoit un dossier Import (articles, sociétés,
  un mois de ventes, recalcul des périodes), nomasx1 un dossier Tâches (collecte sécurité,
  collecte licences), nomajde un dossier Tâches (les deux refusions de sécurité).
- Le tableau de bord Vue d'ensemble de nomaflow prend une période (7 derniers jours par
  défaut) : les chiffres, les exécutions par jour, ce qui demande attention, les exécutions et
  durées par tâche et les exécutions récentes la suivent ; « En cours » reste en direct.
- Le rafraîchissement du dictionnaire des modèles de l'Explorateur est aussi une tâche :
  `liberty.jobs.dictionary:refresh_model_dictionary` (`app`, `models` facultatif) analyse chaque
  table des modèles de l'application, écrit les entrées manquantes et reconstruit les connecteurs,
  les tables et entrées dans le journal de l'exécution. Les étapes Python reçoivent le runtime
  sous `app_state` quand elles le déclarent. nomajde la livre sous `nomajde-dictionary-refresh`
  dans son menu Tâches.
- Une tâche déclare ce qu'un utilisateur peut régler en la lançant depuis sa page :
  `[[jobs.user_params]]` (`name`, `label` + `l`, `step`, `default`, `required`, `choices` fixes
  ou `choices_from = "explorer_models:<app>"`). La page affiche une liste ou un champ texte par
  paramètre ; la valeur atteint les paramètres de l'étape, tout le reste est refusé. Le
  rafraîchissement du dictionnaire de nomajde prend le modèle Explorateur à rafraîchir (vide =
  tous les modèles).

**Tableaux de bord : widgets texte et liens — une vue d'ensemble pour une application de gestion**
- `text` : un bloc Markdown (à quoi sert l'application, comment lire la page) ; `links` : une
  carte de points d'entrée, chacun un élément de menu de l'application du tableau de bord
  (affiché seulement si l'utilisateur peut l'ouvrir, sous le libellé de l'élément par défaut)
  ou une URL. Les deux dans l'éditeur de widgets, traduisibles, exportés (le texte tel quel,
  les liens en table).
- nomajde reçoit sa Vue d'ensemble : ce que fait Nomajde, les chiffres de l'instance JDE
  (utilisateurs, rôles, enregistrements de sécurité, codes UDC, objets) et les points d'entrée de
  chaque domaine ; l'application s'ouvre dessus.

**Assistant IA : l'Explorateur de données comme outils**
- `explorer_models`, `explorer_fields` et `explorer_query` permettent à l'assistant de répondre à
  un total, un classement, une tendance ou une comparaison via les modèles de l'Explorateur
  (dimensions, mesures, filtres, période, tri, Top N) dans le périmètre de l'appelant, au lieu
  d'annoncer qu'aucune requête agrégée n'existe. Actifs par défaut (`[ai] explorer_tools =
  false` pour les retirer).
- L'assistant enregistre aussi ce que l'utilisateur demande : `explorer_saved`,
  `explorer_save_analysis` (la définition est exécutée une fois avant d'être enregistrée, privée
  sauf partage) et `explorer_save_dashboard` (des tuiles d'analyses enregistrées). La page
  Explorateur publie son contexte au chat (le modèle, l'analyse sur le canevas) et les questions de
  départ `[ai.<app>.screens.explorer]` s'y affichent.

**Onglets de l'espace de travail : une politique opérateur** (`[app]` dans app.toml, Paramètres → App)
- `tabs_multi` (désactivé : une page à la fois, en ouvrir une autre la remplace),
  `tabs_close_on_app_switch` (les onglets se ferment quand l'opérateur choisit une autre
  application, le nouvel accueil conservé) et `tabs_max` (5 par défaut ; le plus ancien onglet se
  ferme à la limite).

**Grille : une poignée visible pour le menu de ligne**
- Chaque ligne d'un écran doté d'actions `row_menu` porte une poignée discrète dans sa première
  colonne (elle reste visible sur une table large), plus nette au survol : une action `navigate`
  seule se déclenche aussitôt (la poignée porte son libellé), plusieurs actions ouvrent le même
  menu que le clic droit. Rien d'autre ne change dans la mécanique de navigation.
- Navigation sur place, en option : une action `navigate` avec `inline = true` ouvre sa cible
  (une requête ou un écran, avec les liaisons de la ligne) dans un panneau à l'intérieur de
  l'onglet courant, par-dessus la grille d'origine, avec un fil d'Ariane et un bouton Retour ; la
  grille derrière garde ses lignes et ses filtres, et une navigation depuis le panneau s'emboîte de
  la même façon. `[app] drill_inline` (Paramètres → App) fixe le comportement de toute
  navigation dont l'action ne dit rien ; l'option `inline` de l'action l'emporte dans les deux
  sens. Désactivé par défaut : rien ne change tant que l'opérateur ne l'active pas.
- Cellules-liens : l'indication de colonne `drill = "<id d'action du menu de ligne>"` affiche la
  valeur comme un lien qui déclenche cette action `navigate` pour la ligne — la colonne clé est la
  navigation, sans poignée ni menu. Automatique aussi : un écran avec une seule action `navigate`
  et une colonne clé obtient le lien sur sa première colonne clé sans aucun réglage. Paramètres →
  Écrans propose les actions du menu de ligne dans le champ ; un identifiant inconnu est refusé au
  chargement.
- Tableaux de bord : l'étiquette d'une ligne de liste se place sur la ligne du titre, la ligne
  reste sur deux hauteurs.

## 7.0.59 — 2026-10-28

**Corrections issues de la revue de documentation (27/10/2026)**
- Dialogue : un champ `required`, ou un `required_when` vérifié, bloque désormais l'enregistrement
  quand il est vide (l'astérisque n'était que décoratif).
- Dialogue → Dupliquer : les lignes liées 1:1 (groupes de colonnes) sont insérées sous la nouvelle
  clé. Depuis juin, la copie réinjectait la ligne source derrière le formulaire : le groupe
  exécutait un UPDATE sur la nouvelle clé (0 ligne, en silence) au lieu de son INSERT, et la clé
  source réapparaissait dans le formulaire.
- Configuration → Menus : la liste des cibles d'un élément `dashboard` propose les tableaux de bord
  (par id qualifié, ceux de l'application du menu d'abord) ; elle était vide.
- Paramètres : une valeur par défaut déclarée ou une valeur fournie atteint son bind quelle que
  soit la casse (`status` déclaré, `:STATUS` dans le SQL).
- nomaflow : les préréglages d'une tâche clonée perdent leur planification (ils tournaient deux
  fois : le planificateur lance le cron d'un préréglage même sur une tâche désactivée) ;
  `alerts.on_long_run_minutes` d'une tâche envoie le message de durée excessive à ses
  `alerts.recipients`.
- Notifications : `[notify] retention_days` purge les notifications lues (au démarrage et toutes
  les six heures) ; l'e-mail porte le lien de la règle ; un destinataire de règle sans préfixe qui
  est une adresse est envoyé à cette adresse, un autre mot nu est journalisé au lieu d'être ignoré.
- Assistant écran : les `_post` / `_put` générés écrivent les éléments d'audit JDE (UPMJ, UPMT,
  USER, MUSE, PID, JOBN ; jamais une colonne clé) sous forme de jetons `{{JDEDATE}}` /
  `{{JDETIME}}` / `{{LOGIN}}` / `{{PID}}` / `{{JOBN}}`, la convention des requêtes livrées : une
  colonne d'audit liée gardait la valeur renvoyée par le dialogue à la mise à jour.
- `liberty-admin create-role` sur un rôle existant garde ses permissions sans `--permission` ;
  `set-scope` refuse de s'exécuter sans `--rule` ni `--clear` (il vidait le périmètre).
- Configuration → App : changer `oracle_thick` signale qu'un redémarrage est nécessaire (le mode
  épais se fixe une fois par processus). Le « Enregistrer… » de la vue Graphique applique la
  règle d'id unique des graphiques.
- La confirmation de requête modifiable affichait le texte « table.run ». Les descriptions de
  `ColumnHint.key` et `Screen.actions`, le commentaire SYSDATE du connecteur et la docstring de
  `liberty-admin` disent ce que fait le code. `release/README.md`, `install.sh` et la configuration
  Traefik ne mentionnent plus `--license-key`, un montage des apps en lecture seule, `admin/admin`
  ni `reset-admin-password`.

**Assistant IA : le contexte de la page (C6)**
- L'assistant voit maintenant ce que vous regardez. Tant qu'un écran de données est l'onglet
  actif, le chat joint son contexte à chaque message : l'application, l'écran (connecteur et
  requête de lecture), les filtres actifs, le nombre et les colonnes des lignes chargées, et la
  ligne cliquée ou sur laquelle le menu a été ouvert. « Cet écran », « ces lignes » ou « la ligne
  sélectionnée » se comprennent sans ressaisir de nom ; les requêtes du contexte sont les vraies,
  l'assistant peut donc les exécuter. Une puce au-dessus de la zone de saisie montre ce qui est
  envoyé ; sa croix l'écarte pour cette page. Le contexte voyage dans un second bloc système non
  mis en cache, limité à 4 000 caractères : l'invite et la liste d'outils en cache restent
  intactes (`POST /ai/chat` accepte un `context` optionnel).
- **Questions de départ, choix du modèle, une conversation qui reste.** Configuration → App →
  Assistant IA gagne `starters` : des questions proposées sur une conversation vide, partout
  (`*`), par application ou par `app/écran` (le jeu le plus précis pour la page l'emporte ; un
  clic envoie la question), et `allowed_models` : les modèles qu'un utilisateur peut choisir
  dans le chat en plus du modèle configuré (le sélecteur n'apparaît que s'il y a un choix ; le
  serveur refuse tout autre identifiant). La conversation survit maintenant à la fermeture du
  volet et à un rechargement (les 40 derniers messages, sur cet appareil) ; « nouvelle
  conversation » l'efface. Les listes de l'éditeur App (modèle, effort, niveau de journal,
  connecteurs autorisés) sont le sélecteur partagé avec recherche ; la liste des modèles ajoute
  la famille Claude 5.
- **Les applications livrent leurs propres questions de départ.** Un nouveau fichier par
  application, `ai.toml` (`[ai.<app>] starters`, `[ai.<app>.screens.<id>] starters`), voyage avec
  le lot d'applications comme les autres fichiers par application (fusionné à l'installation,
  rechargé à chaud, versionné) et s'édite sous Configuration → IA. Les questions de l'opérateur
  sous App → Assistant IA l'emportent, clé par clé.
- **Des procédures, et un assistant qui connaît l'installation.** `ai.toml` porte aussi
  `[ai.<app>.playbooks.<id>]` (un titre, une description facultative, la procédure en Markdown),
  édité sous Configuration → IA. Quand un utilisateur demande comment faire quelque chose dans une
  application, l'assistant liste les procédures, charge celle qui convient et en suit les étapes,
  en disant laquelle. Un nouvel outil `describe_instance` résume ce que contient l'installation
  (applications, menus, écrans, tableaux de bord, modèles de l'explorateur, tâches, procédures) :
  « où trouver… » se répond d'après la configuration réelle. Un résultat d'outil au-delà de
  60 000 caractères est coupé, avec une note demandant à l'assistant de restreindre l'appel.
- **Outils d'exploitation** (`[ai] ops_tools`, désactivés par défaut, une case sous App →
  Assistant IA) : `jobs_status` (les tâches nomaflow avec planification, dernier et prochain
  passage ; les derniers passages d'une tâche avec l'étape en échec), `server_log` (les lignes
  de journal récentes, par niveau et texte) et `integrity_checks` (les contrôles de cohérence de
  la configuration). L'assistant lit le serveur au lieu de deviner quand quelque chose a échoué,
  est en retard ou manque. Désactivés par défaut car le journal peut contenir ce que le serveur
  a consigné.
- **Le PDF de l'Explorateur est une synthèse, avec ses graphiques.** Une analyse ou un tableau
  de bord exporté en PDF (depuis la page ou par une étape `report` d'une tâche) se lit désormais
  comme les rapports de nomaubl : une couverture avec l'application, la période, la date,
  l'auteur et la version, puis les sections qui s'enchaînent (pas de sommaire, pas de page par
  section). Chaque graphique est dessiné côté serveur à partir des données de la section
  (`liberty/explorer/chart_svg.py` : barres groupées, empilées ou horizontales, courbes,
  camembert ou anneau) aux couleurs d'impression, avec légende, graduations compactes et les
  valeurs sur les barres — la même figure qu'un utilisateur exporte ou qu'une tâche rende un
  digest. Les KPI deviennent des cartes ; les nombres suivent la langue du lecteur (`1 234,5` /
  `1,234.5`), les mots du gabarit (libellés de couverture, mentions de confidentialité) aussi.
  Excel garde les données seules.
- **Toutes les chaînes de l'interface dans les deux langues (C10).** Les quelque 870 chaînes
  que les éditeurs récents ne portaient qu'en anglais en ligne (`t('clé', 'Défaut')` et options
  `defaultValue:`) vivent désormais dans `locales/en.ts` et `locales/fr.ts`, traduites ; le lint
  interdit un nouveau défaut en ligne, le fichier français ne peut plus manquer une clé en
  silence. Les questions de départ de l'assistant prennent un bloc de langue dans `ai.toml`
  (`[ai.<app>.l.fr]` avec `starters`, `groups`, `screens`), servi par `/ai/tools` dans la langue
  de la requête ; les trois applications livrent leurs questions en français.
- **Paramètres → Tableaux de bord indique quels widgets un filtre atteint.** Sous chaque filtre,
  l'éditeur liste les widgets dont l'écran porte la clé du dictionnaire ou dont le résultat a une
  colonne de ce nom (le bind de dictionnaire), et ceux qu'il manque.
- **Les tableaux de bord dans la langue du lecteur.** Un tableau de bord, un filtre et un
  widget acceptent un bloc `l` de surcharges par langue pour leurs textes — `l.fr = { label =
  "…", description = "…", sub = "…", count_label = "…" }` — y compris la colonne où une liste
  lit un texte (`title_column = "TITLE_FR"`), de sorte qu'une requête porte une colonne
  française à côté de l'anglaise. Les routes et l'export appliquent le bloc de la langue de la
  requête (`X-Liberty-Lang`, région retirée) ; le bloc lui-même ne circule pas. La note sous
  une section du PDF de l'Explorateur (période, filtres, groupes) suit aussi la langue. Les
  éditeurs de widget et de graphique montrent une colonne configurée dans l'orthographe de
  l'échantillon : un nom en majuscules dans le TOML retrouve la colonne en minuscules que
  Postgres renvoie.
- **Explorateur : les sélecteurs suivent le modèle.** Changer de modèle rapidement (le premier,
  puis celui de l'application courante) pouvait laisser les analyses enregistrées d'un autre
  modèle dans les sélecteurs : une réponse pour un modèle que la page a quitté est désormais
  ignorée, et une liste en échec vide les sélecteurs. Après un déploiement qui remplace le
  bundle, une page qui ne parvient pas à charger un morceau différé se recharge une fois au lieu
  d'afficher « Failed to fetch dynamically imported module ».
- **Les graphiques pivotent sur une colonne.** Une spec de graphique prend une colonne
  `series` : une série par valeur distincte (un processus, un statut…), chacune l'agrégat de
  la première colonne `y` — les conflits par rafraîchissement empilés par processus depuis une
  requête à trois colonnes, sans pivot SQL. Dans les éditeurs de graphiques sous « Pivoter
  par » ; l'export du tableau de bord dessine le même pivot. La boîte d'édition d'un widget
  édite les trois sortes de synthèse (chiffre, liste, barres) avec leurs colonnes, formats et
  un aperçu, et le sous-titre de chaque widget ; une carte du PDF montre sa ligne secondaire
  en petit sous le chiffre.
- **Des widgets de synthèse pour les tableaux de bord.** Trois sortes de widgets pour une page
  de synthèse comme celle de la facturation de nomaubl, en configuration : `stat` (une carte
  chiffre depuis la première ligne de la requête : la valeur formatée avec une unité, une ligne
  secondaire gabarit sur la ligne — `"{ENABLED:integer} actifs · {DISABLED:integer}
  désactivés"`), `list` (une liste de décisions ou un classement : titre, sous-titre, chiffre,
  compte, un point de tonalité ok / warn / error / info, une pastille) et `bars` (un classement
  avec une barre de proportion par ligne, part du total ou du plus grand). Chaque widget accepte
  un sous-titre `description`. Les cartes portent leur titre à l'intérieur ; l'export d'un tableau
  de bord montre un `stat` en carte, une liste ou des barres en table. L'éditeur visuel ajoute
  les trois sortes avec leur aperçu.
- **Un lien de menu ouvre l'Explorateur sur un modèle.** Un élément de menu `page` peut cibler
  `/explorer/<app>/<modèle>` : l'onglet ouvre l'Explorateur de données sur ce modèle (le
  sélecteur permet toujours d'en changer). Le bundle des applications s'en sert pour placer une
  entrée « Explorateur de données » dans chaque dossier métier (nomasx1 : Sécurité, Conflits,
  Licences ; nomajde : Sécurité, UDC, Développement).
- **Filtres et période d'un tableau de bord sur une requête sans écran.** Un filtre de tableau
  de bord (et la colonne de date de la période donnée comme élément du dictionnaire) ne se
  liait qu'à travers la carte `dd` de l'écran du widget ; un widget sur une requête nue
  l'ignorait. La page envoie désormais le choix comme *bind de dictionnaire* (`_dd_<ITEM>`,
  `_dd_<ITEM>_from` / `_to`) et le connecteur SQL le lie sur la colonne du résultat qui porte
  l'élément — trouvée comme le périmètre de données trouve ses colonnes : le `dd` d'un hint, le
  nom de la colonne, ou le nom moins le `dd_prefix` du connecteur (`ABCO` → `CO`), par une
  sonde unique. Un élément qu'aucune colonne ne porte est ignoré, comme avant. L'export fait
  de même.
- **Les tableaux de bord s'exportent en Excel et en PDF.** Un tableau de bord de configuration
  (`dashboards.toml`) a des boutons Excel et PDF dans sa barre, à côté d'Actualiser. L'export
  s'exécute côté serveur avec exactement ce que la barre contient — les filtres choisis liés par
  l'écran de chaque widget, les binds de la période et sa plage de dates, sous le périmètre de
  données de l'appelant (`POST /api/dashboards/{id}/export`) — et passe par les mêmes rendus que
  l'Explorateur : une feuille par widget (les KPI réunis en « Chiffres clés »), ou une synthèse PDF
  dont la couverture nomme la période et les filtres, avec les graphiques dessinés et les KPI en
  cartes. Un widget dont la requête échoue devient une section d'erreur ; le reste s'affiche.
- **Le volet de chat sur la mise en page de nomaubl** : une ligne d'en-tête (titre, choix du modèle
  s'il y en a un, « + » nouvelle conversation, ×), une ligne de contexte dessous quand la page en
  donne un, une bulle d'accueil, et les questions de départ en puces au-dessus de la saisie, sous
  des rubriques quand l'application les livre (`groups` d'`ai.toml`, par application ou par
  écran) ; les relances prennent la place des puces après une réponse. La carte d'indicateur du
  tableau de bord porte son libellé à l'intérieur, le chiffre aligné à gauche, le détail dessous,
  comme nomaubl.
- La ligne de tête du volet de chat ne garde que l'utile (le choix du modèle s'il y en a un,
  « nouvelle conversation ») ; un tableau dans une réponse défile latéralement en police réduite,
  chaque nombre sur une ligne. L'assistant connaît la date du jour (une ligne non mise en cache
  avec le contexte de page) : « le mois dernier » n'est plus deviné.
- **Puces de relance.** L'assistant termine chaque réponse par deux ou trois questions que
  l'utilisateur posera probablement ensuite ; le chat les affiche en puces sous la réponse (un
  clic en envoie une) et ne montre jamais la ligne repère écrite par le modèle.
- Le chat replie les appels d'outils d'un tour en une ligne discrète (« 3 appels d'outil », à
  ouvrir pour les voir) ; un appel en échec garde son message visible.
- Listes déroulantes : un code long (un identifiant de modèle) n'est plus tronqué dans la liste.
- Une requête triée sur une colonne qualifiée par un alias (`ORDER BY s.company_name`) échouait
  avec « missing FROM-clause entry » dès qu'un filtre ou un périmètre l'enveloppait : le ORDER BY
  remonté perd maintenant les qualificatifs.
- Périmètre de données : les valeurs d'une règle sont liées avec le type de l'élément du
  dictionnaire même quand la colonne revient en minuscules (Postgres) ; un code société issu d'un
  attribut utilisateur n'échoue plus avec « integer = character varying » sur un écran ou dans
  l'Explorateur.
- nomaflow `file_load` : avec `partition_by`, la requête de refus s'exécute une fois par partition
  présente dans le fichier, les colonnes de partition en binds (`:YEAR`, `:MONTH`…) : une garde de
  période clôturée suit le fichier plutôt qu'un paramètre saisi.
- nomaflow : l'erreur base de données d'une étape se lit comme la phrase du pilote au lieu de la
  classe d'exception, du préfixe de dialecte, de l'instruction et des valeurs liées. L'instruction
  va toujours dans le journal du serveur.
- Graphiques : l'axe Y affiche des graduations compactes (1,2 k, 27,5 M) dans une gouttière plus
  large ; une grande valeur était coupée à gauche (« 0000 » de « 20 000 000 »). L'info-bulle garde
  le nombre complet.
- Explorateur de données : un graphique dans une tuile de tableau de bord (et sur la page) restait
  un cadre vide quand la mise en page se stabilisait après la mesure de sa hauteur ; il se dessine
  maintenant à la hauteur mesurée.
- Explorateur de données : les champs d'une entité table portent maintenant leurs libellés du
  dictionnaire. Les éléments étaient cherchés sous le connecteur de données (`jdedwards`) alors que
  le dictionnaire les range sous l'application (`nomajde`), comme le font les écrans ; et un champ
  sans libellé affichait son nom en minuscules à côté de son nom en majuscules.

**Installation / mise à jour**
- **Corrigé : la version du lot d'applications apparaissait comme « non installée » sous Docker.**
  Le wheel est déposé dans le montage `/apps`, pas installé comme paquet dans le conteneur en
  cours d'exécution ; `liberty status`, le rapport de mise à jour et le journal du serveur ne le
  voyaient donc jamais. La version vient maintenant du manifeste écrit par l'installateur
  (`.bundled/manifest.json`), les métadonnées du paquet restant la solution de repli sur une
  installation pipx.
- **Nouvelle option `liberty-admin migrate --app X --stamp REV`** : fixe la version Alembic d'une
  application sans rien exécuter, puis applique ce qui est devenu en attente (`--dry-run` le liste).
  C'est la réparation d'une base dont la table de version est en avance sur son schéma réel. (Cause
  corrigée côté applications : `init_schema` marquait la base existante à `head`, déclarant
  appliquées des révisions jamais exécutées ; il ne le fait plus que sur une base neuve.)
- Le rapport de mise à jour n'affiche plus « - » comme étiquette d'image sur une installation non
  épinglée.

**Notifications (première partie) : la boîte de réception et le distributeur**
- Une boîte de réception (`ly2_notification` sur `[notify] pool`, créée au démarrage comme les
  autres tables du framework) et un distributeur à trois canaux : **portail** (une ligne par
  destinataire, poussée aussitôt vers la salle Socket.IO de l'utilisateur), **e-mail** (SMTP
  d'après `[notify]` dans `app.toml` : hôte, port, utilisateur, mot de passe `ENC:`, expéditeur,
  STARTTLS ou TLS implicite) et **action** (une requête ou un point d'accès d'un connecteur, lancé
  avec les valeurs du message, pour un webhook ou une table de journal). Destinataires :
  `user:<nom>`, `role:<nom>` (chaque titulaire actif), `email:<adresse>`. Sujet, corps et lien
  prennent des `{marqueurs}` dans les valeurs de l'événement. Un canal qui échoue est journalisé
  et signalé, sans bloquer les autres. Routes : `GET /api/notifications` (`?unread=1`),
  `GET /api/notifications/unread_count`, `POST /api/notifications/read`, et pour un
  superutilisateur `POST /admin/notify/test` pour essayer les canaux.
- **Des règles** dans `notifications.toml` (`[notifications.<id>]`, rechargées à chaud) : un
  déclencheur, les canaux, les destinataires, un sujet, un corps et un lien avec des
  `{marqueurs}`. Trois déclencheurs. Un **événement d'écran** : une insertion, une mise à jour ou
  une suppression passée par un écran, avec un `when` facultatif sur la ligne écrite, dans la forme
  `field = value` (« STATUS = closed ») ; les marqueurs sont les colonnes de la ligne plus `USER`,
  `APP`, `SCREEN`, `EVENT`. Un **événement de tâche** : `failure`, `succeeded`, `canceled`, ou
  `long_run` avec `long_run_minutes`, pour toutes les tâches ou une liste ; marqueurs `JOB`,
  `RUN_ID`, `STATE`, `ERROR`, `DURATION_MINUTES`, `ROWS`, `EXPECTED_AT`. Les `alerts.recipients` propres à une
  tâche reçoivent un message d'échec même sans règle. Une **action** : une nouvelle étape
  `send_notification` dans les chaînes d'un écran déclenche la règle côté serveur avec les valeurs
  de la ligne ; seule une règle déclarée `kind = "action"` peut l'être ainsi, et la règle garde ses
  canaux et ses destinataires. L'envoi tourne sur sa propre tâche : une écriture ou une exécution
  n'attend jamais un serveur de messagerie.
- **L'interface.** Une cloche dans l'en-tête avec le nombre de non-lues, mise à jour en direct par
  Socket.IO, et une liste déroulante des dernières notifications ; une page Notifications (toutes /
  non lues, tout marquer comme lu ; une ligne ouvre son lien) ; Paramètres → App reçoit une section
  Notifications pour le compte SMTP (hôte, port, expéditeur, utilisateur, mot de passe chiffré au
  repos, STARTTLS ou TLS implicite, rétention) ; Paramètres → Notifications édite les règles : le
  déclencheur (un événement d'écran avec application, écran, événements et condition sur la ligne ;
  un événement de tâche avec tâches, événements et seuil de durée ; ou « déclenchée par une action
  d'écran »), les canaux, les destinataires choisis parmi les utilisateurs et les rôles ou saisis
  comme adresses, les modèles de sujet / corps / lien, la cible du canal action, et un bouton
  « Envoyer un test » qui diffuse la règle avec des valeurs d'exemple.

- **Planifications manquées.** Le planificateur garde ses déclencheurs cron en mémoire : un tir
  qui tombe pendant que le serveur est arrêté n'est jamais connu, et un tir qui arrive pendant que
  l'exécution précédente de la même tâche tourne encore est ignoré ; dans les deux cas l'historique
  gardait un trou silencieux. Un contrôle périodique (`[meta.missed]` dans `jobs.toml` :
  `enabled`, `grace_minutes` 10, `check_interval_minutes` 5, `lookback_hours` 24) liste désormais
  les instants que chaque déclencheur actif aurait dû tirer depuis le dernier contrôle et cherche
  une exécution près de chacun ; un trou est enregistré comme une exécution **`MISSED`** (visible
  dans la liste des exécutions et comme dernière exécution de la tâche ; enregistrée une fois, un
  redémarrage ne la signale jamais deux fois) et remonté comme le nouvel événement de tâche
  **`missed`** pour les règles, avec le marqueur `EXPECTED_AT`. Un tir concurrent abandonné est
  enregistré de la même façon. Une exécution manuelle lancée dans la tolérance compte pour le tir ;
  une tâche qui n'a jamais tourné n'est contrôlée qu'à partir du démarrage du planificateur. Sur la
  page des tâches, un panneau « Planifications manquées » à côté de la rétention modifie la
  politique, montre le dernier contrôle et en lance un (« Contrôler maintenant ») ; routes
  `GET /admin/jobs/missed`, `POST /admin/jobs/missed/check`.

**Explorateur de données (première partie) : le modèle**
- `explorer.toml`, plusieurs modèles par app (`[explorer.<app>.<model>]`, un magasin de données chacun ;
  des tables sans lien entre elles sont des modèles différents) : une entité **pivot** et les entités
  autour, chacune une requête sans paramètre d'un connecteur avec une `cardinality` (une ligne par
  ligne du pivot, ou plusieurs), une `key`, une `default_date`, des `measures` (colonne → agrégat
  par défaut) et des colonnes `hidden` ; les `relations` joignent les entités sur des paires de
  colonnes (`on = [["COMPANY", "COMPANY"]]`, n'importe quelle clé, un ou plusieurs sauts jusqu'au
  pivot). Aucun SQL dans le fichier : les **champs** sont découverts à la demande à partir des
  colonnes résultat de chaque requête, libellés, formatés et typés par le dictionnaire et les
  indications de colonnes de l'écran (`screen`) de l'entité (une règle LOOKUP ou ENUM devient la
  liste de référence du champ), classés `string` / `number` / `date` / `datetime` / `boolean` et
  dimension ou mesure ; les noms de champs sont en majuscules (`sales.QTY` sur Postgres comme sur
  Oracle, la convention du framework) pour qu'une analyse passe d'un dialecte à l'autre. `GET /api/explorer` liste les modèles accessibles (nouvelle permission
  `explorer:<app>:<model>`, `explorer:<app>:*` pour tous), `GET /api/explorer/<app>/<model>/model` renvoie le modèle avec ses champs
  (`?refresh=1` ignore le cache par app, vidé à chaque rechargement) ; une entité en erreur est
  signalée sur le modèle, pas levée. Configuration → Explorateur modifie le modèle : le pivot, les
  entités (l'éditeur d'entité découvre les colonnes de la requête et laisse cocher la clé, les
  mesures avec leur agrégat, les colonnes masquées et la date par défaut) et les relations ;
  `GET/PUT /admin/config/explorer/parsed`, rechargé à chaud, inclus dans la fusion du bundle des
  apps. L'éditeur d'accès propose « Explorateur de données » comme type de règle.
- **Le moteur (mode agrégé).** `POST /api/explorer/<app>/query` reçoit des lignes (dimensions, une
  date avec un `bucket` jour / semaine / mois / trimestre / année), des mesures (`sum` / `avg` /
  `min` / `max` / `count` / `count_distinct` d'un champ numérique, ou `count(*)`), un sac de filtres
  plat (`key`, `key__op`, `key__from` / `key__to`, une liste = IN ; opérateurs selon le type), une
  période sur un champ date, un tri et un Top N, et exécute **un seul** `SELECT dims, aggs … GROUP
  BY`, le même sur Oracle, Postgres et SQLite : les sources de lignes sont l'entité principale (le
  pivot, ou `entity`) plus les entités des dimensions, au plus une d'entre elles côté « plusieurs »
  pour que les lignes ne se multiplient jamais deux fois ; les entités côté « une » sont jointes en
  LEFT JOIN par les relations (autant de sauts que nécessaire) ; une entité côté « plusieurs » hors
  des lignes est atteinte par une sous-requête corrélée pour une mesure et par `EXISTS` pour un
  filtre. Chaque requête d'entité tourne avec la portée de données de l'appelant appliquée dedans
  (`SQLConnector.scoped_select`). Le SQL groupe au jour ; Python replie les dates dans le bucket,
  fusionne les groupes, calcule `avg` à partir de somme + nombre, trie et coupe à la limite
  (`groups`, `scanned`, `truncated` dans la réponse). Une demande que le modèle ne peut pas servir
  est un 422 qui dit pourquoi ; `debug = true` renvoie le SQL et les binds à un superutilisateur.
- **Mode détail, descente, champs calculés.** `POST /api/explorer/<app>/detail` renvoie les
  lignes elles-mêmes : les colonnes demandées (toute entité, mêmes règles de jointure) ou les
  champs visibles de l'entité principale, avec les mêmes filtres et période, un tri, `total` et
  une page (`page` / `page_size`, jusqu'à 5 000) ; `drill` prend les valeurs de dimension d'une
  cellule agrégée et en fait des filtres (un libellé de mois devient la plage de jours du mois,
  un groupe vide les lignes vides) : les lignes derrière un chiffre sont à un appel. Les **champs
  calculés** sont déclarés dans la demande (`calculated = [{name, label, expr}]`) et utilisés
  comme `calc.<name>` dans les lignes, mesures, filtres et colonnes : un petit langage typé
  (`REVENUE / QTY`, `QTY >= 4 ? 'big' : 'small'`, `company.REGION = 'EU'`, `year(SOLD_ON)`,
  `days(ORDERED, SHIPPED)`, `round`, `abs`, `coalesce`, `upper` / `lower` / `length` / `concat`,
  `in (…)`, `is empty`, `and` / `or` / `not`) compilé dans le dialecte du pool au sein de la même
  instruction, jamais du SQL libre ; une division est réelle et protégée par `NULLIF`, un booléen
  s'affiche `Y` / `N`, une date julienne JDE est convertie avant une fonction de date. Un résultat
  numérique est une mesure, tout autre une dimension ; une erreur de type nomme la position.
  `POST /api/explorer/<app>/calc/test` en compile un et prélève huit valeurs : le « Tester »
  de l'éditeur avant « Enregistrer ».
- **La page (première partie).** Une page Explorateur de données (`/explorer`, la boussole dans
  l'en-tête quand l'appelant a un modèle ; un élément de menu `page` peut aussi y mener) avec le
  **volet des champs** du modèle (les entités avec leur badge 1..1 / 1..n, les dimensions puis les
  mesures Σ, une recherche ; un clic ajoute le champ, l'entonnoir l'ajoute en filtre, un
  glisser le dépose sur une étagère ; un double-clic fait d'une entité l'entité analysée), les
  **étagères** — Lignes (une date avec son regroupement), Mesures (un agrégat chacune, « + » pour
  un nombre de lignes, une dimension déposée là compte ses valeurs distinctes) et Filtres (un
  opérateur selon le type, un champ énuméré ou à liste de référence choisit parmi ses valeurs, une
  date reçoit de → à ; les puces se réordonnent en glissant) — une **barre de période** (le champ
  date, les préréglages et le calendrier partagés), un Top N, et le résultat en tableau : les
  mesures en nombres, les dimensions à travers leur règle enum / liste, triable par en-tête.
  L'analyse se relance d'elle-même quand sa définition change. La vue **Détail** liste les lignes
  avec l'étagère Lignes en colonnes, paginée ; un clic sur une ligne agrégée **descend** vers les
  lignes derrière elle (les clés de l'entité, les dimensions, les champs des mesures), avec les
  valeurs de la cellule affichées et un retour. Un superutilisateur peut afficher le SQL.
- **La page (deuxième partie) : croisé, graphiques, KPI, champs calculés, la fiche.** Le résultat
  change de vue sans nouvelle requête. Le **tableau croisé** replie les dimensions des lignes en
  une hiérarchie dépliable (tout déplier / replier) avec une dimension étalée en colonnes (la
  dernière, ou celle choisie), des sous-totaux sur les lignes de groupe pour une mesure additive
  seulement (une somme de moyennes n'a pas de sens, une mesure non additive garde les valeurs des
  feuilles), une part du parent ou du total à côté de chaque valeur, un total général, un export
  Excel et une descente depuis toute cellule feuille. **Barres, courbes et secteurs** passent par
  le canevas de graphique partagé : x est la première dimension, les séries la deuxième (ou les
  mesures), les 10 premières séries ou parts plus « Autres », les dates dans l'ordre
  chronologique et les autres catégories par valeur, une option empilée ; **KPI** montre une carte
  par mesure avec son total. Le tableau et le détail s'exportent aussi vers Excel. Le volet des
  champs gagne les **champs calculés** : « Nouveau champ calculé » ouvre l'éditeur (nom, libellé,
  l'expression avec des sélecteurs insérer-un-champ et insérer-une-fonction, un Tester qui la
  compile côté serveur et montre le type et huit valeurs d'exemple ; Enregistrer demande un test
  réussi), le champ siège ensuite dans une entité `calc` du volet comme mesure ou dimension, avec
  modification et suppression. En vue détail et après une descente, une ligne d'une entité qui a
  un **écran** ouvre le dialogue de cet écran : la requête de lecture de l'écran est exécutée avec
  les valeurs de clé de la ligne et la fiche s'affiche comme partout ailleurs, modifications
  comprises.
- **Analyses enregistrées et tableaux de bord d'analyses.** Un seul objet `AnalysisDefinition`
  pilote l'éditeur, les tableaux de bord et (ensuite) le digest. La page gagne une barre de mode,
  **Analyses** et **Tableaux de bord**, avec un sélecteur des éléments enregistrés (groupés par
  public, « à moi » signalé), Enregistrer, Enregistrer sous et Supprimer. Une analyse ou un tableau
  de bord est rangé dans le magasin des vues enregistrées (`ly2_user_view`, genres `analysis` /
  `explorer_dashboard`, l'app en clé, l'id un slug du nom) : **privé** sous son propriétaire, ou
  **partagé** sous l'utilisateur réservé `*` pour que toute personne ayant la permission
  d'exploration de l'app le voie ; le propriétaire, le public, une version et le marqueur `bundled`
  voyagent dans l'enregistrement. Enregistrer un objet partagé le change pour tout le monde (la
  fenêtre le dit, « Enregistrer sous » fait votre propre copie) ; supprimer un objet partagé revient
  à son propriétaire ou à un superutilisateur. Un **tableau de bord** est une grille de tuiles (une
  analyse enregistrée chacune, 1 à 4 colonnes de large, trois hauteurs), chacune exécutant son
  analyse dans sa propre vue, avec une période qui prime sur les analyses ayant un champ de
  période ; « Modifier la disposition » déplace, redimensionne, retire et ajoute des tuiles ; le
  crayon ouvre l'analyse dans l'éditeur, une descente depuis une tuile aussi, avec les valeurs de la
  cellule en filtres. Un **catalogue livré** accompagne l'app : `[explorer.<app>.analyses.<id>]` /
  `.dashboards.<id>` dans `explorer.toml`, chacun avec une `version`, installés une fois comme
  objets partagés au démarrage et au rechargement, rafraîchis à un changement de version seulement
  tant que personne n'a modifié la copie (un enregistrement utilisateur retire le marqueur), et
  jamais réinstallés une fois qu'un utilisateur les a supprimés (une ligne marqueur des ids
  installés s'en souvient). Routes `GET / PUT /api/explorer/<app>/saved/<analyses|dashboards>`,
  `DELETE …/<id>`.
- **Export et exécution sans écran.** `POST /api/explorer/<app>/export` rend une analyse
  (enregistrée, ou celle de la page) ou un tableau de bord (une section par tuile) en **xlsx**
  (une feuille par section, en-têtes et sous-totaux en gras, la période et les filtres en note) ou
  en **pdf** (par le pipeline des rapports, avec l'habillage de l'installation : un titre, un
  chapitre par section, des tableaux GFM, les lignes de groupe en gras ; demande l'extra
  `reports`). Un croisé s'exporte aplati avec ses sous-totaux, un graphique comme sa table de
  données, un KPI comme une ligne de totaux, un détail comme ses lignes ; 3 000 lignes au plus par
  section. Les boutons sont dans la barre de mode. En dessous, `liberty.explorer.report` porte la
  seule lecture côté serveur d'une définition enregistrée — les préréglages de période résolus
  comme sur la page, une fenêtre forcée facultative (`from` / `to`) — et `build_sections`, que le
  digest C5 appellera sans écran.
- **Un modèle à partir d'un préréglage de l'assistant écran.** Le graphe de jointures est
  déclaré une fois, dans le préréglage (`config/presets/**.toml`, livré avec l'app comme le
  modèle). Dans Configuration → Explorateur, choisir un préréglage dans l'en-tête du modèle
  **remplit le modèle** : chaque table du préréglage devient une entité (`SELECT *` sur la table,
  ou la `query` « colonnes rapides » du préréglage ; l'id est le nom de la table, le connecteur
  celui du préréglage), la table de base le pivot, les jointures des relations sur des **éléments
  de données** (`F0101.AN8 = F0111.AN8`) résolues sur les colonnes découvertes : la colonne de ce
  nom, celle dont c'est l'élément de dictionnaire, ou sur un connecteur à `dd_prefix` celle dont
  le nom moins le préfixe est cet élément (`ABAN8`, `WWAN8`). Les entités déjà déclarées sont
  gardées et complétées (la clé, les mesures, la date par défaut, une cardinalité restent les
  vôtres) ; le résultat est ce qui s'enregistre et l'exécution ne lit que cela. Une entité peut
  désormais être une `table` (+ `schema`) au lieu d'une requête, et l'éditeur d'entité découvre
  aussi les colonnes d'une table. Routes `POST /admin/explorer/from-preset`,
  `POST /admin/explorer/describe-entity` ; le catalogue de l'assistant écran lit les mêmes fichiers
  par le nouveau chargeur `liberty.presets`.

**nomaflow : le digest — étapes `report` et `notify`**
- Deux nouveaux types d'étape font d'un digest planifié et envoyé par e-mail une simple tâche.
  **`report`** rend une analyse enregistrée de l'Explorateur (`report = "analysis:<id>"`) ou un
  tableau de bord (`dashboard:<id>`, une section par tuile) d'une `app` / `model`, ou un rapport
  de plugin (`report:<scope>:<id>`, avec `params`), au `format` xlsx ou pdf, dans l'espace de
  travail du run (le détail du run propose le fichier). La période est le préréglage `period` de
  l'étape (`lastMonth`, `thisQuarter`…) ou `window_from` / `window_to`, sinon celle de l'analyse.
  **Visibilité** : `as_user = "cfo"` rend sous la portée de données de cet utilisateur (les
  règles de ses rôles avec ses attributs — un digest « filiale » ne contient que cette société) ;
  `as_role` sous les règles littérales d'un rôle ; ni l'un ni l'autre, sans restriction.
  **`notify`** envoie le message par le distributeur de notifications — `recipients` (`user:` /
  `role:` / `email:`), `subject` et `body` avec `{JOB}` `{RUN_ID}` `{FILES}` `{DATE}`, `channels`
  — avec les fichiers du run **en pièces jointes** (`attach = ["*"]`, ou des noms). Les deux se
  modifient dans l'éditeur de tâche (le modèle, les analyses et tableaux de bord partagés, les
  rapports, les rôles se choisissent dans des listes) ; la planification est le cron ou les
  préréglages de la tâche, comme d'habitude. Les exécuteurs lisent l'état vivant de l'application,
  un rechargement est donc vu.

**Écrans : `editable_when`, une règle de lecture seule par ligne**
- Un écran peut dire quand une ligne existante peut être modifiée : `editable_when = [{ field =
  "PERIOD_STATUS", value = ["open", "validated"] }]` garde en lecture seule les lignes d'une période
  close. Le mode édition de la grille laisse ces lignes telles quelles et affiche un cadenas à la
  place de la croix de suppression, la fenêtre de saisie les ouvre en consultation, et le serveur
  refuse une mise à jour ou une suppression dont la ligne d'origine ne satisfait pas la règle (409),
  y compris une requête qui omet le champ de la règle. Les nouvelles lignes ne sont pas concernées.
  Les règles se combinent par ET, les valeurs se comparent sans leurs espaces, comme `disabled_when`.
  Se règle dans l'onglet Général de l'éditeur d'écran.

**Tableaux de bord : une période**
- Un tableau de bord peut porter une `period` : un sélecteur de plage de dates dans sa barre, avec
  les raccourcis habituels (aujourd'hui, hier, 7 / 30 derniers jours, ce mois-ci / mois dernier,
  ce trimestre, cette année / année dernière, 12 derniers mois, toutes les dates), un calendrier
  sur deux mois pour une plage libre et, quand le tableau de bord liste plusieurs dates de
  référence (« Date document », « Payé le »), le choix de la référence. Le tableau de bord s'ouvre
  sur `period.default`. Chaque requête de widget reçoit la plage dans les liaisons `:PERIOD_FROM`
  / `:PERIOD_TO` (liées comme des dates), plus `:PREV_FROM` / `:PREV_TO` pour la période précédente (une année à date se
  compare à l'année précédente à date, un mois au mois précédent à date, un trimestre entier au
  trimestre précédent, le reste à la même durée juste avant) et `:PERIOD_BASIS` ; une requête qui
  ne les mentionne pas reste telle quelle (« Toutes les dates » lie 0001-01-01 à 9999-12-31). Quand la période nomme la colonne de date (`column`, ou
  `dd` retrouvé par les écrans), un widget dont l'écran la porte est filtré côté serveur sans
  toucher à son SQL : l'enveloppe des filtres, avec maintenant des bornes `<COL>_from` /
  `<COL>_to` sur toute colonne connue. L'éditeur de tableau de bord a un bloc Période. Le sélecteur
  de plage et le panneau flottant sont des composants partagés, pour les listes et l'explorateur
  à venir.
- Des valeurs par défaut au niveau de l'application dans Paramètres → App : `default_period` (le
  raccourci sur lequel s'ouvre un tableau de bord qui n'en nomme pas ; un choix dure
  tant que l'onglet du tableau de bord reste ouvert),
  `default_page_size` (la taille de page initiale de la grille ; le plafond de lignes d'un SELECT
  reste sur le pool, le connecteur et l'écran) et `dashboard_cache_seconds`. Un tableau de bord
  rouvert réutilise le résultat de chaque widget pendant cette durée ; le bouton Actualiser de la
  barre passe outre et indique l'heure des données.
- Un widget KPI avec `compare_previous = true` lance aussi sa requête sur la période précédente et
  affiche l'évolution (en pourcentage, ou en points pour un KPI en pourcentage, en vert ou en
  rouge) et la valeur précédente sous le nombre. L'éditeur de widget a la case à cocher.

**nomaflow : étape `file_load`, un classeur ou un CSV dans une table, rejouable par partition**
- Ce que l'import Excel de la grille n'est pas : un chargement qui tourne sans personne au clavier
  (une planification, une chaîne d'étapes), sur les volumes d'une table de faits, rejouable pour une
  période sans toucher aux autres, et qui laisse une trace. L'étape prend un `path` (avec
  `${params.x}` depuis les paramètres d'exécution et `${run.id}`), une `sheet`, la `header_row`, le
  `delimiter` CSV (détecté s'il est vide), un connecteur / une table `target`, `columns` qui relie
  les colonnes cibles aux en-têtes du fichier ou à des `#positions` (les autres se retrouvent par
  leur nom), `constants` pour les colonnes que le fichier ne porte pas (`period =
  "${params.period}"`, `batch_id = "${run.id}"`), `load_mode = "append" | "replace_partition"` avec
  `partition_by`, et `on_error = "fail" | "skip"`.
- Le fichier est lu en flux, jamais chargé entier ; les cellules sont converties au type de la
  colonne cible (entiers, décimaux avec l'un ou l'autre séparateur, dates dans les formes usuelles,
  booléens, texte ; un code que le classeur a transformé en nombre redevient du texte).
  `replace_partition` supprime les partitions présentes dans le chargement (d'après les constantes,
  sinon les valeurs distinctes trouvées dans le fichier) et insère les lignes dans **une seule
  transaction** : un chargement en échec laisse les données précédentes en place, un mois corrigé
  remplace ce mois seulement. Le journal d'exécution et le résultat de l'étape donnent les lignes
  lues, insérées, rejetées, les partitions remplacées et les lignes supprimées, avec les premiers
  rejets cités. L'éditeur d'étapes a son formulaire.
- Trois façons de nommer le fichier. Le `path` de l'étape ; un fichier choisi dans la fenêtre
  « Lancer avec des paramètres », envoyé dans l'espace de travail de la tâche et remis à l'étape
  pour ce lancement (il l'emporte sur le chemin) ; ou un `watch_dir` + `watch_pattern`, où chaque
  fichier correspondant est chargé dans l'ordre des noms, chacun dans sa transaction, puis déplacé
  dans `done/` ou `failed/` sous un nom horodaté : le cas planifié « déposer le fichier sur le
  partage ». Les lignes rejetées vont dans un CSV (fichier, ligne, motif) que le détail de
  l'exécution propose au téléchargement. `[jobs] files_dir` nomme l'espace de travail (par défaut
  `<dossier de config>/.nomaflow/files`), `max_upload_mb` plafonne un envoi.
- Deux garde-fous. `refuse_query`, une requête nommée lancée avant de toucher à quoi que ce soit,
  avec les paramètres d'exécution et les constantes comme liaisons : une ligne en retour refuse le
  chargement et sa première colonne donne le motif (« period 2026-02 is closed »).
  `control_column` + `control_total` : la colonne est sommée sur les lignes chargées et comparée,
  à `control_tolerance` près, à une valeur, un paramètre ou une cellule du fichier
  (`@Totals!B2`) ; un écart annule le chargement de ce fichier et cite les deux nombres.

**Périmètre de données par ligne (première partie)**
- Un rôle peut maintenant restreindre **les lignes** que ses titulaires voient, en plus des
  requêtes qu'ils peuvent exécuter : `[roles.<r>] scope = [{dd = "CO", values = ["00001"]}, …]`
  dans `auth.toml` (le backend base de données garde la même liste dans `ly2_roles.scope`). Une
  règle fixe un élément du dictionnaire (`dd`) ou une colonne de résultat (`column`) à un ensemble
  de valeurs, littérales ou issues d'un attribut de l'utilisateur (`source = "#USER.company#"` ; les
  utilisateurs portent des `attributes` libres). Les rôles se combinent par OU, les colonnes d'un
  même rôle par ET ; un rôle sans périmètre donne accès à tout ; les superutilisateurs ne sont pas
  concernés. `mode` fixe le sort d'une requête sans l'élément : `ignore` (aucune restriction sur cet
  axe) ou `deny` (aucune ligne). `exclude = true` inverse la liste (`SY NOT IN ('00')`, les valeurs
  nulles restent visibles). Une règle peut nommer son `connector` ; ailleurs elle ne dit rien.
  Le périmètre est calculé à la connexion et voyage dans le jeton, sans accès à la base à chaque
  requête.
- La règle `dd` est celle qui protège un élément dans toutes les tables. Une colonne de résultat
  porte l'élément quand l'indication de l'écran le dit, quand elle porte son nom, ou, sur un
  connecteur avec le nouveau `dd_prefix` (JDE : `dd_prefix = 2`, donc `ABCO`, `MCCO`, `SDCO`
  portent tous `CO`), quand son nom sans le préfixe de table est l'élément. Toutes les colonnes
  concernées d'une requête sont restreintes (une jointure F0101 / F0006 filtre `ABCO` et `MCCO`),
  sans indication d'écran colonne par colonne. Les colonnes texte suivent les règles de dialecte
  des filtres : avec `trim_strings` sur le pool (CHAR / NCHAR JDE, complétés par des espaces), la
  colonne est comparée sans ses espaces et les valeurs nettoyées.
- Appliqué en un seul endroit, le connecteur SQL : chaque SELECT (grille, flux, synthèse, export,
  tableaux de bord, requêtes de l'assistant, rapports) est enveloppé dans `SELECT * FROM (<sql>)
  lib_rls WHERE …` avec de vrais paramètres, et une mise à jour ou une suppression d'une ligne hors
  périmètre est refusée (403). `/auth/me` renvoie les attributs et le périmètre calculé.
- **Les rôles se modifient dans un panneau, sur l'arbre des menus.** Paramètres → Accès → Rôles
  affiche le rôle à côté de la liste, à la place d'une fenêtre remplie de chaînes de permissions. Le
  rôle reprend l'arbre de la barre latérale, un bloc par application, avec hériter / autoriser /
  refuser sur chaque nœud : un dossier se propage à ses enfants, une feuille montre ce qu'elle
  exécute, et un œil indique si la barre latérale l'affichera pour un titulaire du rôle, jokers
  compris. « Tout sauf le dossier Sécurité », c'est la base « accès complet » plus un refus sur le
  dossier ; « ce dossier seulement », c'est la base vide plus une autorisation. Les règles hors
  menus (un connecteur entier, une requête, un point d'accès, un tableau de bord, l'assistant, un
  motif expert) se trouvent sous l'arbre. Les chaînes écrites sont celles de l'éditeur précédent :
  les rôles existants s'ouvrent tels quels et rien ne change côté serveur.
- **Le périmètre de données dans l'éditeur de rôle, les attributs sur l'utilisateur.** Le panneau du
  rôle gagne un onglet Périmètre de données : une ligne par règle (« Société (CO) in 00001, 00050 »,
  « SY not in 00 », « CO = user.company »), avec un formulaire qui choisit l'élément dans le
  dictionnaire, ou un simple nom de colonne pour une colonne sans élément (proposé d'après les
  écrans du connecteur), les valeurs dans l'énumération ou la recherche de
  l'élément quand il en a une, l'attribut utilisateur à lire à la place, l'exclusion, ce que renvoie
  une requête sans l'élément, et un connecteur facultatif. Le formulaire utilisateur reçoit une
  liste « Attributs de périmètre » (`company = 00001, 00050`, une virgule fait une liste ; les clés
  sont proposées d'après les règles des rôles), et le profil affiche les attributs de l'utilisateur
  et son périmètre calculé, en clair.
- Mise en place sans l'interface : `liberty-admin create-role <r> --scope '{dd =
  "CO", source = "#USER.company#", mode = "deny"}'`, `set-scope <r> --rule … | --clear`,
  `list-roles`, `create-user --attribute company=00001,00050`, `set-attributes <u> CLÉ=VALEUR…
  [--replace]` (`CLÉ=` supprime) ; la même chose par `PUT /admin/access/roles/{name}` (`scope`) et
  les `attributes` des utilisateurs. Avec OIDC, `[oidc] attribute_claims = { company = "company",
  pole = "department" }` remplit les attributs depuis le jeton d'identité à chaque connexion (un
  claim qui disparaît retire son attribut ; les attributs posés localement sont conservés).

## 7.0.58 — 2026-10-27

**Installation / mise à jour**
- **Corrigé : l'image Docker ne pouvait pas ouvrir sa base par défaut.** Le pilote `aiosqlite`, celui
  du pool `sqlite+aiosqlite://` fourni dans la configuration par défaut et utilisé par la disposition
  Light, n'était installé qu'en développement depuis la première version. Le serveur démarrait quand
  même (le backend d'authentification TOML n'a pas besoin de base), mais les paquets de changements,
  les vues enregistrées et nomaflow restaient désactivés sans message, et `/ready` répondait 503 sur
  toute installation Light. Le pilote fait maintenant partie des dépendances de l'image.
- **Corrigé : une installation qui perdait toute sa configuration après un changement de TLS ou une
  mise à jour.** Relancer `install.sh` (la méthode documentée pour activer le TLS) ou exécuter
  `docker compose -f docker-compose.full.yml pull` recalculait la liste des fichiers compose à partir
  des options de la commande en cours : les fichiers TLS et apps disparaissaient, le conteneur
  redémarrait sans le montage `/apps` et recréait les fichiers de configuration vides. Les données
  n'étaient pas perdues, mais l'installation paraissait réinitialisée. `install.sh` réutilise
  maintenant la valeur `COMPOSE_FILE` enregistrée dans `.env` ; seule l'option `--ssl` remplace le
  fichier TLS.
- **Nouvelle commande `release/liberty`**, point d'entrée unique d'une installation Docker :
  `install`, `start`, `stop`, `restart`, `status`, `doctor`, `ssl letsencrypt|provided|off`,
  `apps <wheel>`, `upgrade [--tag] [--apps]`, `backup`, `restore <dossier>`, `logs`, `migrate`. La
  liste des fichiers compose est enregistrée dans `.env` ; seules les commandes `ssl` et `apps` la
  modifient. `doctor` affiche ce qui ne va pas et la correction à appliquer ; `upgrade` enchaîne le
  diagnostic, une sauvegarde obligatoire, le téléchargement de l'image, le redémarrage, les migrations
  de schéma et l'état final.
- **Nouvelle commande `liberty-admin migrate [--dry-run]`** : applique, ou liste avec `--dry-run`, les
  révisions Alembic en attente de chaque application (`plugins/<app>/db`), et les enregistre dans
  Paramètres → Historique → Mises à jour. Elle remplace le lancement manuel de la tâche
  `nomasx1-upgrade-schema-1` après une mise à jour des applications.
- `liberty-admin` vérifie maintenant la clé de licence comme le serveur ; auparavant, les commandes
  d'administration ignoraient sans message les connecteurs sous licence.
- **`liberty upgrade` produit un rapport et `liberty rollback` annule une mise à jour.** Chaque
  exécution enregistre ce qui s'est passé (versions avant et après, étiquette d'image, fichiers
  compose, dossier de sauvegarde, constats du diagnostic, résultat de chaque étape, migrations de
  schéma appliquées) en JSON et en Markdown dans le volume de configuration (`.versions/upgrades/`)
  et l'ajoute à Paramètres → Historique → Mises à jour, à côté des changements de version
  (`liberty-admin record-upgrade`). Avant le téléchargement de la nouvelle image, l'image en cours
  d'exécution est conservée sous une étiquette locale `rollback-<horodatage>` ; `liberty rollback`
  restaure la sauvegarde prise avant la mise à jour et relance cette image.
- Le contrôle de santé du conteneur interroge maintenant `/ready` (la base du framework répond) au
  lieu de `/info` (le processus est démarré) : une pile dont la base est injoignable apparaît
  `unhealthy`.
- Au démarrage, le conteneur signale dans son journal les migrations de schéma en attente ;
  `LIBERTY_AUTO_MIGRATE=1` les applique au démarrage.
- **Corrigé : une version qui ajoute une colonne à l'une des tables du framework ne casse plus les
  installations mises à jour.** L'historique des exécutions nomaflow, les paquets de changements, les
  vues enregistrées et les tables `ly2_*` optionnelles étaient créés avec `create_all`, qui ne modifie
  jamais une table existante (les paquets de changements portaient une liste d'`ALTER TABLE` écrite
  à la main pour cette raison). Au démarrage, chaque module compare maintenant ses modèles aux tables
  réelles et ajoute les colonnes manquantes, avec la valeur par défaut du modèle pour les lignes
  existantes ; les ajouts sont consignés sous `framework-schema` dans Paramètres → Historique → Mises
  à jour, à côté des migrations des applications.
- **Corrigé : la mise à jour des applications sous licence ne perd plus les modifications de
  l'exploitant et n'oublie plus les ajouts du produit.** `liberty-apps install` copiait des fichiers
  entiers : sans `--force-config`, un fichier existant était conservé tel quel (un nouvel écran, une
  nouvelle entrée de menu ou de dictionnaire n'arrivait jamais) ; avec l'option, chaque fichier était
  remplacé (vos modifications dans les écrans, menus, dictionnaire, tableaux de bord, graphiques et
  actions étaient perdues ; l'indicateur `override` était ignoré, seul `connectors.toml` gardait ses
  secrets). L'installateur fusionne maintenant **entité par entité**, avec les règles que Paramètres →
  Package & Deploy appliquait déjà : les ajouts du produit sont ajoutés ; les entités marquées
  `override = true`, celles que vous avez créées et celles que vous avez modifiées sont conservées ;
  les entités du produit jamais touchées sont rafraîchies ; ce que le produit a retiré n'est supprimé
  que si vous n'y aviez pas touché. `[pools.*]` et chaque secret `ENC:` viennent toujours de votre
  fichier, `theme.toml` est le vôtre. La livraison est enregistrée dans `<config>/.bundled/` pour que
  la mise à jour suivante distingue « intact » de « modifié ». `--force-config` signifie désormais
  « rafraîchir aussi les entités du produit que j'ai modifiées sans les marquer » ; `--dry-run` affiche
  le plan, et `liberty apps` / `liberty upgrade --apps` le montrent avant d'écrire. Les entités
  conservées parce que modifiées localement sont listées pour vérification. (`liberty.config_merge`,
  partagé avec Package & Deploy.)
- **Durcissement des dispositions livrées.** Le conteneur exécute l'application sous l'utilisateur
  `liberty` (uid 1000) et non plus root : il démarre en root uniquement pour corriger le
  propriétaire du volume de configuration et du montage des applications d'une installation
  antérieure, puis abandonne ses privilèges (`LIBERTY_RUN_AS_ROOT=1` pour l'ancien comportement).
  Postgres n'est publié que sur `127.0.0.1` (`POSTGRES_BIND=0.0.0.0` l'ouvre). Le tableau de bord
  Traefik reçoit un mot de passe aléatoire par installation (`liberty dashboard-password` en
  génère un nouveau ; `doctor` signale l'ancien mot de passe par défaut). Les surcouches TLS
  redirigent HTTP vers HTTPS et envoient les en-têtes de sécurité. Chaque variable `LIBERTY_*` /
  `POSTGRES_*` / `PGADMIN_*` se lit aussi depuis `<NOM>_FILE` (secrets Docker / Swarm /
  Kubernetes).
- **Chaîne d'approvisionnement.** Les dépendances Python sont figées dans `requirements.txt` (un
  verrou pip-compile partagé par l'image, l'intégration continue et l'environnement de
  développement ; il correspond à ce que l'image 7.0.57 exécutait déjà) ; les images de base et
  les services compose sont épinglés à une version précise et mis à jour par Dependabot ; la
  publication attache un SBOM et une provenance à l'image et exécute Trivy (échec sur une faille
  CRITICAL / HIGH corrigeable). Le client Oracle Instant Client est téléchargé chez Oracle à la
  construction de l'image et vérifié par SHA-256, au lieu de 146 Mo d'archives dans git (une
  copie locale reste possible pour une construction hors ligne).
- **Identifiants de requête et journaux JSON.** Chaque réponse porte `X-Request-ID` (celui de
  l'appelant ou un nouveau) et chaque ligne de journal écrite pendant son traitement porte le
  même identifiant ; `[app] log_format = "json"` émet un objet JSON par ligne.
- **Nouvelle commande `liberty-ops` pour les installations Python** (pipx ou venv, avec ou sans
  systemd), pendant de `release/liberty` : `status`, `doctor`, `start` / `stop` / `restart` / `logs`,
  `backup` / `restore` (dossier de configuration, dossier des applications, fichier SQLite,
  `pg_dump`), `migrate`, `upgrade [--version X] [--apps WHEEL]` (diagnostic → sauvegarde
  obligatoire → `pipx upgrade` ou version épinglée → wheel des applications → migrations →
  redémarrage → rapport → état) et `rollback` (version précédente et sauvegarde prise avant la mise
  à jour). Le rapport est le même que celui du chemin Docker, dans Paramètres → Historique → Mises à
  jour.

## 7.0.57 — 2026-10-26

**Rechargement**
- **Corrigé : un rechargement de la configuration laissait certains sous-systèmes sur l'ancien
  registre de pools.** Les paquets de changements, les vues de grille enregistrées, la base de
  nomaflow et (sur le chemin du watcher de fichiers) le backend d'authentification conservaient le
  registre d'avant le rechargement ; comme un registre libéré reconstruisait silencieusement ses
  moteurs à partir de son ancienne configuration, ils continuaient avec les anciens identifiants de
  pool jusqu'au redémarrage. Tous les chemins de rechargement (Paramètres → Recharger, le watcher,
  une rotation de licence) passent désormais par un `rebuild_runtime` unique qui repointe chaque
  composant et ferme définitivement l'ancien registre.
- Le framework démarre même si la base par défaut est injoignable au démarrage (nomaflow est
  désactivé pour cette exécution avec un avertissement au lieu de bloquer toute l'application).
  Nouvelle sonde de disponibilité `GET /ready` : `SELECT 1` sur le pool par défaut, 503 en cas
  d'échec ; `/health` reste une simple sonde de vie.

**Sécurité**
- **Les erreurs base de données ne renvoient plus l'instruction SQL ni les valeurs liées** aux
  utilisateurs ordinaires : ils reçoivent le message du pilote et un `error_id` ; les
  superutilisateurs gardent le texte complet. L'instruction et les valeurs ne sont écrites dans le
  journal serveur que si `debug_sql` est activé sur le pool.
- **Rotation des jetons de rafraîchissement.** Chaque `/auth/refresh` renvoie un nouveau jeton et
  consomme celui présenté ; le représenter plus de `[auth] refresh_reuse_grace` secondes après
  (60 s par défaut — deux onglets utilisant le même jeton stocké) est refusé. Les clients API
  doivent conserver le jeton de chaque réponse (l'application web le fait déjà).
- **Limitation des connexions** : après `[auth] login_max_failures` échecs pour un identifiant dans
  `login_window_seconds` (10 en 5 min par défaut ; 5× par adresse cliente), `/auth/login` répond
  429 avec `Retry-After`. `login_max_failures = 0` désactive la limitation.
- Les JWT sont signés via PyJWT (python-jose, plus maintenu, est retiré — mêmes claims et même
  secret, les sessions existantes restent valides). Un `LIBERTY_JWT_SECRET` de moins de 32 octets
  est signalé une fois au démarrage.
- `/info` anonyme ne renvoie que des compteurs et des indicateurs ; les noms de connecteurs / pools,
  l'emplacement du magasin d'authentification et le modèle IA sont réservés aux appels
  authentifiés.
- `POST /admin/import-package` : limite de 50 Mo à l'envoi et garde de 200 Mo décompressés.

**Installation**
- **Extras optionnels.** WeasyPrint (rapports PDF), ldap3 (l'étape `ldap_sync`) et Alembic +
  psycopg2 (les migrations de schéma des applications) ne sont plus des dépendances de base :
  installez `liberty-next[all]` (ou `[reports]` / `[ldap]` / `[alembic]`). L'image Docker embarque
  tous les extras, sans changement. Une installation de base démarre sans Pango ; une demande de
  PDF répond alors 503 avec l'indication d'installation, les rapports markdown continuent de
  fonctionner.
- **Corrigé : l'envoi d'un paquet (Package & Deploy) ne fonctionnait pas hors d'un venv disposant
  par hasard de `python-multipart`** — la dépendance est déclarée, et le contrôle qui rejetait
  chaque fichier réel (« missing 'package' file part ») est corrigé.

**Application web**
- **Premier chargement plus rapide** : l'éditeur Monaco a quitté le bundle de démarrage (816 →
  226 ko gzippés avant l'affichage de la page de connexion) ; il se charge à la première ouverture
  d'un éditeur SQL.
- Une erreur d'affichage dans un onglet ne vide plus toute l'application : l'onglet affiche
  l'erreur avec un bouton Recharger et les autres onglets continuent de fonctionner.
- La réponse de l'assistant IA peut être **interrompue** en cours de flux ; ce qui a été reçu est
  conservé.
- Le bouton Assistant IA suit le thème (variante claire correcte).

**Documentation**
- `CLAUDE.md` est désormais une carte concise du code ; le récit complet de la construction est
  déplacé dans `docs/history/`.

## 7.0.56 — 2026-10-26

**Connecteurs**
- **Corrigé :** un rechargement à chaud de `connectors.toml` / `dictionary.toml` reconstruisait les
  pools Oracle en mode *thin* (le watcher ne transmettait pas `[app] oracle_thick` au registre
  reconstruit) : les connexions en chiffrement réseau natif (NNE) échouaient après toute modification
  de configuration, jusqu'au redémarrage suivant.

**Build, publication et tests**
- **L'intégration continue conditionne chaque publication.** Un nouveau workflow CI exécute la suite
  de tests backend ainsi que la vérification TypeScript + le build de production du frontend à chaque
  push sur `develop` et à chaque pull request ; le workflow de publication l'attend désormais, rien
  n'atteint PyPI ni le registre Docker en échec.
- **Les notes de version sont obligatoires.** Une publication s'arrête avec une erreur explicite
  lorsque `RELEASE.md` n'a pas de section pour la version publiée (le comportement précédent insérait
  un espace réservé vide — la 7.0.55 est sortie ainsi). Le tag git est maintenant créé *avant* la
  publication sur PyPI.
- **Fichier de verrouillage frontend réparé.** `package-lock.json` contenait une entrée `yaml`
  incohérente que npm 10 refusait lors du build de l'image ; il est régénéré et l'image (comme la CI)
  installe désormais avec `npm ci`, qui échoue bruyamment si le fichier dérive à nouveau.
- Les tests de l'endpoint de santé ne dépendent plus de la configuration locale du poste de
  développement.
- Dependabot maintient à jour les dépendances Python, npm, GitHub Actions et les images de base
  Docker (hebdomadaire, groupé, vers `develop`).

**Documentation**
- Suppression des références à des documents de conception qui n'existent plus (`docs/PLAN.md`,
  `docs/PHASE13.md`) et à un `liberty-apps/Dockerfile` qui n'a jamais existé ; le guide d'exploitation
  de nomaflow se trouve dans le dépôt des applications (`docs/NOMAFLOW.md`).

## 7.0.55 — 2026-07-16

**Connecteurs — mode « thick » Oracle (Native Network Encryption)**
- **`[app] oracle_thick`, à l'échelle de l'application.** Un client a activé le chiffrement réseau
  natif d'Oracle (NNE), que le mode « thin » (pur Python) de python-oracledb ne sait pas négocier
  (`DPY-3001`). Lorsque l'option est active, chaque pool Oracle s'appuie sur le client OCI **thick**
  (l'Instant Client embarqué dans l'image) au lieu du pilote asynchrone thin — `ThickAsyncEngine`
  expose la même surface `AsyncEngine` que le framework utilise (execute / stream / begin / dispose)
  au-dessus d'un moteur SQLAlchemy synchrone, en exécutant les appels de chaque connexion sur son
  propre exécuteur mono-thread (les connexions oracledb ne sont pas thread-safe). Les pools Postgres
  ne sont pas concernés.
- L'option vaut **pour tout le processus, pas par pool** : `init_oracle_client()` est global, le choix
  thick / thin est donc tout ou rien. Elle se règle dans Paramètres → Application ; un redémarrage
  l'applique.

## 7.0.54 — 2026-07-14

**Connecteurs — multi-environnement (un connecteur, plusieurs pools)**
- **Un connecteur SQL peut désormais s'exécuter sur plusieurs pools.** Déclarez `pools = ["…"]` en
  plus du `pool` par défaut : les *mêmes* requêtes + écrans s'exécutent sur n'importe lequel — un
  seul connecteur dessert plusieurs instances DB / JDE, sans cloner les connecteurs ni dupliquer les
  écrans. Le pool est choisi à l'exécution :
  - **Interface** — le sélecteur d'application affiche un sélecteur **Pool** lorsque l'application
    courante couvre un connecteur multi-pools ; choisir un pool réexécute ses écrans sur cette
    instance. Le choix voyage via l'en-tête `X-Liberty-Pool` et n'est appliqué qu'aux connecteurs qui
    possèdent ce pool (les écrans d'une application interrogent plusieurs connecteurs — un connecteur
    mono-pool garde son pool par défaut au lieu d'échouer). Le choix est mémorisé par application.
  - **Tâches** — les étapes `sql_copy` / `sql_query` acceptent `source_pool` / `target_pool` pour
    cibler une instance précise sans nouveau connecteur.
- Le `pool` (par défaut) et les `pools` (supplémentaires) du connecteur se choisissent dans une
  **liste déroulante des pools configurés** (Paramètres → Connecteurs → Paramètres…), sans saisie.
- Entièrement rétrocompatible : un connecteur avec seulement `pool` se comporte comme avant.
  L'ensemble autorisé est `[pool] + pools` ; une requête/tâche ne peut atteindre un pool hors de cet
  ensemble. Seuls les *noms* de pool sont exposés à l'interface — jamais l'URL ni les identifiants.

## 7.0.53 — 2026-07-14

**nomaflow**
- **Préréglages planifiables.** Un préréglage de tâche (un jeu de paramètres d'exécution
  enregistré) peut désormais porter son propre cron + fuseau horaire. Le planificateur exécute la
  tâche selon ce planning avec les paramètres / op_kwargs / bascules d'étapes / niveau de log du
  préréglage — une même tâche s'exécute donc sur plusieurs plannings avec des paramètres
  différents, sans clonage. Chaque préréglage a sa propre bascule **activé**, **indépendante du
  `enabled` de la tâche** : un préréglage activé se déclenche même si le planning propre de la
  tâche est désactivé (le `enabled` de la tâche ne gouverne que son propre cron). La vue Planning
  affiche désormais une ligne par planning (le cron de la tâche et celui de chaque préréglage), et
  un déclencheur planifié mais désactivé est signalé.
- **Nommer un clone ; supprimer une tâche.** Le clonage d'une tâche demande désormais le nouvel
  identifiant (celui de l'éditeur est immuable, l'ancien `<id>_copy` automatique était donc
  irrenommable). Une action **Supprimer** retire une tâche de `jobs.toml` (configuration
  uniquement — l'historique des exécutions est conservé).
- **Correction** de la fenêtre « Exécuter avec paramètres » qui débordait horizontalement et
  masquait le bouton « Enregistrer le préréglage ».

**Docker**
- **pgAdmin écoute en IPv4.** Les images récentes `dpage/pgadmin4` utilisent par défaut l'adresse
  d'écoute `[::]` (IPv6) ; sur un hôte où l'IPv6 est désactivée, l'attachement échoue (`Address
  family not supported by protocol`) et pgAdmin ne démarre jamais. La composition full définit
  désormais `PGADMIN_LISTEN_ADDRESS=0.0.0.0`.

## 7.0.52 — 2026-07-05

**Docker**
- **Le client Oracle en mode thick se charge de nouveau sur l'image de base actuelle.** L'Instant
  Client embarqué a besoin de `libaio.so.1`, mais Debian trixie livre libaio sous le nom
  `libaio1t64`, qui fournit `libaio.so.1t64` (renommage lié à la transition time_t) — si bien que
  `init_oracle_client()` échouait avec `DPI-1047: libaio.so.1: cannot open shared object file`
  alors même que le client et libaio étaient présents. L'image installe désormais libaio dans sa
  propre couche (sans `--no-install-recommends`, qui écartait le vrai paquet) et ajoute un lien
  symbolique de compatibilité `libaio.so.1 → libaio.so.1t64` — ABI identique sur les architectures
  64 bits produites — de sorte que la lecture des LOB via database link en mode thick fonctionne
  sans aucune manipulation.
- **Notes de version désormais incluses dans l'image.** Le `.dockerignore` excluait `**/*.md`, ce
  qui retirait `RELEASE.md` / `RELEASE.fr.md` du contexte de build avant leur empaquetage — d'où le
  message « No release notes bundled with this build » dans Paramètres → Notes de version côté
  conteneur (cela fonctionnait depuis les sources en développement). Les deux fichiers de notes sont
  de nouveau ré-inclus.

## 7.0.51 — 2026-07-05

**Connecteurs**
- **Lecture en mode thick des LOB via un database link.** Le mode asynchrone (thin) de
  python-oracledb ne peut pas lire un LOB à travers un database link (échec ORA-22992 / ORA-03149 —
  le LOB revient sous forme de locator distant). `liberty.connectors.thick.fetch_thick(pools, pool,
  sql)` exécute ce type de requête dans un sous-processus éphémère qui active le client thick (OCI)
  *uniquement là*, et renvoie les lignes (LOB matérialisés en bytes) à l'appelant asynchrone — l'app
  principale reste thin/async. L'**Instant Client Oracle est désormais inclus dans l'image**
  (amd64 + arm64), et `PoolRegistry.oracle_connect_params` expose le DSN/identifiants déchiffrés d'un
  pool. À n'utiliser que là où le mode thin ne peut pas (un SELECT de LOB via dblink).

## 7.0.50 — 2026-07-04

**Connecteurs**
- **Liens de base par schéma (`#DBLINK.<NAME>#`)** — un pool peut désormais associer un suffixe de
  database link à chaque schéma (`[pools.X] dblinks = { SY = "@ORCLPROD", … }`), ajouté à la table
  *après* son préfixe `#SCHEMA.<NAME>#` (`…F0092#DBLINK.SY#` → `SY920.F0092@ORCLPROD`). Un jeton non
  mappé ou vide disparaît, si bien que la même requête s'exécute en local quand le schéma n'est pas
  distant ; une valeur non vide doit être une référence `@link` (protection anti-injection).

**nomaflow**
- **Les lignes de log des plugins apparaissent enfin dans le journal d'exécution.** Le `RunLogHandler`
  par exécution n'était attaché qu'à l'arbre `liberty.*` : un espace de noms de plugin enregistré avant
  le démarrage (ex. `nomasx1`) voyait ses lignes sur la sortie standard mais jamais dans l'interface.
  `install()` attache désormais *tous* les espaces de noms enregistrés.
- **Taille du tampon de log configurable** — `[jobs] run_log_max_lines` (5000 par défaut) plafonne le
  tampon circulaire de log par exécution ; augmentez-le pour les jobs émettant des dizaines de milliers
  de lignes (ex. un ETL table par table sur des milliers de tables) afin de ne pas perdre le début.

## 7.0.49 — 2026-06-21

**Documentation**
- Notes de version françaises (`RELEASE.fr.md`) mises à jour jusqu'à la 7.0.48 — entrées rédigées en
  français pour les versions 7.0.39 à 7.0.48 (le fichier était resté figé à la 7.0.27).

## 7.0.48 — 2026-06-21

**Écrans**
- **Option `lock` sur `default_when`** — une valeur par défaut conditionnelle peut désormais être
  pré-remplie sans verrouiller le champ. Avec `lock = false`, la valeur est renseignée lorsque la
  condition devient active mais le champ reste modifiable (par exemple proposer `*ALL` par défaut sur
  une colonne à liste de valeurs tout en laissant l'utilisateur la restreindre) ; sans `lock` ou avec
  `lock = true`, le comportement précédent (valeur imposée, champ en lecture seule) est conservé.

**Paramètres**
- Les notes de version s'affichent à la taille de texte du panneau (le journal des modifications
  n'affiche plus de titres surdimensionnés).

## 7.0.47 — 2026-06-15

**Boîte de dialogue**
- Les **colonnes clés masquées** (ou absentes du formulaire) sont de nouveau correctement prises en
  compte à l'enregistrement : la boîte de dialogue mémorise la valeur d'origine de **toutes** les
  colonnes chargées pour les paramètres `:<COL>_ORIGINAL` de la requête `_put` (et plus seulement les
  champs affichés). Une ligne dont la clé est une colonne masquée met ainsi à jour le bon
  enregistrement.
- La **détection des modifications** ne porte de nouveau que sur les champs modifiables : annuler une
  boîte de dialogue sans rien changer ne déclenche plus la fenêtre « Modifications non enregistrées ».

**Assistants**
- Le générateur CRUD produit des noms de colonnes et de paramètres **en majuscules** (comme
  l'assistant SELECT) : les colonnes JD Edwards ressortent en majuscules.
- Le générateur de liste de valeurs / séquence n'impose plus de choisir une table : on peut **saisir
  directement le SQL** et utiliser quand même « Utiliser cette requête ».

**SQL / erreurs**
- Les erreurs de base de données présentent le **SQL et les paramètres liés dans des blocs lisibles**
  (un paramètre par ligne) dans le détail dépliable.
- Les deux-points contenus dans les chaînes littérales sont échappés avant l'analyse des paramètres
  par SQLAlchemy : un littéral comme `':0'` n'est plus pris pour un paramètre lié.

## 7.0.46 — 2026-06-15

**Authentification**
- **Renouvellement silencieux du jeton** — le jeton d'accès se renouvelle tout seul, en amont de son
  expiration et après toute réponse 401, si bien qu'une session active ne se ferme plus environ
  toutes les heures.

**Erreurs**
- Les erreurs de base de données brutes sont réduites à un **résumé concis assorti d'un détail
  dépliable**, dans la boîte de dialogue d'écran comme dans les bandeaux de la grille (édition en lot,
  écran proxy), au lieu d'afficher l'intégralité du message du pilote.

**Boîte de dialogue**
- Les champs **BOOLEAN / ENUM** désactivés s'affichent en case à cocher / libellé en lecture seule
  (comme dans la grille), et non plus sous la forme du code brut stocké.

## 7.0.45 — 2026-06-14

**Assistant de création d'écran**
- Créez un écran à partir d'une **requête de connecteur existante** (réutilisation en lecture seule),
  et plus seulement d'une table physique ; les presets de catalogue adossés à une requête réutilisent
  celle-ci au lieu d'en générer un double.
- L'étape **Vue grille** (la vue partagée par défaut) est désormais distincte de l'étape facultative
  **Colonnes du dialogue** ; la requête de lecture sélectionne toutes les colonnes, et la vue / le
  dialogue choisissent ce qui est affiché.
- Les écrans créés activent **`auto_load`** et l'espace de travail se rafraîchit après la génération :
  le nouvel écran s'ouvre sans rechargement manuel du navigateur.
- Sélecteurs de colonnes : sélecteur de **menu parent en arborescence**, groupes de tables sources
  **repliables et filtrables**, panneaux défilants pleine hauteur, « tout ajouter » par table et
  indicateurs de chargement.

## 7.0.44 — 2026-06-13

**Piste d'audit**
- **Différentiel de valeurs à la volée** — une ligne se déplie pour afficher ses valeurs AVANT /
  APRÈS champ par champ, reconstituées à la demande à partir de l'instruction DML stockée ; la table
  des valeurs source peut donc être purgée tout en restant reconstituable.
- Traitements de **purge** et de **reconstruction des valeurs** pour gérer l'historique d'audit.
- Améliorations de la vue Synthèse (sous-lignes dépliables natives à la place d'une grille imbriquée).

## 7.0.43 — 2026-06-13

**Grille**
- **Vues de grille enregistrées** — vues partagées nommées et vues par utilisateur (colonnes, tri,
  regroupement, taille de page), accessibles depuis le sélecteur de vues de la grille.
- **Vue Synthèse** — lignes parentes agrégées côté serveur (comptes exacts sur l'ensemble des
  données), avec un chevron qui charge les lignes sous-jacentes à la demande ; regroupement par jour /
  mois / année.

**Filtres et traitements**
- Filtrage à la journée sur les colonnes d'horodatage ; niveau d'exécution **WARNING** pour les
  traitements.

## 7.0.42 — 2026-06-13

**Sécurité**
- Les **colonnes régies par la règle PASSWORD** sont chiffrées au repos (AES-GCM, préfixe `ENC:`), et
  un mot de passe laissé vide lors d'une mise à jour conserve le secret stocké au lieu de l'écraser.

## 7.0.41 — 2026-06-13

**Rapports**
- **Listes déroulantes dans le formulaire d'exécution** — les paramètres de rapport peuvent déclarer
  des `options`, et la fenêtre d'exécution affiche une liste déroulante avec recherche au lieu d'un
  champ de saisie libre. Les choix sont résolus côté serveur (liste statique, connecteurs configurés,
  schémas d'un connecteur, ou requête de connecteur nommée associant valeur et libellé) et peuvent
  fonctionner en cascade — par exemple un sélecteur d'application qui liste les applications par nom
  sur le connecteur choisi.

## 7.0.40 — 2026-06-12

**Documentation**
- README : historique des mises à jour et notes de version, `release/upgrade.sh`, et une procédure de
  reprise en cas d'échec de publication (notamment la limitation du push de tag sur les fichiers de
  workflow par l'application GitHub).

## 7.0.39 — 2026-06-12

**Historique de configuration**
- L'**historique des mises à jour** suit les changements de version du logiciel au démarrage — socle
  **et** applications sous licence, de façon indépendante — présenté sous Paramètres → Historique →
  Mises à jour, avec les notes de version intégrées.
- **Notes de version** livrées dans le paquet (`RELEASE.md` / `.fr`), servies par composant.

## 7.0.27 — 2026-06-12

**Assistant de création d'écran**
- Nouvel **Assistant de création d'écran** (superutilisateur, barre latérale, au-dessus de Monitoring) —
  un assistant guidé qui transforme des tables choisies en écran + dialogue + menu en une passe :
  tables & jointures, colonnes → onglets, revue du dictionnaire et placement du menu.
- **Catalogue de presets** — presets de tables gérés par l'opérateur (`config/presets/`), parcourables
  et recherchables ; en sélectionner un câble automatiquement les jointures. Inclut un catalogue
  JD Edwards Address Book.

**Dictionnaire**
- Table de scan partagée entre l'éditeur de dictionnaire et l'assistant : les entrées existantes sont
  détectées et seules les manquantes sont proposées, avec les listes Format/Règle, la valeur de règle,
  les **paramètres de lookup UDC** et la valeur par défaut.

**Historique de configuration**
- **Historique des mises à niveau** — Paramètres → Historique → Mises à niveau enregistre chaque
  changement de version de l'application.
- **Notes de version** — cette vue.

## 7.0.26 — 2026-06-01

- **Versionnage des bundles** écran + dépendances (Phase 2) : chaque sauvegarde d'écran capture sa
  clôture de dépendances ; la restauration rétablit l'écran *avec* ses requêtes/lookups/entrées de
  dictionnaire.
- Tâche de **purge de rétention** pour les snapshots de configuration ; suppression par version et par
  fichier.
- Mode écran en lecture seule ; déplacer un champ entre onglets de dialogue depuis l'inspecteur.

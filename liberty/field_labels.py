"""The words a consultant reads in the forms built from the configuration models.

A form of the builders is drawn from a model's JSON schema: its label was the field's name
("Dd", "Rules Values", "Disable On Add") and its hint the developer's documentation of the field,
shown raw. This catalogue gives every field of those forms a **label** in business words and **one
short sentence** of help; :func:`apply_labels` writes both into the schema the builders receive
(``GET /admin/config/schema``) and keeps the model's own description — the long text, with its
examples and its notation — behind the form's "more" (``x_more``).

Why a catalogue and not ``title=`` on each field: the models' descriptions are documentation other
readers use as they are; here every word of the forms sits in one file, read in one sitting, and a
field added to a model without an entry fails ``tests/test_field_labels.py``.

Two languages: ``LABELS`` (English) and ``LABELS_FR`` (French), the same classes and fields, each
French section right after its English one. The forms are given the request's language
(``X-Liberty-Lang``: French when it starts with ``fr``, English otherwise); an entry without its
French falls back to the English. The "more" stays the model's own text, in English.

An entry is ``"field": ("Label", "One short sentence.")`` under the class that DECLARES the field:
a model inherits the entries of its bases (``_ActionBase`` gives every action its id and label).
"""

from __future__ import annotations

import re
from typing import Any, get_args, get_origin

from pydantic import BaseModel

#: The longest a hint may be: one sentence a consultant reads at a glance.
MAX_HINT = 130
#: The longest a label may be: it sits on one line above its field.
MAX_LABEL = 34
#: A model's own description shorter than this says nothing the hint does not: no "more".
MORE_FROM = 110

Label = tuple[str, str]

_KEEP: Label = ("Keep on upgrade", "An upgrade of the application leaves this one exactly as you saved it.")
_TRANSLATIONS: Label = ("Translations", "The label in the other languages.")
_KEEP_FR: Label = ("Conserver à la mise à niveau", "Une mise à niveau de l’application le laisse exactement tel que vous l’avez enregistré.")
_TRANSLATIONS_FR: Label = ("Traductions", "Le libellé dans les autres langues.")

LABELS: dict[str, dict[str, Label]] = {
    # ── pools ────────────────────────────────────────────────────────────────────────────────
    "PoolConfig": {
        "package": ("Delivered by", "The application package that installs and upgrades it; empty: its own application."),
        "url": ("Address", "Where the database or the server is: its type, host, port and name."),
        "password": ("Password", "The account's password, kept apart from the address and stored encrypted."),
        "dialect": ("Database type", "Oracle, PostgreSQL… Leave blank to read it from the address."),
        "signing_key": ("Signing key", "The private key that signs each call made in the name of the signed-in user."),
        "certificate": ("Certificate", "The certificate that goes with the signing key, when the server asks for one."),
        "verify_ssl": ("Check the server's certificate", "Turn off only for a test server with a self-signed certificate."),
        "schemas": ("Schema names", "The real schema behind each schema name the queries use."),
        "dblinks": ("Database links", "The database link behind each link name the queries use; blank reads locally."),
        "pool_size": ("Connections kept open", "How many connections stay open, ready to be used."),
        "max_overflow": ("Extra connections", "How many more connections may be opened when the server is busy."),
        "pool_pre_ping": ("Test before use", "Check that a connection still answers before using it."),
        "pool_recycle": ("Renew after (seconds)", "A connection older than this is replaced; -1 keeps it for ever."),
        "echo": ("Log every statement", "Write every statement to the server log. For a diagnosis only."),
        "jit": ("Let PostgreSQL compile queries", "PostgreSQL only. Off is faster for screens and searches; on leaves the database's own setting."),
        "max_rows": ("Rows read at most", "How many rows a screen reads from this database unless it says otherwise."),
        "arraysize": ("Rows per round trip", "Oracle only: how many rows are fetched at a time. Raise it for large tables."),
        "trim_strings": ("Trim trailing spaces", "Remove the spaces a fixed-width text column adds at the end of its values."),
        "coalesce_nulls": ("Fill empty values", "Write a space or a zero where a value is left empty, for columns that refuse empty."),
        "debug_sql": ("Log statements and values", "Write each statement with its values to the server log. For a diagnosis only."),
    },
    # ── connectors (SQL) ─────────────────────────────────────────────────────────────────────
    "SqlConnectorConfig": {
        "package": ("Delivered by", "The application package that installs and upgrades it; empty: its own application."),
        "type": ("Type", "A database connector."),
        "pool": ("Database", "The database this application's queries run on."),
        "pools": ("Other databases", "The other databases a user may switch to: same screens, another environment."),
        "licensed": ("Needs a licence", "The application is loaded only when the installation holds a valid licence key."),
        "applications": ("Serves the applications", "The licensed applications this connector serves: it is loaded when the licence covers one of them. Empty: it stands alone."),
        "licensed_with": ("Licensed with", "A licence key that covers one of these applications unlocks this one too. Empty: the key must name it."),
        "max_rows": ("Rows read at most", "How many rows a screen of this application reads unless it says otherwise."),
        "schema_defaults": ("Optional schema names", "A schema name the database need not define: it then takes the value of another one (UDO_SEC = SY)."),
        "dd_prefix": ("Column prefix length", "How many leading characters of a column name are the table's prefix; 0 for none."),
        "show_in_switcher": ("Show in the application list", "Offer this application in the list at the top of the menu."),
        "home": ("Home page", "The menu entry opened when the application is picked."),
        "home_by_role": ("Home page per role", "A different home page for the users of a role."),
        "tables": ("Tables", "The tables of this application, each with its read, change, add and delete."),
        "queries": ("Queries", "The queries that are not a table's read or save."),
        "sequences": ("Next-number queries", "The queries that give the next number of a sequence."),
        "lookups": ("List queries", "The queries that feed a dropdown list."),
    },
    "TableDef": {
        "name": ("Name", "The table's short name, used to name its queries."),
        "label": ("Label", "The name shown in the lists."),
        "description": ("Description", "What this table holds, in a sentence."),
        "get": ("Read", "The statement that reads the rows."),
        "put": ("Change", "The statement that saves a changed row."),
        "post": ("Add", "The statement that adds a row."),
        "delete": ("Delete", "The statement that deletes a row."),
        "structure": ("Structure", "Its columns and indexes, when the application owns the table."),
    },
    "TableStructure": {
        "table": ("Name in the database", "Empty: the table's own name."),
        "schema_": ("Schema", "The database schema it is in; empty: the connection's own."),
        "columns": ("Columns", "Its columns, in order."),
        "indexes": ("Indexes", "Its indexes."),
    },
    "ColumnDef": {
        "name": ("Name", "The column's name in the database."),
        "type": ("Type", "What it holds: text, whole or decimal number, date, moment, yes / no, long text."),
        "size": ("Size", "Text: the most characters it holds (255 when not said)."),
        "precision": ("Digits", "Decimal number: the digits in all."),
        "scale": ("Decimals", "Decimal number: the digits after the point."),
        "nullable": ("May be empty", "Whether a row may leave it empty; a key never is."),
        "key": ("Key", "Part of the table's primary key."),
        "default": ("Default", "The value written when a row gives none."),
        "dd": ("Dictionary item", "The item that names and formats it in the screens."),
    },
    "IndexDef": {
        "name": ("Name", "The index's name in the database."),
        "columns": ("Columns", "The columns it is made of, in order."),
        "unique": ("Unique", "No two rows may have the same values."),
    },
    "CrudSlot": {
        "sql": ("Statement", "The SQL statement; a value it takes is written :NAME."),
        "writable": ("Changes data", "Tick for a statement that adds, changes or deletes rows."),
        "params": ("Parameters", "The values the statement takes, each with its label and default."),
    },
    "ParamDef": {
        "name": ("Name", "The parameter's name, as written in the statement or the address."),
        "label": ("Label", "The label of the field where the value is typed."),
        "default": ("Default value", "The value used when none is given."),
        "help": ("Help", "What to put in it, in a sentence; shown under the field."),
        "example": ("Example", "An example value, shown with the help."),
        "choices": ("Allowed values", "The only values allowed, offered as a dropdown."),
        "required": ("Required", "A call without this value is refused before anything is sent."),
        "type": ("Date", "A date given as 2026-12-04 is sent in the API connector's date format."),
        "lookup": ("List to pick in", "A lookup of the dictionary: the value is picked in its list instead of typed."),
        "lookup_connector": ("Connector of the lookup", "The connector the lookup belongs to, when it is not this one."),
        "lookup_binds": ("What narrows the list", "A parameter of the lookup, set to another parameter here or to a value."),
    },
    "QueryDef": {
        "name": ("Name", "The query's name, unique in its application."),
        "sql": ("Statement", "The SQL statement; a value it takes is written :NAME."),
        "writable": ("Changes data", "Tick for a statement that adds, changes or deletes rows."),
        "params": ("Parameters", "The values the statement takes, each with its label and default."),
        "label": ("Label", "The name shown in the lists."),
        "description": ("Description", "What this query returns, in a sentence."),
    },
    # ── dictionary ───────────────────────────────────────────────────────────────────────────
    "DictionaryFile": {
        "default_language": ("Default language", "The language the labels are written in."),
        "entries": ("Items", "The dictionary items shared by every application."),
        "enums": ("Lists of values", "The fixed lists shared by every application."),
        "lookups": ("Lists from a table", "The lists read from a table, shared by every application."),
        "sequences": ("Next numbers", "The numbering rules shared by every application."),
        "connectors": ("Per application", "What each application adds to the shared dictionary."),
        "framework_enums": ("Framework lists", "The lists the builders themselves offer (formats, kinds of field…)."),
    },
    "DictionarySection": {
        "entries": ("Items", "The dictionary items of this application."),
        "enums": ("Lists of values", "The fixed lists of this application."),
        "lookups": ("Lists from a table", "The lists this application reads from a table."),
        "sequences": ("Next numbers", "The numbering rules of this application."),
    },
    "DictionaryEntry": {
        "label": ("Label", "The name shown above the column and the field."),
        "format": ("Format", "How the value is shown: text, number, date, yes / no…"),
        "decimals": ("Decimals", "How many decimal places the number has."),
        "rules": ("Kind of field", "What the field is: free text, a list, a yes / no box, a number given automatically…"),
        "rules_values": ("List or source", "What the kind of field uses: the list, the numbering rule, the value that means yes."),
        "false_value": ("Value for no", "What is written when the box is unticked; blank lets Liberty work it out."),
        "default": ("Default value", "The value a new record starts with."),
        "justify": ("Align when saving", "Pad the value on the left when it is saved, for codes stored right-aligned."),
        "size": ("Stored width", "How many characters the value takes when it is stored, for right-aligned codes."),
        "sensitive": ("Sensitive data", "Personal or confidential: left out of what the AI assistant is given."),
        "lookup_params": ("List parameters", "Fixed values given to the list's query, such as the code of the list to read."),
        "l": ("Translations", "The label in the other languages."),
        "help": ("Help", "A short line said under the field in a record form: what to type, what it changes."),
        "help_l": ("Help translations", "The help line in the other languages."),
        "override": _KEEP,
    },
    "EnumDef": {
        "label": ("Label", "The name of this list."),
        "values": ("Values", "Each code and what is shown in its place."),
        "override": _KEEP,
    },
    "EnumValue": {
        "value": ("Code", "The value stored in the database."),
        "label": ("Label", "What is shown in place of the code."),
        "tone": ("Colour", "Shows the value as a coloured tag; blank for plain text."),
        "l": _TRANSLATIONS,
    },
    "LookupDef": {
        "description": ("Description", "What this list holds, in a sentence."),
        "connector": ("Application", "The application whose query feeds the list; blank for the one that uses it."),
        "query": ("Query", "The query that returns the lines of the list."),
        "union": ("More sources", "Other queries whose lines are added to the list, from any database."),
        "value": ("Code column", "The column of the query that holds the stored code."),
        "label": ("Label column", "The column of the query shown in place of the code."),
        "tone": ("Colour column", "The column of the query that says each value's colour (green, red…); blank for plain text."),
        "group": ("Group", "Not used."),
        "key_columns": ("Key columns", "Other columns that tell two lines with the same code apart."),
        "return_params": ("Columns handed back", "Columns of the picked line that may fill other fields of the record."),
        "display_fields": ("Extra columns shown", "Other columns shown beside the code and the label in the dropdown."),
        "hide_value": ("Hide the code", "The code is an identifier nobody reads: the dropdown lists the label only. It is still what is saved."),
        "filter_fields": ("Columns to filter on", "The extra columns offered as quick filters at the top of the dropdown."),
        "override": _KEEP,
    },
    "LookupSource": {
        "connector": ("Application", "The application whose query is added; blank for the list's own."),
        "query": ("Query", "A query that returns the same columns as the list's own."),
    },
    "SequenceDef": {
        "description": ("Description", "What this numbering is for, in a sentence."),
        "connector": ("Application", "The application whose query gives the number; blank for the one that uses it."),
        "query": ("Query", "The query that returns the next number."),
        "dd_id": ("Dictionary item", "Number every column carrying this item automatically."),
        "params": ("Parameters", "The values the query takes; they come from the record being added."),
        "override": _KEEP,
    },
}

# The same entries in French, section by section right after the English: a reviewer reads the two side by
# side, and a field without its French fails tests/test_field_labels.py as one without its English does.
LABELS_FR: dict[str, dict[str, Label]] = {
    # ── pools ────────────────────────────────────────────────────────────────────────────────
    "PoolConfig": {
        "package": ("Livré par", "Le paquet d’application qui l’installe et le met à jour ; vide : sa propre application."),
        "url": ("Adresse", "Où se trouve la base ou le serveur : son type, son hôte, son port et son nom."),
        "password": ("Mot de passe", "Le mot de passe du compte, tenu à part de l’adresse et stocké chiffré."),
        "dialect": ("Type de base", "Oracle, PostgreSQL… Laissez vide pour le déduire de l’adresse."),
        "signing_key": ("Clé de signature", "La clé privée qui signe chaque appel fait au nom de l’utilisateur connecté."),
        "certificate": ("Certificat", "Le certificat qui accompagne la clé de signature, quand le serveur en demande un."),
        "verify_ssl": ("Vérifier le certificat du serveur", "À désactiver seulement pour un serveur de test au certificat auto-signé."),
        "schemas": ("Noms de schéma", "Le schéma réel derrière chaque nom de schéma utilisé par les requêtes."),
        "dblinks": ("Liens de base de données", "Le lien de base de données derrière chaque nom de lien des requêtes ; vide, la lecture est locale."),
        "pool_size": ("Connexions gardées ouvertes", "Combien de connexions restent ouvertes, prêtes à servir."),
        "max_overflow": ("Connexions supplémentaires", "Combien de connexions de plus peuvent s’ouvrir quand le serveur est chargé."),
        "pool_pre_ping": ("Tester avant usage", "Vérifier qu’une connexion répond encore avant de s’en servir."),
        "pool_recycle": ("Renouveler après (secondes)", "Une connexion plus ancienne est remplacée ; -1 la garde indéfiniment."),
        "echo": ("Journaliser chaque instruction", "Écrire chaque instruction dans le journal du serveur. Pour un diagnostic seulement."),
        "jit": ("Laisser PostgreSQL compiler", "PostgreSQL seulement. Désactivé, écrans et recherches sont plus rapides ; activé, le réglage de la base s’applique."),
        "max_rows": ("Lignes lues au plus", "Combien de lignes un écran lit dans cette base, sauf s’il en décide autrement."),
        "arraysize": ("Lignes par aller-retour", "Oracle seulement : combien de lignes sont lues à la fois. À augmenter pour les grandes tables."),
        "trim_strings": ("Supprimer les espaces de fin", "Retirer les espaces qu’une colonne texte de largeur fixe ajoute à la fin de ses valeurs."),
        "coalesce_nulls": ("Remplir les valeurs vides", "Écrire un espace ou un zéro à la place d’une valeur vide, pour les colonnes qui refusent le vide."),
        "debug_sql": ("Journaliser avec les valeurs", "Écrire chaque instruction avec ses valeurs dans le journal du serveur. Pour un diagnostic seulement."),
    },
    # ── connectors (SQL) ─────────────────────────────────────────────────────────────────────
    "SqlConnectorConfig": {
        "package": ("Livré par", "Le paquet d’application qui l’installe et le met à jour ; vide : sa propre application."),
        "type": ("Type", "Un connecteur de base de données."),
        "pool": ("Base de données", "La base sur laquelle s’exécutent les requêtes de cette application."),
        "pools": ("Autres bases de données", "Les autres bases vers lesquelles un utilisateur peut basculer : mêmes écrans, autre environnement."),
        "licensed": ("Exige une licence","L’application n’est chargée que si l’installation détient une clé de licence valide."),
        "applications": ("Applications servies", "Les applications sous licence que sert ce connecteur : chargé si la licence couvre l’une d’elles. Vide : autonome."),
        "licensed_with": ("Sous licence avec", "Une clé qui couvre l’une de ces applications débloque aussi celle-ci. Vide : la clé doit la nommer."),
        "max_rows": ("Lignes lues au plus", "Combien de lignes un écran de cette application lit, sauf s’il en décide autrement."),
        "schema_defaults": ("Noms de schéma facultatifs", "Un nom de schéma que la base peut ne pas définir : il prend alors la valeur d’un autre (UDO_SEC = SY)."),
        "dd_prefix": ("Longueur du préfixe de colonne", "Combien de caractères en tête d’un nom de colonne forment le préfixe de la table ; 0 pour aucun."),
        "show_in_switcher": ("Afficher dans le sélecteur", "Proposer cette application dans la liste en haut du menu."),
        "home": ("Page d’accueil", "L’entrée de menu ouverte quand l’application est choisie."),
        "home_by_role": ("Page d’accueil par rôle", "Une autre page d’accueil pour les utilisateurs d’un rôle."),
        "tables": ("Tables", "Les tables de cette application, chacune avec sa lecture, sa modification, son ajout et sa suppression."),
        "queries": ("Requêtes", "Les requêtes qui ne sont ni la lecture ni l’enregistrement d’une table."),
        "sequences": ("Requêtes de numérotation", "Les requêtes qui donnent le numéro suivant d’une séquence."),
        "lookups": ("Requêtes de liste", "Les requêtes qui alimentent une liste déroulante."),
    },
    "TableDef": {
        "name": ("Nom", "Le nom court de la table, qui sert à nommer ses requêtes."),
        "label": ("Libellé", "Le nom affiché dans les listes."),
        "description": ("Description", "Ce que contient cette table, en une phrase."),
        "get": ("Lecture", "L’instruction qui lit les lignes."),
        "put": ("Modification", "L’instruction qui enregistre une ligne modifiée."),
        "post": ("Ajout", "L’instruction qui ajoute une ligne."),
        "delete": ("Suppression", "L’instruction qui supprime une ligne."),
        "structure": ("Structure", "Ses colonnes et ses index, quand l’application possède la table."),
    },
    "TableStructure": {
        "table": ("Nom dans la base", "Vide : le nom de la table elle-même."),
        "schema_": ("Schéma", "Le schéma de la base où elle se trouve ; vide : celui de la connexion."),
        "columns": ("Colonnes", "Ses colonnes, dans l’ordre."),
        "indexes": ("Index", "Ses index."),
    },
    "ColumnDef": {
        "name": ("Nom", "Le nom de la colonne dans la base."),
        "type": ("Type", "Ce qu’elle contient : texte, nombre entier ou décimal, date, date et heure, oui / non, texte long."),
        "size": ("Taille", "Texte : le nombre maximal de caractères (255 si rien n’est précisé)."),
        "precision": ("Chiffres", "Nombre décimal : le nombre total de chiffres."),
        "scale": ("Décimales", "Nombre décimal : les chiffres après la virgule."),
        "nullable": ("Peut être vide", "Si une ligne peut la laisser vide ; une clé ne l’est jamais."),
        "key": ("Clé", "Fait partie de la clé primaire de la table."),
        "default": ("Valeur par défaut", "La valeur écrite quand une ligne n’en donne pas."),
        "dd": ("Élément du dictionnaire", "L’élément qui la nomme et la met en forme dans les écrans."),
    },
    "IndexDef": {
        "name": ("Nom", "Le nom de l’index dans la base."),
        "columns": ("Colonnes", "Les colonnes qui le composent, dans l’ordre."),
        "unique": ("Unique", "Deux lignes ne peuvent pas avoir les mêmes valeurs."),
    },
    "CrudSlot": {
        "sql": ("Instruction", "L’instruction SQL ; une valeur qu’elle reçoit s’écrit :NAME."),
        "writable": ("Modifie les données", "À cocher pour une instruction qui ajoute, modifie ou supprime des lignes."),
        "params": ("Paramètres", "Les valeurs que reçoit l’instruction, chacune avec son libellé et sa valeur par défaut."),
    },
    "ParamDef": {
        "name": ("Nom", "Le nom du paramètre, tel qu’il est écrit dans l’instruction ou l’adresse."),
        "label": ("Libellé", "Le libellé du champ où la valeur est saisie."),
        "default": ("Valeur par défaut", "La valeur utilisée quand aucune n’est donnée."),
        "help": ("Aide", "Ce qu’il faut y mettre, en une phrase ; affichée sous le champ."),
        "example": ("Exemple", "Une valeur d’exemple, affichée avec l’aide."),
        "choices": ("Valeurs permises", "Les seules valeurs permises, proposées dans une liste déroulante."),
        "required": ("Obligatoire", "Un appel sans cette valeur est refusé avant tout envoi."),
        "type": ("Date", "Une date donnée sous la forme 2026-12-04 est envoyée au format de date du connecteur API."),
        "lookup": ("Liste où choisir", "Une liste du dictionnaire : la valeur y est choisie au lieu d’être saisie."),
        "lookup_connector": ("Connecteur de la liste", "Le connecteur auquel appartient la liste, quand ce n’est pas celui-ci."),
        "lookup_binds": ("Ce qui restreint la liste", "Un paramètre de la liste, lié à un autre paramètre d’ici ou à une valeur."),
    },
    "QueryDef": {
        "name": ("Nom", "Le nom de la requête, unique dans son application."),
        "sql": ("Instruction", "L’instruction SQL ; une valeur qu’elle reçoit s’écrit :NAME."),
        "writable": ("Modifie les données", "À cocher pour une instruction qui ajoute, modifie ou supprime des lignes."),
        "params": ("Paramètres", "Les valeurs que reçoit l’instruction, chacune avec son libellé et sa valeur par défaut."),
        "label": ("Libellé", "Le nom affiché dans les listes."),
        "description": ("Description", "Ce que renvoie cette requête, en une phrase."),
    },
    # ── dictionary ───────────────────────────────────────────────────────────────────────────
    "DictionaryFile": {
        "default_language": ("Langue par défaut", "La langue dans laquelle les libellés sont écrits."),
        "entries": ("Éléments", "Les éléments du dictionnaire partagés par toutes les applications."),
        "enums": ("Listes de valeurs", "Les listes fixes partagées par toutes les applications."),
        "lookups": ("Listes lues dans une table", "Les listes lues dans une table, partagées par toutes les applications."),
        "sequences": ("Séquences", "Les règles de numérotation partagées par toutes les applications."),
        "connectors": ("Par application", "Ce que chaque application ajoute au dictionnaire partagé."),
        "framework_enums": ("Listes du framework", "Les listes que proposent les éditeurs eux-mêmes (formats, types de champ…)."),
    },
    "DictionarySection": {
        "entries": ("Éléments", "Les éléments du dictionnaire de cette application."),
        "enums": ("Listes de valeurs", "Les listes fixes de cette application."),
        "lookups": ("Listes lues dans une table", "Les listes que cette application lit dans une table."),
        "sequences": ("Séquences", "Les règles de numérotation de cette application."),
    },
    "DictionaryEntry": {
        "label": ("Libellé", "Le nom affiché au-dessus de la colonne et du champ."),
        "format": ("Format", "Comment la valeur est affichée : texte, nombre, date, oui / non…"),
        "decimals": ("Décimales", "Le nombre de décimales du nombre."),
        "rules": ("Type de champ", "Ce qu’est le champ : texte libre, liste, case oui / non, numéro attribué automatiquement…"),
        "rules_values": ("Liste ou source", "Ce qu’utilise le type de champ : la liste, la règle de numérotation, la valeur qui vaut oui."),
        "false_value": ("Valeur pour non", "Ce qui est écrit quand la case est décochée ; vide, Liberty la déduit."),
        "default": ("Valeur par défaut", "La valeur avec laquelle démarre un nouvel enregistrement."),
        "justify": ("Cadrer à l’enregistrement", "Compléter la valeur à gauche quand elle est enregistrée, pour les codes stockés cadrés à droite."),
        "size": ("Largeur stockée", "Combien de caractères occupe la valeur stockée, pour les codes cadrés à droite."),
        "sensitive": ("Donnée sensible", "Personnelle ou confidentielle : exclue de ce qui est transmis à l’assistant IA."),
        "lookup_params": ("Paramètres de la liste", "Des valeurs fixes passées à la requête de la liste, comme le code de la liste à lire."),
        "l": ("Traductions", "Le libellé dans les autres langues."),
        "help": ("Aide", "Une ligne courte affichée sous le champ dans un formulaire : quoi saisir, ce que cela change."),
        "help_l": ("Traductions de l’aide", "La ligne d’aide dans les autres langues."),
        "override": _KEEP_FR,
    },
    "EnumDef": {
        "label": ("Libellé", "Le nom de cette liste."),
        "values": ("Valeurs", "Chaque code et ce qui s’affiche à sa place."),
        "override": _KEEP_FR,
    },
    "EnumValue": {
        "value": ("Code", "La valeur stockée dans la base."),
        "label": ("Libellé", "Ce qui s’affiche à la place du code."),
        "tone": ("Couleur", "Affiche la valeur en étiquette colorée ; vide pour du texte simple."),
        "l": _TRANSLATIONS_FR,
    },
    "LookupDef": {
        "description": ("Description", "Ce que contient cette liste, en une phrase."),
        "connector": ("Application", "L’application dont la requête alimente la liste ; vide pour celle qui l’utilise."),
        "query": ("Requête", "La requête qui renvoie les lignes de la liste."),
        "union": ("Autres sources", "D’autres requêtes dont les lignes s’ajoutent à la liste, depuis n’importe quelle base."),
        "value": ("Colonne du code", "La colonne de la requête qui contient le code stocké."),
        "label": ("Colonne du libellé", "La colonne de la requête affichée à la place du code."),
        "tone": ("Colonne de la couleur", "La colonne de la requête qui donne la couleur de chaque valeur (vert, rouge…) ; vide pour du texte simple."),
        "group": ("Groupe", "Non utilisé."),
        "key_columns": ("Colonnes clés", "D’autres colonnes qui distinguent deux lignes de même code."),
        "return_params": ("Colonnes renvoyées", "Des colonnes de la ligne choisie qui peuvent remplir d’autres champs de l’enregistrement."),
        "display_fields": ("Colonnes affichées en plus", "D’autres colonnes affichées à côté du code et du libellé dans la liste déroulante."),
        "hide_value": ("Masquer le code", "Le code est un identifiant que personne ne lit : la liste n’affiche que le libellé, mais c’est le code qui est enregistré."),
        "filter_fields": ("Colonnes de filtre", "Les colonnes proposées comme filtres rapides en haut de la liste déroulante."),
        "override": _KEEP_FR,
    },
    "LookupSource": {
        "connector": ("Application", "L’application dont la requête est ajoutée ; vide pour celle de la liste."),
        "query": ("Requête", "Une requête qui renvoie les mêmes colonnes que celle de la liste."),
    },
    "SequenceDef": {
        "description": ("Description", "À quoi sert cette numérotation, en une phrase."),
        "connector": ("Application", "L’application dont la requête donne le numéro ; vide pour celle qui l’utilise."),
        "query": ("Requête", "La requête qui renvoie le numéro suivant."),
        "dd_id": ("Élément du dictionnaire", "Numéroter automatiquement chaque colonne qui porte cet élément."),
        "params": ("Paramètres", "Les valeurs que reçoit la requête ; elles viennent de l’enregistrement ajouté."),
        "override": _KEEP_FR,
    },
}

# ── menus ────────────────────────────────────────────────────────────────────────────────────
LABELS.update({
    "MenusFile": {
        "menus": ("Menus", "The menu of each application."),
    },
    "AppMenu": {
        "label": ("Application name", "The name shown for the application; blank shows its technical name."),
        "l": ("Name in other languages", "The application's name per language."),
        "order": ("Order", "Where the application sits in the list of applications; lower first."),
        "group": ("Group", "The heading the application sits under in the list of applications."),
        "group_l": ("Group in other languages", "The heading per language."),
        "items": ("Entries", "The folders and the entries of the menu."),
    },
    "MenuItem": {
        "applications": ("Shown for the applications", "Shown only when the licence offers one of these applications."),
        "id": ("Id", "A short name for this entry, unique in its application."),
        "parent": ("Folder", "The folder this entry sits in; blank for the top of the menu."),
        "label": ("Label", "The name shown in the menu."),
        "l": _TRANSLATIONS,
        "icon": ("Icon", "The small picture shown before the label."),
        "type": ("What it opens", "A screen, a dashboard, a job, a page, a link… Blank makes a folder."),
        "connector": ("Application", "The application that holds what is opened; blank for this one."),
        "target": ("Opens", "The screen, dashboard, job, page or address this entry opens."),
        "params": ("Fixed values", "Values given to what is opened, such as a filter already filled in."),
        "screens": ("Screens the page works through", "For a page: the screens it reads and saves through; the entry gives their access too."),
        "period": ("Opens on", "For a page with a period: the period it opens on for a user who has not picked one yet."),
        "roles": ("Only for the roles", "Show the entry to these roles only; blank shows it to whoever may open it."),
        "override": _KEEP,
    },
})

LABELS_FR.update({
    "MenusFile": {
        "menus": ("Menus", "Le menu de chaque application."),
    },
    "AppMenu": {
        "label": ("Nom de l’application", "Le nom affiché pour l’application ; vide, son nom technique s’affiche."),
        "l": ("Nom dans les autres langues", "Le nom de l’application, par langue."),
        "order": ("Ordre", "La place de l’application dans la liste des applications ; la plus petite valeur d’abord."),
        "group": ("Groupe", "Le titre sous lequel l’application se range dans la liste des applications."),
        "group_l": ("Groupe dans les autres langues", "Le titre, par langue."),
        "items": ("Entrées", "Les dossiers et les entrées du menu."),
    },
    "MenuItem": {
        "applications": ("Affichée pour les applications", "Affichée seulement quand la licence couvre l’une de ces applications."),
        "id": ("Id", "Un nom court pour cette entrée, unique dans son application."),
        "parent": ("Dossier", "Le dossier où se trouve cette entrée ; vide pour le haut du menu."),
        "label": ("Libellé", "Le nom affiché dans le menu."),
        "l": _TRANSLATIONS_FR,
        "icon": ("Icône", "La petite image affichée avant le libellé."),
        "type": ("Ce qu’elle ouvre", "Un écran, un tableau de bord, une tâche, une page, un lien… Vide, c’est un dossier."),
        "connector": ("Application", "L’application qui contient ce qui est ouvert ; vide pour celle-ci."),
        "target": ("Ouvre", "L’écran, le tableau de bord, la tâche, la page ou l’adresse que cette entrée ouvre."),
        "params": ("Valeurs fixes", "Des valeurs passées à ce qui est ouvert, comme un filtre déjà rempli."),
        "screens": ("Écrans utilisés par la page", "Pour une page : les écrans par lesquels elle lit et enregistre ; l’entrée en donne aussi l’accès."),
        "period": ("Ouvre sur", "Pour une page avec une période : celle sur laquelle elle s’ouvre tant que l’utilisateur n’en a pas choisi."),
        "roles": ("Seulement pour les rôles", "N’afficher l’entrée qu’à ces rôles ; vide, elle s’affiche à qui peut l’ouvrir."),
        "override": _KEEP_FR,
    },
})

# ── screens ──────────────────────────────────────────────────────────────────────────────────
LABELS.update({
    "ScreensFile": {
        "screens": ("Screens", "The screens of each application."),
    },
    "ScreenFacets": {
        "column": ("Column filtered", "The column the ticked values filter."),
        "query": ("Groups and counts", "The query or endpoint that gives the groups, their values and the counts."),
        "connector": ("Application of the query", "The application that holds that query; blank for the screen's own."),
    },
    "Screen": {
        "id": ("Id", "A short name for this screen, unique in its application."),
        "label": ("Label", "The short name shown in the menu and on the tab."),
        "description": ("Description", "The longer title shown at the top of the page."),
        "l": ("Label translations", "The label in the other languages."),
        "description_l": ("Description translations", "The description in the other languages."),
        "connector": ("Application of the data", "The application that holds the queries; blank for this screen's own."),
        "facets": ("Counted groups", "Chips above the list: the values of one column in groups, each with its count, which filter the list."),
        "view_from": ("Default view from", "The application's function giving the grid its default view, as the application is set up."),
        "rights_from": ("Rights from", "The application's function telling the user's rights there; what asks a right is offered only when granted."),
        "add_right": ("Right to add", "The application's right needed to add a record here; blank for none."),
        "edit_right": ("Right to change", "The application's right needed to change a record here; blank for none."),
        "delete_right": ("Right to delete", "The application's right needed to delete a record here; blank for none."),
        "side": ("List beside the rows", "The values of one column in groups beside the rows, each with its count; a click filters."),
        "selection_actions": ("Actions on several rows", "Buttons shown once rows are ticked; each runs once on the ticked rows it applies to."),
        "top_bar": ("Choices at the top", "The parameters and filter columns shown on the line of the period, above the filter panel."),
        "period_columns": ("Period at the top", "The date columns the screen's period applies to, shown as one picker above the filters."),
        "read_query": ("Read", "The query that returns the rows shown."),
        "update_query": ("Save a change", "The query that saves a changed record."),
        "insert_query": ("Add", "The query that adds a record."),
        "delete_query": ("Delete", "The query that deletes a record."),
        "save_connector": ("Save through", "The application whose services save the record, when it is not the one that reads it."),
        "columns": ("Columns", "The columns of the screen: label, format, filter, what may be typed."),
        "column_groups": ("Related tables", "Tables holding one row per record, changed on this screen and saved with it."),
        "auto_load": ("Load on opening", "Read the rows as soon as the screen opens, without a click on Run."),
        "audit_table": ("History table", "Keep a copy of every change in this table, with who and when; blank keeps none."),
        "change_tracked": ("Track changes", "Record every change in a change package, to review it and send it to another environment."),
        "change_entity": ("Tracked as", "The name the changes of this screen are grouped under in a change package."),
        "post_apply": ("Steps after a transfer", "What must run on the other environment once this screen's changes are applied."),
        "max_rows": ("Rows read at most", "How many rows this screen reads; blank uses the application's limit."),
        "refresh_seconds": ("Read again every (seconds)", "Read the list again on its own while it is shown; blank reads it on demand."),
        "page_size": ("Rows per page", "How many rows a page of the grid shows; blank uses the installation's setting."),
        "key_columns": ("Key columns", "The columns that identify one record; blank uses the columns marked as key."),
        "editable": ("Edit in the grid", "Let the user change values directly in the grid."),
        "editable_when": ("Editable only when", "A record may be changed or deleted only while these conditions hold."),
        "uploadable": ("Import from a file", "Show the button that imports an Excel or CSV file."),
        "read_only": ("Read only", "Nothing can be added, changed or deleted from this screen."),
        "disable_add": ("No new record", "Existing records may be changed, none may be added."),
        "initial_group_by": ("Grouped by", "The columns the grid is grouped by when it opens."),
        "views": ("Saved layouts", "Layouts of the grid offered to every user: columns shown, order, grouping."),
        "views_switch": ("Layouts as a switch", "The saved layouts offered as buttons above the grid, one click each."),
        "summary": ("Summary view", "A view that counts the rows per group and opens a group on demand."),
        "value_diff": ("Before / after view", "Show, for a row holding a recorded change, each value before and after."),
        "treeview": ("Tree view", "Show the rows as a tree, each under its parent."),
        "rows": ("Rows view", "Show the rows as a grouped list with icon buttons, as the nomaflow jobs page does."),
        "reader": ("Reader view", "Read the rows as cards and the picked one as a page: chips with counts, a grouped list, its texts under their headings."),
        "editor": ("Editor view", "Edit the records beside their list: cards on the left, the picked record's form on the right."),
        "single_record": ("One record", "The screen holds one record, a setting: it opens on its form, saved in place, without a list."),
        "chart_id": ("Chart", "The saved chart the Chart view opens with."),
        "export": ("Export to workbooks", "Export one Excel file per group and one sheet per sub-group."),
        "dialog": ("Record form", "The form that opens to add or change a record."),
        "actions": ("Buttons", "The buttons above the grid and what each one does."),
        "row_menu": ("Row menu", "The entries of the menu opened on a row and what each one does."),
        "on_insert": ("After adding", "What runs once a record has been added."),
        "on_update": ("After a change", "What runs once a record has been changed."),
        "on_delete": ("After deleting", "What runs once a record has been deleted."),
        "on_duplicate": ("After duplicating", "What runs once a record has been duplicated, in place of After adding."),
        "row_click_screen": ("A click opens the form of", "Another screen whose form opens when a row is clicked."),
        "row_click_connector": ("In the application", "The application of that screen; blank for this one."),
        "row_click_binds": ("Values handed over", "Which columns of the clicked row find the record in the other screen."),
        "row_click_route": ("A click opens the page", "A page of the application opened when a row is clicked."),
        "row_click_route_when": ("The page only when", "The rows the page is for; any other row opens its record here."),
        "override": _KEEP,
    },
    "ColumnHint": {
        "name": ("Column", "The column of the query these settings are for."),
        "dd": ("Dictionary item", "The dictionary item that gives this column its label, format and list."),
        "key": ("Key", "This column identifies the record, alone or with the other key columns."),
        "label": ("Label", "The name shown above the column and the field; blank uses the dictionary's."),
        "help": ("Help", "A short line said under the field in the record form; blank uses the dictionary's."),
        "help_l": ("Help translations", "The help line in the other languages."),
        "hidden": ("Hidden", "Not shown at first, in the grid and the record form; the grid's Columns menu can show it."),
        "form_only": ("In the form only", "Shown in the record form, not in the grid at first; the Columns menu can show it."),
        "format": ("Format", "How the value is shown: text, number, date, yes / no… Blank uses the dictionary's."),
        "align": ("Alignment", "Left, right or centred; blank follows the kind of value."),
        "width": ("Width", "The column's width in pixels; blank fits the content."),
        "wrap": ("Wrap long text", "Show a long text over several lines instead of cutting it."),
        "sub": ("Said under it", "Another column of the row shown under the value, smaller (a label's help)."),
        "tone_from": ("Colour from", "A column of the row that gives the value its colour: shown as a coloured tag."),
        "tags": ("Several values as tags", "The value holds several, separated by commas: each shown as a tag."),
        "params_of": ("Parameters of the service in", "The column naming a service: its parameters become the fields of this one."),
        "card": ("On a phone", "Where the column goes on a card: in the heading, always shown, or never."),
        "drill": ("Link that runs", "Show the value as a link that runs this row-menu entry."),
        "colspan": ("Width in the form", "How many columns of the record form the field takes; blank is one."),
        "filter": ("Filter", "Offer this column in the filters above the grid."),
        "filter_place": ("Filter", "Whether the reader filters on this column, and where: in the advanced filters, or at the top where it is always in sight."),
        "filter_period": ("Period shown at first", "For a date filter: the period the screen opens on."),
        "filter_from": ("Narrowed by", "Other filters whose value narrows the choices of this one."),
        "visible_when": ("Shown only when", "Show the column only while a filter has a given value."),
        "rules": ("Kind of field", "What the field is: free text, a list, a yes / no box… Blank uses the dictionary's."),
        "rules_values": ("List or source", "What the kind of field uses: the list, the numbering rule, the value that means yes."),
        "rules_when": ("Another kind when", "Make the field another kind while another column has a given value."),
        "required": ("Required", "The record cannot be saved while this field is empty."),
        "required_when": ("Required only when", "Required only while these conditions hold in the form."),
        "disabled": ("Read only", "The value is shown and cannot be changed."),
        "disabled_when": ("Read only when", "Read only while these conditions hold in the form."),
        "disable_on_add": ("Read only when adding", "Cannot be typed in a new record; it can be changed afterwards."),
        "disable_on_edit": ("Read only when changing", "Typed when the record is added; cannot be changed afterwards."),
        "justify": ("Align when saving", "Pad the value on the left when it is saved; blank does as the dictionary says."),
        "justify_from": ("Align as the item in", "The column naming the dictionary item whose alignment and width this value follows."),
        "default": ("Default value", "The value a new record starts with."),
        "default_when": ("Forced value when", "Set and lock the value while another column has a given value."),
        "write_when": ("Saved only when", "Save this column only while the condition holds; otherwise it is saved empty."),
        "hide_label": ("Code only", "For a list: show the code alone in the grid, without its description."),
        "multiple": ("Several codes", "The column holds several codes in one value: one tag each in the grid, several ticked in the form."),
        "separator": ("Separator", "What separates the codes in the value (a comma by default)."),
        "checklist": ("As cards to tick", "In the record form, the choices as cards to tick, grouped, each with a hint."),
        "checklist_group": ("Cards grouped by", "A column of the lookup's rows heading the groups of cards."),
        "checklist_hint": ("Card hint", "A column of the lookup's rows shown under each card's label."),
        "insert_names": ("Names to insert", "A lookup whose names are offered beside the text, inserted in braces where the cursor is: {doc}."),
        "show": ("Shown as", "For a list: one grid column with the label, the code or both; blank keeps the two columns."),
        "lookup_param_binds": ("Values given to the list", "Values of the record that narrow the list, such as the application of the row."),
        "return_binds": ("Fills other fields", "When a line is picked, fill other fields of the record from it."),
        "sensitive": ("Sensitive data", "Left out of what the AI assistant is given; blank does as the dictionary says."),
        "group": ("Related table", "The related table this column is saved to; blank for the screen's own table."),
    },
})

LABELS_FR.update({
    "ScreensFile": {
        "screens": ("Écrans", "Les écrans de chaque application."),
    },
    "ScreenFacets": {
        "column": ("Colonne filtrée", "La colonne que filtrent les valeurs cochées."),
        "query": ("Groupes et décomptes", "La requête ou le point d’accès qui donne les groupes, leurs valeurs et les décomptes."),
        "connector": ("Application de la requête", "L’application qui contient cette requête ; vide pour celle de l’écran."),
    },
    "Screen": {
        "id": ("Id", "Un nom court pour cet écran, unique dans son application."),
        "label": ("Libellé", "Le nom court affiché dans le menu et sur l’onglet."),
        "description": ("Description", "Le titre plus long affiché en haut de la page."),
        "l": ("Traductions du libellé", "Le libellé dans les autres langues."),
        "description_l": ("Traductions de la description", "La description dans les autres langues."),
        "connector": ("Application des données", "L’application qui contient les requêtes ; vide pour celle de cet écran."),
        "facets": ("Groupes comptés", "Des pastilles au-dessus de la liste : les valeurs d’une colonne en groupes, chacun avec son compte, qui filtrent la liste."),
        "view_from": ("Vue par défaut depuis", "La fonction de l’application qui donne à la grille sa vue par défaut, comme l’application est paramétrée."),
        "rights_from": ("Droits depuis", "La fonction de l’application qui donne les droits de l’utilisateur ; ce qui exige un droit n’est proposé que s’il est accordé."),
        "add_right": ("Droit d’ajouter", "Le droit de l’application requis pour ajouter un enregistrement ici ; vide pour aucun."),
        "edit_right": ("Droit de modifier", "Le droit de l’application requis pour modifier un enregistrement ici ; vide pour aucun."),
        "delete_right": ("Droit de supprimer", "Le droit de l’application requis pour supprimer un enregistrement ici ; vide pour aucun."),
        "side": ("Liste à côté des lignes", "Les valeurs d’une colonne en groupes à côté des lignes, chacun avec son compte ; un clic filtre."),
        "selection_actions": ("Actions sur plusieurs lignes", "Des boutons affichés dès que des lignes sont cochées ; chacun s’exécute une fois sur les lignes cochées concernées."),
        "top_bar": ("Choix en haut", "Les paramètres et les colonnes de filtre affichés sur la ligne de la période, au-dessus du panneau de filtres."),
        "period_columns": ("Période en haut", "Les colonnes de date auxquelles s’applique la période de l’écran, en un sélecteur au-dessus des filtres."),
        "read_query": ("Lecture", "La requête qui renvoie les lignes affichées."),
        "update_query": ("Mise à jour", "La requête qui enregistre les modifications d’un enregistrement."),
        "insert_query": ("Ajout", "La requête qui ajoute un enregistrement."),
        "delete_query": ("Suppression", "La requête qui supprime un enregistrement."),
        "save_connector": ("Enregistre par", "L’application dont les points d’accès enregistrent les données, quand ce n’est pas celle qui les lit."),
        "columns": ("Colonnes", "Les colonnes de l’écran : libellé, format, filtre, ce qui peut être saisi."),
        "column_groups": ("Tables liées", "Des tables à une ligne par enregistrement, modifiées dans cet écran et enregistrées avec lui."),
        "auto_load": ("Charger à l’ouverture", "Lire les lignes dès l’ouverture de l’écran, sans cliquer sur Exécuter."),
        "audit_table": ("Table d’historique", "Garder une copie de chaque changement dans cette table, avec qui et quand ; vide, rien n’est gardé."),
        "change_tracked": ("Suivre les changements", "Consigner chaque changement dans un paquet de modifications, pour le relire et l’envoyer vers un autre environnement."),
        "change_entity": ("Suivi sous le nom", "Le nom sous lequel les changements de cet écran sont regroupés dans un paquet de modifications."),
        "post_apply": ("Étapes après un transfert", "Ce qui doit s’exécuter sur l’autre environnement une fois les changements de cet écran appliqués."),
        "max_rows": ("Lignes lues au plus", "Combien de lignes cet écran lit ; vide, la limite de l’application s’applique."),
        "refresh_seconds": ("Relire toutes les (secondes)", "Relire la liste d’elle-même tant qu’elle est affichée ; vide, elle n’est lue qu’à la demande."),
        "page_size": ("Lignes par page", "Combien de lignes une page de la grille affiche ; vide, le réglage de l’installation s’applique."),
        "key_columns": ("Colonnes clés", "Les colonnes qui identifient un enregistrement ; vide, celles marquées comme clé."),
        "editable": ("Modifier dans la grille", "Permettre de changer les valeurs directement dans la grille."),
        "editable_when": ("Modifiable seulement si", "Un enregistrement ne peut être modifié ou supprimé que tant que ces conditions sont remplies."),
        "uploadable": ("Importer un fichier", "Afficher le bouton qui importe un fichier Excel ou CSV."),
        "read_only": ("Lecture seule", "Rien ne peut être ajouté, modifié ni supprimé depuis cet écran."),
        "disable_add": ("Pas de nouvel enregistrement", "Les enregistrements existants peuvent être modifiés, aucun ne peut être ajouté."),
        "initial_group_by": ("Regroupé par", "Les colonnes selon lesquelles la grille est regroupée à l’ouverture."),
        "views": ("Vues enregistrées", "Des vues de la grille proposées à tous les utilisateurs : colonnes affichées, ordre, regroupement."),
        "views_switch": ("Vues en boutons", "Les vues enregistrées proposées en boutons au-dessus de la grille, un clic chacune."),
        "summary": ("Vue Résumé", "Une vue qui compte les lignes par groupe et ouvre un groupe à la demande."),
        "value_diff": ("Vue avant / après", "Afficher, pour une ligne qui porte un changement enregistré, chaque valeur avant et après."),
        "treeview": ("Vue Arbre", "Afficher les lignes en arbre, chacune sous son parent."),
        "rows": ("Vue Liste", "Afficher les lignes en liste groupée avec des boutons à icône, comme la page des tâches nomaflow."),
        "reader": ("Vue Lecture", "Lire les lignes en cartes et celle choisie comme une page : pastilles avec compte, liste groupée, textes sous leurs titres."),
        "editor": ("Vue Édition", "Modifier les enregistrements à côté de leur liste : les cartes à gauche, le formulaire de celui choisi à droite."),
        "single_record": ("Un seul enregistrement", "L’écran contient un seul enregistrement, un réglage : il s’ouvre sur son formulaire, enregistré sur place, sans liste."),
        "chart_id": ("Graphique", "Le graphique enregistré avec lequel s’ouvre la vue Graphique."),
        "export": ("Export en classeurs", "Exporter un fichier Excel par groupe et une feuille par sous-groupe."),
        "dialog": ("Formulaire", "Le formulaire qui s’ouvre pour ajouter ou modifier un enregistrement."),
        "actions": ("Boutons", "Les boutons au-dessus de la grille et ce que fait chacun."),
        "row_menu": ("Menu de ligne", "Les entrées du menu ouvert sur une ligne et ce que fait chacune."),
        "on_insert": ("Après un ajout", "Ce qui s’exécute une fois un enregistrement ajouté."),
        "on_update": ("Après une modification", "Ce qui s’exécute une fois un enregistrement modifié."),
        "on_delete": ("Après une suppression", "Ce qui s’exécute une fois un enregistrement supprimé."),
        "on_duplicate": ("Après une duplication", "Ce qui s’exécute une fois un enregistrement dupliqué, à la place de Après un ajout."),
        "row_click_screen": ("Un clic ouvre le formulaire de", "Un autre écran dont le formulaire s’ouvre au clic sur une ligne."),
        "row_click_connector": ("Dans l’application", "L’application de cet écran ; vide pour celle-ci."),
        "row_click_binds": ("Valeurs transmises", "Les colonnes de la ligne cliquée qui retrouvent l’enregistrement dans l’autre écran."),
        "row_click_route": ("Un clic ouvre la page", "Une page de l’application ouverte au clic sur une ligne."),
        "row_click_route_when": ("La page seulement si", "Les lignes concernées par la page ; toute autre ligne ouvre son enregistrement ici."),
        "override": _KEEP_FR,
    },
    "ColumnHint": {
        "name": ("Colonne", "La colonne de la requête que concernent ces réglages."),
        "dd": ("Élément du dictionnaire", "L’élément du dictionnaire qui donne à cette colonne son libellé, son format et sa liste."),
        "key": ("Clé", "Cette colonne identifie l’enregistrement, seule ou avec les autres colonnes clés."),
        "label": ("Libellé", "Le nom affiché au-dessus de la colonne et du champ ; vide, celui du dictionnaire."),
        "help": ("Aide", "Une ligne courte affichée sous le champ dans le formulaire ; vide, celle du dictionnaire."),
        "help_l": ("Traductions de l’aide", "La ligne d’aide dans les autres langues."),
        "hidden": ("Masquée", "Non affichée au départ, dans la grille et la fiche ; le menu Colonnes peut l’afficher."),
        "form_only": ("Dans la fiche seulement", "Affichée dans la fiche, pas dans la grille au départ ; le menu Colonnes peut l’afficher."),
        "format": ("Format", "Comment la valeur est affichée : texte, nombre, date, oui / non… Vide, celui du dictionnaire."),
        "align": ("Alignement", "À gauche, à droite ou centré ; vide, selon le type de valeur."),
        "width": ("Largeur", "La largeur de la colonne en pixels ; vide, elle s’ajuste au contenu."),
        "wrap": ("Retour à la ligne", "Afficher un texte long sur plusieurs lignes au lieu de le couper."),
        "sub": ("Affiché dessous", "Une autre colonne de la ligne affichée sous la valeur, en plus petit (l’aide d’un libellé)."),
        "tone_from": ("Couleur depuis", "Une colonne de la ligne qui donne sa couleur à la valeur, affichée en étiquette colorée."),
        "tags": ("Plusieurs valeurs en étiquettes", "La valeur en contient plusieurs, séparées par des virgules : chacune affichée en étiquette."),
        "params_of": ("Paramètres du service dans", "La colonne qui nomme un service : ses paramètres deviennent les champs de celle-ci."),
        "card": ("Sur un téléphone", "La place de la colonne sur une carte : dans le titre, toujours affichée, ou jamais."),
        "drill": ("Lien qui exécute", "Afficher la valeur comme un lien qui exécute cette entrée du menu de ligne."),
        "colspan": ("Largeur dans le formulaire", "Combien de colonnes du formulaire le champ occupe ; vide, une seule."),
        "filter": ("Filtre", "Proposer cette colonne dans les filtres au-dessus de la grille."),
        "filter_place": ("Filtre", "Si l’utilisateur filtre sur cette colonne, et où : dans les filtres avancés, ou en haut, toujours en vue."),
        "filter_period": ("Période affichée au départ", "Pour un filtre de date : la période sur laquelle l’écran s’ouvre."),
        "filter_from": ("Restreint par", "D’autres filtres dont la valeur restreint les choix de celui-ci."),
        "visible_when": ("Affichée seulement si", "Afficher la colonne seulement quand un filtre a une valeur donnée."),
        "rules": ("Type de champ", "Ce qu’est le champ : texte libre, liste, case oui / non… Vide, celui du dictionnaire."),
        "rules_values": ("Liste ou source", "Ce qu’utilise le type de champ : la liste, la règle de numérotation, la valeur qui vaut oui."),
        "rules_when": ("Autre type si", "Changer le type du champ quand une autre colonne a une valeur donnée."),
        "required": ("Obligatoire", "Impossible d’enregistrer tant que ce champ est vide."),
        "required_when": ("Obligatoire seulement si", "Obligatoire seulement quand ces conditions sont remplies dans le formulaire."),
        "disabled": ("Lecture seule", "La valeur est affichée et ne peut pas être modifiée."),
        "disabled_when": ("Lecture seule si", "En lecture seule quand ces conditions sont remplies dans le formulaire."),
        "disable_on_add": ("Lecture seule à l’ajout", "Ne peut pas être saisi dans un nouvel enregistrement ; modifiable ensuite."),
        "disable_on_edit": ("Lecture seule à la modification", "Saisi à l’ajout de l’enregistrement ; ne peut plus être modifié ensuite."),
        "justify": ("Cadrer à l’enregistrement", "Compléter la valeur à gauche quand elle est enregistrée ; vide, comme le dit le dictionnaire."),
        "justify_from": ("Cadrer comme l’élément de", "La colonne qui nomme l’élément du dictionnaire dont cette valeur suit le cadrage et la largeur."),
        "default": ("Valeur par défaut", "La valeur avec laquelle démarre un nouvel enregistrement."),
        "default_when": ("Valeur imposée si", "Fixer et verrouiller la valeur quand une autre colonne a une valeur donnée."),
        "write_when": ("Enregistrée seulement si", "N’enregistrer cette colonne que si la condition est remplie ; sinon elle est enregistrée vide."),
        "hide_label": ("Code seul", "Pour une liste : afficher le code seul dans la grille, sans sa description."),
        "multiple": ("Plusieurs codes", "La colonne contient plusieurs codes en une valeur : une étiquette par code dans la grille, des cases dans le formulaire."),
        "separator": ("Séparateur", "Ce qui sépare les codes dans la valeur (une virgule par défaut)."),
        "checklist": ("En cartes à cocher", "Dans le formulaire, les choix en cartes à cocher, groupées, chacune avec une aide."),
        "checklist_group": ("Cartes groupées par", "Une colonne des lignes de la liste qui titre les groupes de cartes."),
        "checklist_hint": ("Aide de la carte", "Une colonne des lignes de la liste affichée sous le libellé de chaque carte."),
        "insert_names": ("Noms à insérer", "Une liste dont les noms sont proposés à côté du texte et insérés entre accolades au curseur : {doc}."),
        "show": ("Affiché comme", "Pour une liste : une colonne de grille avec le libellé, le code ou les deux ; vide, les deux colonnes restent."),
        "lookup_param_binds": ("Valeurs passées à la liste", "Des valeurs de l’enregistrement qui restreignent la liste, comme l’application de la ligne."),
        "return_binds": ("Remplit d’autres champs", "Quand une ligne est choisie, remplir d’autres champs de l’enregistrement à partir d’elle."),
        "sensitive": ("Donnée sensible", "Exclue de ce qui est transmis à l’assistant IA ; vide, comme le dit le dictionnaire."),
        "group": ("Table liée", "La table liée où cette colonne est enregistrée ; vide pour la table de l’écran."),
    },
})

# ── a column's conditions, the values handed from one thing to another ───────────────────────
LABELS.update({
    "FilterDep": {
        "source": ("Filter", "The other filter whose value narrows this one."),
        "column": ("Matched on", "The column of this list that is compared with that filter's value."),
    },
    "VisibleWhen": {
        "field": ("Column", "The column whose value is tested."),
        "value": ("Is one of", "The value, or the values, that make the condition hold."),
    },
    "FieldCondition": {
        "field": ("Field", "The field whose value is tested."),
        "value": ("Is one of", "The value, or the values, that make the condition hold."),
    },
    "RulesWhen": {
        "field": ("Column", "The column whose value decides."),
        "value": ("Is one of", "The value, or the values, for which this kind applies."),
        "rules": ("Kind of field", "What the field is then; blank for free text."),
        "rules_values": ("List or source", "What that kind uses: the list, the numbering rule, the value that means yes."),
        "false_value": ("Value for no", "What is written when the box is unticked; blank lets Liberty work it out."),
        "lookup_param_binds": ("Values given to the list", "Values of the record that narrow the list in this case."),
        "return_binds": ("Fills other fields", "When a line is picked in this case, fill other fields from it."),
    },
    "ParamBind": {
        "param": ("Parameter", "The value of what is called that receives it."),
        "value": ("Fixed value", "A value written here, the same every time."),
        "source": ("Taken from", "The column, the field or the earlier step the value is read from."),
        "default": ("If empty", "The value used when the one read is empty."),
    },
    "ReturnBind": {
        "param": ("Column of the list", "The column of the picked line whose value is copied."),
        "column": ("Field filled", "The field of the record that receives it."),
    },
    "DefaultWhen": {
        "field": ("Column", "The column whose value decides."),
        "value": ("Is one of", "The value, or the values, for which this applies."),
        "default": ("Value set", "The value given to this column then."),
        "lock": ("Locked", "The value cannot be changed while the condition holds; untick to let the user change it."),
    },
    "ColumnGroup": {
        "id": ("Id", "A short name for this related table, unique in the screen."),
        "label": ("Label", "The name shown in this builder."),
        "connector": ("Application", "The application that holds its queries; blank for the screen's."),
        "update_query": ("Save a change", "The query that saves the related row."),
        "insert_query": ("Add", "The query that adds the related row when there is none yet."),
        "delete_query": ("Delete", "The query that deletes the related row when the record is deleted."),
        "key_columns": ("Key columns", "The columns that show the related row exists: filled means change, empty means add."),
        "param_binds": ("Link to the record", "Which columns of the record identify its related row."),
        "insert_on_add": ("Always add", "Add the related row with every new record, even when none of its fields is filled."),
    },
})

LABELS_FR.update({
    "FilterDep": {
        "source": ("Filtre", "L’autre filtre dont la valeur restreint celui-ci."),
        "column": ("Comparé à", "La colonne de cette liste comparée à la valeur de ce filtre."),
    },
    "VisibleWhen": {
        "field": ("Colonne", "La colonne dont la valeur est testée."),
        "value": ("Est l’une de", "La valeur, ou les valeurs, qui remplissent la condition."),
    },
    "FieldCondition": {
        "field": ("Champ", "Le champ dont la valeur est testée."),
        "value": ("Est l’une de", "La valeur, ou les valeurs, qui remplissent la condition."),
    },
    "RulesWhen": {
        "field": ("Colonne", "La colonne dont la valeur décide."),
        "value": ("Est l’une de", "La valeur, ou les valeurs, pour lesquelles ce type s’applique."),
        "rules": ("Type de champ", "Ce qu’est alors le champ ; vide pour du texte libre."),
        "rules_values": ("Liste ou source", "Ce qu’utilise ce type : la liste, la règle de numérotation, la valeur qui vaut oui."),
        "false_value": ("Valeur pour non", "Ce qui est écrit quand la case est décochée ; vide, Liberty la déduit."),
        "lookup_param_binds": ("Valeurs passées à la liste", "Des valeurs de l’enregistrement qui restreignent la liste dans ce cas."),
        "return_binds": ("Remplit d’autres champs", "Quand une ligne est choisie dans ce cas, remplir d’autres champs à partir d’elle."),
    },
    "ParamBind": {
        "param": ("Paramètre", "Le paramètre de ce qui est appelé qui reçoit la valeur."),
        "value": ("Valeur fixe", "Une valeur écrite ici, la même à chaque fois."),
        "source": ("Prise dans", "La colonne, le champ ou l’étape précédente d’où la valeur est lue."),
        "default": ("Si vide", "La valeur utilisée quand celle lue est vide."),
    },
    "ReturnBind": {
        "param": ("Colonne de la liste", "La colonne de la ligne choisie dont la valeur est copiée."),
        "column": ("Champ rempli", "Le champ de l’enregistrement qui la reçoit."),
    },
    "DefaultWhen": {
        "field": ("Colonne", "La colonne dont la valeur décide."),
        "value": ("Est l’une de", "La valeur, ou les valeurs, pour lesquelles cela s’applique."),
        "default": ("Valeur fixée", "La valeur donnée alors à cette colonne."),
        "lock": ("Verrouillée", "La valeur ne peut pas être changée tant que la condition est remplie ; décochez pour laisser l’utilisateur la changer."),
    },
    "ColumnGroup": {
        "id": ("Id", "Un nom court pour cette table liée, unique dans l’écran."),
        "label": ("Libellé", "Le nom affiché dans cet éditeur."),
        "connector": ("Application", "L’application qui contient ses requêtes ; vide pour celle de l’écran."),
        "update_query": ("Mise à jour", "La requête qui enregistre la ligne liée."),
        "insert_query": ("Ajout", "La requête qui ajoute la ligne liée quand il n’y en a pas encore."),
        "delete_query": ("Suppression", "La requête qui supprime la ligne liée quand l’enregistrement est supprimé."),
        "key_columns": ("Colonnes clés", "Les colonnes qui montrent que la ligne liée existe : remplies, c’est une mise à jour ; vides, un ajout."),
        "param_binds": ("Lien avec l’enregistrement", "Les colonnes de l’enregistrement qui identifient sa ligne liée."),
        "insert_on_add": ("Toujours ajouter", "Ajouter la ligne liée avec chaque nouvel enregistrement, même si aucun de ses champs n’est rempli."),
    },
})

# ── a screen's views ─────────────────────────────────────────────────────────────────────────
LABELS.update({
    "ScreenView": {
        "name": ("Name", "The name shown in the list of layouts."),
        "default": ("Opens with it", "The grid opens with this layout."),
        "columns": ("Columns shown", "The columns shown, in order; blank shows them all."),
        "sort": ("Sorted by", "The columns the rows are sorted by, in order."),
        "group_by": ("Grouped by", "The columns the rows are grouped by, in order."),
        "page_size": ("Rows per page", "How many rows a page shows in this layout; blank uses the screen's."),
        "l": _TRANSLATIONS,
        "params": ("Parameters it sets", "How the list is read with this layout: the read's parameters it sets, read again on a change."),
    },
    "ScreenViewSort": {
        "column": ("Column", "The column to sort by."),
        "desc": ("Largest first", "Sort from the largest to the smallest, or from Z to A."),
    },
    "ScreenSummary": {
        "dimensions": ("Grouped by", "The columns the rows are counted by, in order."),
        "count_label": ("Heading of the count", "The heading of the column that shows how many rows a group holds."),
    },
    "ScreenSummaryDimension": {
        "column": ("Column", "The column to group by."),
        "bucket": ("By period", "For a date: group by day, month or year instead of by exact value."),
    },
    "ScreenValueDiff": {
        "sql_column": ("Column of the statement", "The column that holds the recorded statement to read the values from."),
        "operation_column": ("Column of the operation", "The column that says add, change or delete; blank reads it from the statement."),
    },
    "ScreenRows": {
        "title": ("Row title", "What a row says first: a column or a text with columns in braces."),
        "subtitle": ("Second line", "A line under the title in a fixed-width font: a column or a text with columns in braces."),
        "group_by": ("Grouped under", "One or two columns whose values head folding groups."),
        "columns": ("Columns shown", "The columns shown on each row: a coded one as a coloured tag."),
    },
    "ScreenEditorView": {
        "title": ("Card title", "What a card says first: a column or a text with columns in braces."),
        "subtitle": ("Card second line", "A column or a text with columns in braces; blank shows none."),
        "badge": ("Badge", "A column shown as a coloured tag on each card."),
        "group_by": ("Grouped under", "The column whose values head the groups of cards."),
    },
    "ScreenReader": {
        "title": ("Card title", "What a card says first: a column or a text with columns in braces: {CODE} · {NAME}."),
        "subtitle": ("Card second line", "A column or a text with columns in braces; blank shows none."),
        "badge": ("Badge", "A column shown as a coloured tag on each card."),
        "tone": ("Badge colour", "A column giving the badge's colour, when its list gives none."),
        "group_by": ("Grouped under", "The column whose values head the groups of cards."),
        "chips": ("Chips", "Columns offered as chips with counts above the list."),
        "tags": ("Tags", "Columns shown as tags beside the picked record's title."),
        "facts": ("Short values", "Columns shown as tiles under the picked record's title: a version, a date, a count."),
        "sections": ("Texts read", "The columns read on the picked record, each under its label."),
        "note": ("Note", "A column shown last as a highlighted note."),
        "on_pick": ("When a record is picked", "A row-menu action run without a word when a record is picked: a message marked read."),
    },
    "ScreenTreeview": {
        "parent": ("Parent column", "The column that holds the id of the row above; empty puts the row at the top."),
        "child": ("Id column", "The column that holds the row's own id."),
        "label": ("Text shown", "The column shown for each line, or a text with columns in braces: {NAME} ({CODE})."),
        "order_by": ("Ordered by", "The columns the lines of one level are sorted by; blank sorts on the text."),
    },
    "WorkbookExport": {
        "split_by": ("One file per", "The column whose every value gives one Excel file; blank gives a single file."),
        "sheets": ("Sheets", "The sheets of each file, in order."),
        "file_name_template": ("File name", "The name of each file; it may hold the value the file is for."),
        "archive_name": ("Name of the zip", "The name of the zip downloaded when there are several files."),
    },
    "SheetSpec": {
        "name": ("Sheet name", "The name of the sheet; it may hold the value the file or the sheet is for."),
        "connector": ("Application", "The application that holds the sheet's query; blank for the screen's."),
        "query": ("Query", "The query that returns the rows of the sheet."),
        "split_by": ("One sheet per", "The column whose every value gives one sheet; blank gives a single sheet."),
        "param_binds": ("Values given to the query", "What the query receives, such as the value the file is for."),
    },
})

LABELS_FR.update({
    "ScreenView": {
        "name": ("Nom", "Le nom affiché dans la liste des vues."),
        "default": ("Vue d’ouverture", "La grille s’ouvre avec cette vue."),
        "columns": ("Colonnes affichées", "Les colonnes affichées, dans l’ordre ; vide, toutes."),
        "sort": ("Trié par", "Les colonnes de tri des lignes, dans l’ordre."),
        "group_by": ("Regroupé par", "Les colonnes de regroupement des lignes, dans l’ordre."),
        "page_size": ("Lignes par page", "Combien de lignes une page affiche dans cette vue ; vide, comme l’écran."),
        "l": _TRANSLATIONS_FR,
        "params": ("Paramètres qu’elle fixe", "Comment la liste est lue dans cette vue : les paramètres de lecture fixés, relue à chaque changement."),
    },
    "ScreenViewSort": {
        "column": ("Colonne", "La colonne de tri."),
        "desc": ("Plus grand d’abord", "Trier du plus grand au plus petit, ou de Z à A."),
    },
    "ScreenSummary": {
        "dimensions": ("Regroupé par", "Les colonnes par lesquelles les lignes sont comptées, dans l’ordre."),
        "count_label": ("Titre du compte", "Le titre de la colonne qui indique combien de lignes contient un groupe."),
    },
    "ScreenSummaryDimension": {
        "column": ("Colonne", "La colonne de regroupement."),
        "bucket": ("Par période", "Pour une date : regrouper par jour, mois ou année plutôt que par valeur exacte."),
    },
    "ScreenValueDiff": {
        "sql_column": ("Colonne de l’instruction", "La colonne qui contient l’instruction enregistrée où lire les valeurs."),
        "operation_column": ("Colonne de l’opération", "La colonne qui dit ajout, modification ou suppression ; vide, elle est lue dans l’instruction."),
    },
    "ScreenRows": {
        "title": ("Titre de la ligne", "Ce qu’une ligne affiche d’abord : une colonne ou un texte avec des colonnes entre accolades."),
        "subtitle": ("Deuxième ligne", "Une ligne sous le titre, à chasse fixe : une colonne ou un texte avec des colonnes entre accolades."),
        "group_by": ("Groupé sous", "Une ou deux colonnes dont les valeurs titrent des groupes repliables."),
        "columns": ("Colonnes affichées", "Les colonnes affichées sur chaque ligne ; une colonne codée en étiquette colorée."),
    },
    "ScreenEditorView": {
        "title": ("Titre de la carte", "Ce qu’une carte affiche d’abord : une colonne ou un texte avec des colonnes entre accolades."),
        "subtitle": ("Deuxième ligne de la carte", "Une colonne ou un texte avec des colonnes entre accolades ; vide, aucune."),
        "badge": ("Badge", "Une colonne affichée en étiquette colorée sur chaque carte."),
        "group_by": ("Groupé sous", "La colonne dont les valeurs titrent les groupes de cartes."),
    },
    "ScreenReader": {
        "title": ("Titre de la carte", "Ce qu’une carte affiche d’abord : une colonne ou un texte avec des colonnes entre accolades : {CODE} · {NAME}."),
        "subtitle": ("Deuxième ligne de la carte", "Une colonne ou un texte avec des colonnes entre accolades ; vide, aucune."),
        "badge": ("Badge", "Une colonne affichée en étiquette colorée sur chaque carte."),
        "tone": ("Couleur du badge", "Une colonne qui donne la couleur du badge, quand sa liste n’en donne pas."),
        "group_by": ("Groupé sous", "La colonne dont les valeurs titrent les groupes de cartes."),
        "chips": ("Pastilles", "Des colonnes proposées en pastilles avec leur compte, au-dessus de la liste."),
        "tags": ("Étiquettes", "Des colonnes affichées en étiquettes à côté du titre de l’enregistrement choisi."),
        "facts": ("Valeurs courtes", "Des colonnes affichées en tuiles sous le titre de l’enregistrement choisi : une version, une date, un compte."),
        "sections": ("Textes lus", "Les colonnes lues sur l’enregistrement choisi, chacune sous son libellé."),
        "note": ("Note", "Une colonne affichée en dernier, comme une note mise en évidence."),
        "on_pick": ("Au choix d’un enregistrement", "Une action du menu de ligne exécutée en silence quand un enregistrement est choisi : un message marqué lu."),
    },
    "ScreenTreeview": {
        "parent": ("Colonne parent", "La colonne qui contient l’id de la ligne au-dessus ; vide, la ligne est au premier niveau."),
        "child": ("Colonne id", "La colonne qui contient l’id de la ligne elle-même."),
        "label": ("Texte affiché", "La colonne affichée pour chaque ligne, ou un texte avec des colonnes entre accolades : {NAME} ({CODE})."),
        "order_by": ("Trié par", "Les colonnes de tri des lignes d’un même niveau ; vide, le tri se fait sur le texte."),
    },
    "WorkbookExport": {
        "split_by": ("Un fichier par", "La colonne dont chaque valeur donne un fichier Excel ; vide, un seul fichier."),
        "sheets": ("Feuilles", "Les feuilles de chaque fichier, dans l’ordre."),
        "file_name_template": ("Nom du fichier", "Le nom de chaque fichier ; il peut contenir la valeur à laquelle il correspond."),
        "archive_name": ("Nom du zip", "Le nom du zip téléchargé quand il y a plusieurs fichiers."),
    },
    "SheetSpec": {
        "name": ("Nom de la feuille", "Le nom de la feuille ; il peut contenir la valeur à laquelle correspond le fichier ou la feuille."),
        "connector": ("Application", "L’application qui contient la requête de la feuille ; vide pour celle de l’écran."),
        "query": ("Requête", "La requête qui renvoie les lignes de la feuille."),
        "split_by": ("Une feuille par", "La colonne dont chaque valeur donne une feuille ; vide, une seule feuille."),
        "param_binds": ("Valeurs passées à la requête", "Ce que reçoit la requête, comme la valeur à laquelle correspond le fichier."),
    },
})

# ── the record form ──────────────────────────────────────────────────────────────────────────
LABELS.update({
    "ScreenDialog": {
        "title": ("Title", "The title of the form; blank uses the screen's label."),
        "tabs": ("Tabs", "The tabs of the form, in order."),
        "stages": ("Tabs as stages", "Each tab a card with its icon, title and summary line, in order; the picked one below."),
        "on_load": ("When it opens", "What runs once the form is open and its record loaded."),
        "on_save": ("After saving", "What runs once the record has been saved."),
        "on_cancel": ("When it is closed unsaved", "What runs when the form is closed without saving."),
    },
    "_ScreenTabBase": {
        "id": ("Id", "A short name for this tab, unique in the form."),
        "label": ("Title", "The title of the tab."),
        "l": ("Translations", "The title in the other languages."),
        "hide_on_add": ("Hidden when adding", "Not shown while a new record is being added."),
        "hide_on_edit": ("Hidden when changing", "Not shown while an existing record is being changed."),
        "summary": ("Stage line", "With the tabs as stages: what the tab's card says, with fields in braces: {TRIGGER_STATUS}."),
        "icon": ("Stage icon", "With the tabs as stages: the tab card's icon."),
        "actions": ("Buttons", "The buttons shown on this tab and what each one does."),
    },
    "FormTab": {
        "type": ("Kind of tab", "A tab of fields."),
        "cols": ("Columns", "How many columns the fields are laid out on."),
        "fields": ("Fields", "The fields of the tab, in order."),
    },
})

LABELS_FR.update({
    "ScreenDialog": {
        "title": ("Titre", "Le titre du formulaire ; vide, le libellé de l’écran."),
        "tabs": ("Onglets", "Les onglets du formulaire, dans l’ordre."),
        "stages": ("Onglets en étapes", "Chaque onglet en carte avec son icône, son titre et sa ligne de résumé, dans l’ordre ; celui choisi en dessous."),
        "on_load": ("À l’ouverture", "Ce qui s’exécute une fois le formulaire ouvert et son enregistrement chargé."),
        "on_save": ("Après l’enregistrement", "Ce qui s’exécute une fois l’enregistrement sauvegardé."),
        "on_cancel": ("À la fermeture sans enregistrer", "Ce qui s’exécute quand le formulaire est fermé sans enregistrer."),
    },
    "_ScreenTabBase": {
        "id": ("Id", "Un nom court pour cet onglet, unique dans le formulaire."),
        "label": ("Titre", "Le titre de l’onglet."),
        "l": ("Traductions", "Le titre dans les autres langues."),
        "hide_on_add": ("Masqué à l’ajout", "Non affiché pendant l’ajout d’un nouvel enregistrement."),
        "hide_on_edit": ("Masqué à la modification", "Non affiché pendant la modification d’un enregistrement existant."),
        "summary": ("Ligne de l’étape", "Avec les onglets en étapes : ce que dit la carte de l’onglet, avec des champs entre accolades : {TRIGGER_STATUS}."),
        "icon": ("Icône de l’étape", "Avec les onglets en étapes : l’icône de la carte de l’onglet."),
        "actions": ("Boutons", "Les boutons affichés sur cet onglet et ce que fait chacun."),
    },
    "FormTab": {
        "type": ("Type d’onglet", "Un onglet de champs."),
        "cols": ("Colonnes", "Le nombre de colonnes sur lesquelles les champs sont disposés."),
        "fields": ("Champs", "Les champs de l’onglet, dans l’ordre."),
    },
})

# ── actions: a button, a row-menu entry, the steps of a service ──────────────────────────────
_STEP_TYPE: Label = ("Kind of step", "What this step does.")
_KEEP_RESULT: Label = ("Keep the result", "Keep what this step returns, so that the following steps can use it.")
_REPLAY: Label = ("Run again on transfer", "Run this call again on the other environment when a change package is applied there.")
_STEP_TYPE_FR: Label = ("Type d’étape", "Ce que fait cette étape.")
_KEEP_RESULT_FR: Label = ("Garder le résultat", "Garder ce que renvoie cette étape, pour que les étapes suivantes puissent s’en servir.")
_REPLAY_FR: Label = ("Rejouer au transfert", "Rejouer cet appel sur l’autre environnement quand un paquet de modifications y est appliqué.")

LABELS.update({
    "_ActionBase": {
        "id": ("Id", "A short name for this step or button, unique in the screen."),
        "label": ("Label", "The text of the button or of the menu entry."),
        "l": _TRANSLATIONS,
        "icon": ("Icon", "A row action with an icon is a button on each row of the rows view."),
        "stop_on_error": ("Stop on error", "When this step fails, do not run the following ones."),
        "visible_when": ("Offered when", "A row-menu entry: the rows it is offered on (a column equal to a value); empty for every row."),
        "right": ("Right", "Offered only to a user the screen's application grants this right; blank for everyone."),
    },
    "_PromptableMixin": {
        "prompt_fields": ("Questions asked first", "The fields the user fills in before this runs; none runs it at once."),
        "prompt_title": ("Title of the questions", "The title of the window that asks them; blank uses the label."),
        "prompt_l": ("Title translations", "That title in the other languages."),
        "prompt_cols": ("Columns", "How many columns the questions are laid out on."),
        "prompt_submit_label": ("Text of the button", "The text of the button that confirms; blank uses the label."),
    },
    "PromptField": {
        "name": ("Name", "The name the following steps use to read what was typed."),
        "dd": ("Dictionary item", "The dictionary item that gives the field its label, format and list."),
        "label": ("Label", "The label of the field; blank uses the dictionary's."),
        "empty_label": ("Empty choice", "What the list's blank choice says, e.g. \"Every company\"."),
        "empty_label_l": ("Empty choice translations", "The empty choice in the other languages."),
        "format": ("Format", "How the value is typed: text, number, date, password…"),
        "hidden": ("Hidden", "Not shown, unless a condition below shows it."),
        "disabled": ("Read only", "Shown with its default value, which cannot be changed."),
        "required": ("Required", "The window cannot be confirmed while this field is empty."),
        "colspan": ("Width", "How many columns of the window the field takes."),
        "default": ("Default value", "The value the field starts with."),
        "lookup_param_binds": ("Values given to the list", "Other answers of the window that narrow this field's list."),
        "visible_when": ("Shown only when", "Shown only while these conditions hold on the other answers."),
        "required_when": ("Required only when", "Required only while these conditions hold on the other answers."),
        "disabled_when": ("Read only when", "Read only while these conditions hold on the other answers."),
    },
    "RunQueryAction": {
        "type": _STEP_TYPE,
        "connector": ("Application", "The application that holds the query; blank for the screen's."),
        "query": ("Query", "The query to run."),
        "param_binds": ("Values passed", "What each parameter of the query receives."),
        "bind_result": _KEEP_RESULT,
        "expect": ("Expect", "What must hold after the call, else the run stops. this. = this step's answer."),
        "expect_message": ("Else stop with", "The error when it does not hold; {this.warnings} and {INPUT.x} are filled."),
        "expect_message_l": ("Error translations", "The error in the other languages."),
    },
    "CallApiAction": {
        "type": _STEP_TYPE,
        "connector": ("Service connector", "The connector that holds the service to call."),
        "endpoint": ("Service", "The service to call."),
        "param_binds": ("Values passed", "What each parameter of the service receives."),
        "bind_result": _KEEP_RESULT,
        "change_replay": _REPLAY,
        "again_when": ("Called again when", "Once, when this holds after the call — a warning held the form, still on top. this. = this step's answer."),
        "again_endpoint": ("Called again", "The endpoint called again (a button pressed, nothing typed). Blank: this one, with its values."),
        "again_binds": ("Its values", "What each parameter of the endpoint called again receives."),
        "expect": ("Expect", "What must hold after the call, else the run stops. this. = this step's answer."),
        "expect_message": ("Else stop with", "The error when it does not hold; {this.warnings} and {INPUT.x} are filled."),
        "expect_message_l": ("Error translations", "The error in the other languages."),
    },
    "CallPluginAction": {
        "type": _STEP_TYPE,
        "callable": ("Function", "The function of an application to run."),
        "param_binds": ("Values passed", "What each argument of the function receives."),
        "bind_result": _KEEP_RESULT,
        "change_replay": _REPLAY,
        "again_when": ("Called again when", "Once, when this holds after the call: the same, with the same values. this. = this step's answer."),
        "expect": ("Expect", "What must hold after the call, else the run stops. this. = this step's answer."),
        "expect_message": ("Else stop with", "The error when it does not hold; {this.warnings} and {INPUT.x} are filled."),
        "expect_message_l": ("Error translations", "The error in the other languages."),
    },
    "CallActionAction": {
        "type": _STEP_TYPE,
        "ref": ("Service", "The shared service to run."),
        "param_binds": ("Values passed", "What each input of the service receives."),
        "change_replay": _REPLAY,
    },
    "NavigateAction": {
        "type": _STEP_TYPE,
        "to": ("Query opened", "The query to open, when no screen is picked."),
        "connector": ("Application", "The application that holds what is opened; blank for this screen's."),
        "screen": ("Screen opened", "The screen to open."),
        "param_binds": ("Values handed over", "Which values of the row fill the filters of what is opened."),
        "inline": ("Open in place", "Open over this grid with a Back button instead of in a new tab."),
        "record": ("Open its form", "Open the screen's record form on the record found, instead of its list."),
    },
    "DownloadAction": {
        "type": _STEP_TYPE,
        "source": ("Text taken from", "The column, the field or the earlier step's answer that holds the text."),
        "filename": ("File name", "The name of the file; a value of the row is written in braces: {NAME}."),
        "content_type": ("Kind of file", "The file's media type, such as application/xml or text/csv."),
    },
    "OpenUrlAction": {
        "type": _STEP_TYPE,
        "url": ("Address", "The address to open; a column of the row is written in braces: {NAME}."),
        "new_tab": ("In a new tab", "Open in a new browser tab instead of in place of this page."),
    },
    "SetFieldAction": {
        "type": _STEP_TYPE,
        "target": ("Field", "The field of the form that receives the value."),
        "value": ("Fixed value", "A value written here, the same every time."),
        "source": ("Taken from", "The field or the earlier step the value is read from."),
    },
    "ConfirmAction": {
        "type": _STEP_TYPE,
        "message": ("Question", "The question asked; the following steps run only on a yes."),
        "confirm_label": ("Text for yes", "The text of the button that confirms."),
        "cancel_label": ("Text for no", "The text of the button that cancels."),
        "message_l": ("Question translations", "The question in the other languages."),
        "confirm_l": ("Text for yes, translations", "The confirm button's text in the other languages."),
    },
    "NotifyAction": {
        "type": _STEP_TYPE,
        "message": ("Message", "The text shown to the user."),
        "tone": ("Shown as", "Information, success, warning or error."),
        "panel": ("Read in a panel", "A dialog with the text laid out, for a long answer: what a dry run would do."),
        "message_l": ("Message translations", "The message in the other languages."),
    },
    "AskAssistantAction": {
        "type": _STEP_TYPE,
        "question": ("Question", "What the assistant is asked; a column of the row is written in braces: {NAME}."),
        "question_l": ("Question translations", "The question in the other languages."),
        "send": ("Send at once", "Off: the question waits in the chat for the user to complete and send it."),
    },
    "SendNotificationAction": {
        "type": _STEP_TYPE,
        "rule": ("Notification rule", "The rule that says who is told and what the message is."),
        "param_binds": ("Values passed", "Values the message of the rule may show."),
    },
    "RefreshAction": {
        "type": _STEP_TYPE,
    },
    "FollowAction": {
        "type": _STEP_TYPE,
        "callable": ("State function", "The function that says where the job stands; read again until it ends."),
        "param_binds": ("Values passed", "Its arguments: the job's id, from the step that started it."),
        "cancel_callable": ("Stop function", "The function that asks the job to stop; no Cancel button without it."),
        "cancel_message": ("Question before stopping", "Asked before the job is stopped."),
        "cancel_message_l": ("Question translations", "The question in the other languages."),
        "title": ("Window title", "The title of the progress window (blank: the action's label)."),
        "title_l": ("Title translations", "The title in the other languages."),
        "every_ms": ("Read every (ms)", "How often the job's state is read again."),
    },
    "ChainAction": {
        "type": _STEP_TYPE,
        "steps": ("Steps", "The steps, run one after the other."),
    },
    "IfAction": {
        "type": _STEP_TYPE,
        "condition": ("Condition", "What is tested."),
        "then_steps": ("If it holds", "The steps run when the condition holds."),
        "else_steps": ("Otherwise", "The steps run when it does not."),
    },
    "Condition": {
        "source": ("Value tested", "The field or the earlier step whose value is tested."),
        "operator": ("Test", "How it is compared: equal, different, greater, has rows…"),
        "value": ("Compared with", "The value it is compared with, when the test needs one."),
    },
    "LoopAction": {
        "type": _STEP_TYPE,
        "source": ("For each line of", "The rows an earlier step returned; the steps run once per row."),
        "steps": ("Steps", "The steps run for each row."),
    },
    "FailAction": {
        "type": _STEP_TYPE,
        "message": ("Error", "Why the run stops: the service fails with this text. {INPUT.x} and {step.first_row.col} are filled."),
        "message_l": ("Error translations", "The error in the other languages."),
    },
    "ReturnAction": {
        "type": _STEP_TYPE,
        "bindings": ("Fields filled", "Which field of the form receives which value of the earlier steps."),
    },
    "ScreenField": {
        "name": ("Column", "The column of the screen shown as a field."),
        "colspan": ("Width", "How many columns of the tab the field takes."),
    },
    "NestedFormTab": {
        "type": ("Kind of tab", "The form of another screen."),
        "form_screen": ("Screen", "The screen whose form is shown in this tab."),
        "connector": ("Application", "The application of that screen; blank for this one."),
        "param_binds": ("Link to the record", "Which fields of this record find the record of the other screen."),
    },
    "NestedTableTab": {
        "type": ("Kind of tab", "The rows of another screen."),
        "screen": ("Screen", "The screen whose rows are shown in this tab."),
        "connector": ("Application", "The application of that screen; blank for this one."),
        "param_binds": ("Link to the record", "Which fields of this record filter the rows of the other screen."),
    },
    "SharedActionsFile": {
        "actions": ("Services", "The services shared by the screens."),
    },
    "SharedAction": {
        "id": ("Id", "A short name for this service."),
        "label": ("Label", "The name shown where the service is picked."),
        "description": ("Description", "What this service does, in a sentence."),
        "tags": ("Tags", "What it is for, as an application looks for it: erp offers it to the ERP integrations."),
        "params": ("Inputs", "The values the service receives from what calls it."),
        "prompt_fields": ("Questions asked first", "The fields the user fills in before the service runs."),
        "steps": ("Steps", "The steps, run one after the other."),
    },
    "ActionParam": {
        "name": ("Name", "The input's name, as the steps read it."),
        "label": ("Label", "The name shown where the service is called."),
        "default": ("Default value", "The value used when the caller gives none."),
        "description": ("Description", "What this input is for."),
        "required": ("Required", "The service refuses to run without a value for it."),
        "fields": ("Fields of each row", "A list input: the fields each of its rows has. Empty: one value."),
    },
})

LABELS_FR.update({
    "_ActionBase": {
        "id": ("Id", "Un nom court pour cette étape ou ce bouton, unique dans l’écran."),
        "label": ("Libellé", "Le texte du bouton ou de l’entrée de menu."),
        "l": _TRANSLATIONS_FR,
        "icon": ("Icône", "Une action de ligne avec une icône devient un bouton sur chaque ligne de la vue Liste."),
        "stop_on_error": ("Arrêter en cas d’erreur", "Quand cette étape échoue, ne pas exécuter les suivantes."),
        "visible_when": ("Proposée si", "Une entrée du menu de ligne : les lignes où elle est proposée (une colonne égale à une valeur) ; vide pour toutes."),
        "right": ("Droit", "Proposée seulement à l’utilisateur à qui l’application de l’écran accorde ce droit ; vide pour tous."),
    },
    "_PromptableMixin": {
        "prompt_fields": ("Questions posées d’abord", "Les champs que l’utilisateur remplit avant l’exécution ; sans champ, elle démarre aussitôt."),
        "prompt_title": ("Titre des questions", "Le titre de la fenêtre qui les pose ; vide, le libellé."),
        "prompt_l": ("Traductions du titre", "Ce titre dans les autres langues."),
        "prompt_cols": ("Colonnes", "Le nombre de colonnes sur lesquelles les questions sont disposées."),
        "prompt_submit_label": ("Texte du bouton", "Le texte du bouton qui valide ; vide, le libellé."),
    },
    "PromptField": {
        "name": ("Nom", "Le nom par lequel les étapes suivantes lisent ce qui a été saisi."),
        "dd": ("Élément du dictionnaire", "L’élément du dictionnaire qui donne au champ son libellé, son format et sa liste."),
        "label": ("Libellé", "Le libellé du champ ; vide, celui du dictionnaire."),
        "empty_label": ("Choix vide", "Ce que dit le choix vide de la liste, par exemple « Toutes les sociétés »."),
        "empty_label_l": ("Traductions du choix vide", "Le choix vide dans les autres langues."),
        "format": ("Format", "Comment la valeur est saisie : texte, nombre, date, mot de passe…"),
        "hidden": ("Masqué", "Non affiché, sauf si une condition ci-dessous l’affiche."),
        "disabled": ("Lecture seule", "Affiché avec sa valeur par défaut, qui ne peut pas être changée."),
        "required": ("Obligatoire", "La fenêtre ne peut pas être validée tant que ce champ est vide."),
        "colspan": ("Largeur", "Combien de colonnes de la fenêtre le champ occupe."),
        "default": ("Valeur par défaut", "La valeur avec laquelle le champ démarre."),
        "lookup_param_binds": ("Valeurs passées à la liste", "D’autres réponses de la fenêtre qui restreignent la liste de ce champ."),
        "visible_when": ("Affiché seulement si", "Affiché seulement quand ces conditions sont remplies sur les autres réponses."),
        "required_when": ("Obligatoire seulement si", "Obligatoire seulement quand ces conditions sont remplies sur les autres réponses."),
        "disabled_when": ("Lecture seule si", "En lecture seule quand ces conditions sont remplies sur les autres réponses."),
    },
    "RunQueryAction": {
        "type": _STEP_TYPE_FR,
        "connector": ("Application", "L’application qui contient la requête ; vide pour celle de l’écran."),
        "query": ("Requête", "La requête à exécuter."),
        "param_binds": ("Valeurs passées", "Ce que reçoit chaque paramètre de la requête."),
        "bind_result": _KEEP_RESULT_FR,
        "expect": ("Attendu", "Ce qui doit être vrai après l’appel, sinon l’exécution s’arrête. this. = la réponse de cette étape."),
        "expect_message": ("Sinon arrêter avec", "L’erreur quand ce n’est pas vrai ; {this.warnings} et {INPUT.x} sont remplis."),
        "expect_message_l": ("Traductions de l’erreur", "L’erreur dans les autres langues."),
    },
    "CallApiAction": {
        "type": _STEP_TYPE_FR,
        "connector": ("Connecteur API", "Le connecteur qui contient le point d’accès à appeler."),
        "endpoint": ("Point d’accès", "Le point d’accès à appeler."),
        "param_binds": ("Valeurs passées", "Ce que reçoit chaque paramètre du point d’accès."),
        "bind_result": _KEEP_RESULT_FR,
        "change_replay": _REPLAY_FR,
        "again_when": ("Rappelé quand", "Une fois, si c’est vrai après l’appel — un avertissement a retenu l’écran. this. = la réponse de cette étape."),
        "again_endpoint": ("Rappel", "Le point d’accès rappelé (un bouton pressé, rien de saisi). Vide : celui-ci, avec ses valeurs."),
        "again_binds": ("Ses valeurs", "Ce que reçoit chaque paramètre du point d’accès rappelé."),
        "expect": ("Attendu", "Ce qui doit être vrai après l’appel, sinon l’exécution s’arrête. this. = la réponse de cette étape."),
        "expect_message": ("Sinon arrêter avec", "L’erreur quand ce n’est pas vrai ; {this.warnings} et {INPUT.x} sont remplis."),
        "expect_message_l": ("Traductions de l’erreur", "L’erreur dans les autres langues."),
    },
    "CallPluginAction": {
        "type": _STEP_TYPE_FR,
        "callable": ("Fonction", "La fonction d’une application à exécuter."),
        "param_binds": ("Valeurs passées", "Ce que reçoit chaque argument de la fonction."),
        "bind_result": _KEEP_RESULT_FR,
        "change_replay": _REPLAY_FR,
        "again_when": ("Rappelé quand", "Une fois, si c’est vrai après l’appel : le même, avec les mêmes valeurs. this. = sa réponse."),
        "expect": ("Attendu", "Ce qui doit être vrai après l’appel, sinon l’exécution s’arrête. this. = la réponse de cette étape."),
        "expect_message": ("Sinon arrêter avec", "L’erreur quand ce n’est pas vrai ; {this.warnings} et {INPUT.x} sont remplis."),
        "expect_message_l": ("Traductions de l’erreur", "L’erreur dans les autres langues."),
    },
    "CallActionAction": {
        "type": _STEP_TYPE_FR,
        "ref": ("Service", "Le service partagé à exécuter."),
        "param_binds": ("Valeurs passées", "Ce que reçoit chaque entrée du service."),
        "change_replay": _REPLAY_FR,
    },
    "NavigateAction": {
        "type": _STEP_TYPE_FR,
        "to": ("Requête ouverte", "La requête à ouvrir, quand aucun écran n’est choisi."),
        "connector": ("Application", "L’application qui contient ce qui est ouvert ; vide pour celle de cet écran."),
        "screen": ("Écran ouvert", "L’écran à ouvrir."),
        "param_binds": ("Valeurs transmises", "Les valeurs de la ligne qui remplissent les filtres de ce qui est ouvert."),
        "inline": ("Ouvrir sur place", "Ouvrir par-dessus cette grille avec un bouton Retour, plutôt que dans un nouvel onglet."),
        "record": ("Ouvrir son formulaire", "Ouvrir le formulaire de l’écran sur l’enregistrement trouvé, plutôt que sa liste."),
    },
    "DownloadAction": {
        "type": _STEP_TYPE_FR,
        "source": ("Texte pris dans", "La colonne, le champ ou la réponse de l’étape précédente qui contient le texte."),
        "filename": ("Nom du fichier", "Le nom du fichier ; une valeur de la ligne s’écrit entre accolades : {NAME}."),
        "content_type": ("Type de fichier", "Le type de média du fichier, comme application/xml ou text/csv."),
    },
    "OpenUrlAction": {
        "type": _STEP_TYPE_FR,
        "url": ("Adresse", "L’adresse à ouvrir ; une colonne de la ligne s’écrit entre accolades : {NAME}."),
        "new_tab": ("Dans un nouvel onglet", "Ouvrir dans un nouvel onglet du navigateur plutôt qu’à la place de cette page."),
    },
    "SetFieldAction": {
        "type": _STEP_TYPE_FR,
        "target": ("Champ", "Le champ du formulaire qui reçoit la valeur."),
        "value": ("Valeur fixe", "Une valeur écrite ici, la même à chaque fois."),
        "source": ("Prise dans", "Le champ ou l’étape précédente d’où la valeur est lue."),
    },
    "ConfirmAction": {
        "type": _STEP_TYPE_FR,
        "message": ("Question", "La question posée ; les étapes suivantes ne s’exécutent que sur un oui."),
        "confirm_label": ("Texte pour oui", "Le texte du bouton qui confirme."),
        "cancel_label": ("Texte pour non", "Le texte du bouton qui annule."),
        "message_l": ("Traductions de la question", "La question dans les autres langues."),
        "confirm_l": ("Traductions du texte pour oui", "Le texte du bouton de confirmation dans les autres langues."),
    },
    "NotifyAction": {
        "type": _STEP_TYPE_FR,
        "message": ("Message", "Le texte affiché à l’utilisateur."),
        "tone": ("Affiché comme", "Information, succès, avertissement ou erreur."),
        "panel": ("Lu dans un panneau", "Une fenêtre avec le texte mis en page, pour une réponse longue : ce que ferait un essai à blanc."),
        "message_l": ("Traductions du message", "Le message dans les autres langues."),
    },
    "AskAssistantAction": {
        "type": _STEP_TYPE_FR,
        "question": ("Question", "Ce qui est demandé à l’assistant ; une colonne de la ligne s’écrit entre accolades : {NAME}."),
        "question_l": ("Traductions de la question", "La question dans les autres langues."),
        "send": ("Envoyer aussitôt", "Désactivé : la question attend dans la conversation que l’utilisateur la complète et l’envoie."),
    },
    "SendNotificationAction": {
        "type": _STEP_TYPE_FR,
        "rule": ("Règle de notification", "La règle qui dit qui est prévenu et quel est le message."),
        "param_binds": ("Valeurs passées", "Des valeurs que le message de la règle peut afficher."),
    },
    "RefreshAction": {
        "type": _STEP_TYPE_FR,
    },
    "FollowAction": {
        "type": _STEP_TYPE_FR,
        "callable": ("Fonction d’état", "La fonction qui dit où en est la tâche ; relue jusqu’à ce qu’elle se termine."),
        "param_binds": ("Valeurs passées", "Ses arguments : l’id de la tâche, venu de l’étape qui l’a démarrée."),
        "cancel_callable": ("Fonction d’arrêt", "La fonction qui demande l’arrêt de la tâche ; sans elle, pas de bouton Annuler."),
        "cancel_message": ("Question avant l’arrêt", "Posée avant que la tâche soit arrêtée."),
        "cancel_message_l": ("Traductions de la question", "La question dans les autres langues."),
        "title": ("Titre de la fenêtre", "Le titre de la fenêtre de progression (vide : le libellé de l’action)."),
        "title_l": ("Traductions du titre", "Le titre dans les autres langues."),
        "every_ms": ("Relire toutes les (ms)", "La fréquence à laquelle l’état de la tâche est relu."),
    },
    "ChainAction": {
        "type": _STEP_TYPE_FR,
        "steps": ("Étapes", "Les étapes, exécutées l’une après l’autre."),
    },
    "IfAction": {
        "type": _STEP_TYPE_FR,
        "condition": ("Condition", "Ce qui est testé."),
        "then_steps": ("Si elle est remplie", "Les étapes exécutées quand la condition est remplie."),
        "else_steps": ("Sinon", "Les étapes exécutées quand elle ne l’est pas."),
    },
    "Condition": {
        "source": ("Valeur testée", "Le champ ou l’étape précédente dont la valeur est testée."),
        "operator": ("Test", "La comparaison : égal, différent, supérieur, a des lignes…"),
        "value": ("Comparée à", "La valeur à laquelle elle est comparée, quand le test en demande une."),
    },
    "LoopAction": {
        "type": _STEP_TYPE_FR,
        "source": ("Pour chaque ligne de", "Les lignes renvoyées par une étape précédente ; les étapes s’exécutent une fois par ligne."),
        "steps": ("Étapes", "Les étapes exécutées pour chaque ligne."),
    },
    "FailAction": {
        "type": _STEP_TYPE_FR,
        "message": ("Erreur", "Pourquoi l’exécution s’arrête : le service échoue avec ce texte. {INPUT.x} et {step.first_row.col} sont remplis."),
        "message_l": ("Traductions de l’erreur", "L’erreur dans les autres langues."),
    },
    "ReturnAction": {
        "type": _STEP_TYPE_FR,
        "bindings": ("Champs remplis", "Quel champ du formulaire reçoit quelle valeur des étapes précédentes."),
    },
    "ScreenField": {
        "name": ("Colonne", "La colonne de l’écran affichée comme champ."),
        "colspan": ("Largeur", "Combien de colonnes de l’onglet le champ occupe."),
    },
    "NestedFormTab": {
        "type": ("Type d’onglet", "Le formulaire d’un autre écran."),
        "form_screen": ("Écran", "L’écran dont le formulaire s’affiche dans cet onglet."),
        "connector": ("Application", "L’application de cet écran ; vide pour celle-ci."),
        "param_binds": ("Lien avec l’enregistrement", "Les champs de cet enregistrement qui retrouvent l’enregistrement de l’autre écran."),
    },
    "NestedTableTab": {
        "type": ("Type d’onglet", "Les lignes d’un autre écran."),
        "screen": ("Écran", "L’écran dont les lignes s’affichent dans cet onglet."),
        "connector": ("Application", "L’application de cet écran ; vide pour celle-ci."),
        "param_binds": ("Lien avec l’enregistrement", "Les champs de cet enregistrement qui filtrent les lignes de l’autre écran."),
    },
    "SharedActionsFile": {
        "actions": ("Services", "Les services partagés par les écrans."),
    },
    "SharedAction": {
        "id": ("Id", "Un nom court pour ce service."),
        "label": ("Libellé", "Le nom affiché là où le service est choisi."),
        "description": ("Description", "Ce que fait ce service, en une phrase."),
        "tags": ("Étiquettes", "À quoi il sert, tel qu’une application le cherche : erp le propose aux intégrations ERP."),
        "params": ("Entrées", "Les valeurs que le service reçoit de ce qui l’appelle."),
        "prompt_fields": ("Questions posées d’abord", "Les champs que l’utilisateur remplit avant l’exécution du service."),
        "steps": ("Étapes", "Les étapes, exécutées l’une après l’autre."),
    },
    "ActionParam": {
        "name": ("Nom", "Le nom de l’entrée, tel que les étapes le lisent."),
        "label": ("Libellé", "Le nom affiché là où le service est appelé."),
        "default": ("Valeur par défaut", "La valeur utilisée quand l’appelant n’en donne pas."),
        "description": ("Description", "À quoi sert cette entrée."),
        "required": ("Obligatoire", "Le service refuse de s’exécuter sans valeur pour elle."),
        "fields": ("Champs de chaque ligne", "Une entrée liste : les champs de chacune de ses lignes. Vide : une seule valeur."),
    },
})

# ── API connectors (their editor is drawn by hand: the words of a field the catalogue holds) ──────────────────
LABELS.update({
    "ApiConnectorConfig": {
        "package": ("Delivered by", "The application package that installs and upgrades it; empty: its own application."),
        "acting_user_all": ("Every call as the signed-in user", "Name the signed-in user on every endpoint, not only those marked; a job stays the connector's."),
        "acting_user_skip_roles": ("Never named: these roles", "Their holders' calls go as the connector's own account, on every endpoint (the server's administrators)."),
        "acting_user_skip_superusers": ("Never named: superusers", "Liberty superusers' calls go as the connector's own account too."),
        "date_format": ("Date format", "How the server reads a date (MM/dd/yyyy…): the variables marked Date are written so."),
        "date_format_from": ("Date format detected by", "Blank date format: the application's function that asks the server how it reads a date."),
    },
})
LABELS_FR.update({
    "ApiConnectorConfig": {
        "package": ("Livré par", "Le paquet d’application qui l’installe et le met à jour ; vide : sa propre application."),
        "acting_user_all": ("Tout appel au nom de l’utilisateur", "Nommer l’utilisateur connecté sur chaque point d’accès, pas seulement ceux marqués ; une tâche reste le connecteur."),
        "acting_user_skip_roles": ("Jamais nommés : ces rôles", "Les appels de leurs titulaires passent par le compte du connecteur, sur chaque point d’accès (les administrateurs du serveur)."),
        "acting_user_skip_superusers": ("Jamais nommés : superutilisateurs", "Les appels des superutilisateurs de Liberty passent aussi par le compte du connecteur."),
        "date_format": ("Format de date", "Comment le serveur lit une date (MM/dd/yyyy…) : les variables marquées Date sont écrites ainsi."),
        "date_format_from": ("Format de date détecté par", "Format de date vide : la fonction de l’application qui demande au serveur comment il lit une date."),
    },
})


# ── applying the catalogue ───────────────────────────────────────────────────────────────────


def _models_of(root: type[BaseModel], found: dict[str, type[BaseModel]] | None = None) -> dict[str, type[BaseModel]]:
    """Every model reachable from *root* through its fields, by class name."""
    found = {} if found is None else found

    def walk(tp: Any) -> None:
        if get_origin(tp) is not None:
            for arg in get_args(tp):
                walk(arg)
            return
        if isinstance(tp, type) and issubclass(tp, BaseModel) and tp.__name__ not in found:
            found[tp.__name__] = tp
            for info in tp.model_fields.values():
                walk(info.annotation)

    walk(root)
    return found


def is_french(language: str | None) -> bool:
    """Whether *language* (``X-Liberty-Lang``, ``fr``, ``fr-FR``…) asks for the French entries."""
    return (language or "").strip().lower().startswith("fr")


def _owner_of(model: type[BaseModel], field: str) -> str | None:
    """The class of *model*'s hierarchy whose English entry labels *field*: its own, else a base's."""
    for cls in model.__mro__:
        if field in LABELS.get(cls.__name__, {}):
            return cls.__name__
    return None


def label_of(model: type[BaseModel], field: str, language: str | None = None) -> Label | None:
    """The label and hint of *field* on *model*: its own entry, else the one of the base class that
    declares the field — in French when *language* is French and the entry has its French."""
    owner = _owner_of(model, field)
    if owner is None:
        return None
    english = LABELS[owner][field]
    if is_french(language):
        return LABELS_FR.get(owner, {}).get(field) or english
    return english


def title_of(model: type[BaseModel], field: str, language: str | None = None) -> str | None:
    """The label of a field, for a message that names it (a refused save)."""
    entry = label_of(model, field, language)
    return entry[0] if entry else None


def _plain(text: str) -> str:
    return " ".join((text or "").split())


def apply_labels(schema: dict[str, Any], root: type[BaseModel], language: str | None = None) -> dict[str, Any]:
    """Write the catalogue into the JSON schema of *root* (and of the models under ``$defs``):
    each property gets its label as ``title`` and its short sentence as ``description``, in
    *language* (French when it starts with ``fr``, else English); what the model itself says moves
    to ``x_more`` when it is the longer text (examples, rules, notation) — in English, as written.
    Returns *schema*."""
    models = _models_of(root)

    def label(node: dict[str, Any], model: type[BaseModel] | None) -> None:
        if model is None:
            return
        for name, prop in (node.get("properties") or {}).items():
            english = label_of(model, name)
            if english is None or not isinstance(prop, dict):
                continue
            title, hint = label_of(model, name, language) or english
            long_text = _plain(str(prop.get("description") or ""))
            prop["title"] = title
            prop["description"] = hint
            # "more" only where the model really says more: a second sentence, an example, a rule —
            # measured against the English hint, so both languages show the same "more"
            if len(long_text) > max(MORE_FROM, len(english[1]) * 3 // 2):
                prop["x_more"] = long_text

    label(schema, root)
    for name, node in (schema.get("$defs") or {}).items():
        if isinstance(node, dict):
            label(node, models.get(name))
    return schema


_NOTATION = re.compile(r"``|`|\[\w+(\.\w+)*\]|\$\{|#[A-Z_.]+#|\bF\d{4,5}\b")


#: Models whose editor is drawn by hand (its words in the locales), with a few fields named here all the same —
#: the words a refused save or a generated hint uses (:func:`title_of`). Checked for the fields they name only.
_NAMED_ONLY = ("liberty.connectors.config:ApiConnectorConfig",)


def _named_only() -> list[type[BaseModel]]:
    import importlib

    out: list[type[BaseModel]] = []
    for ref in _NAMED_ONLY:
        module, _, name = ref.partition(":")
        out.append(getattr(importlib.import_module(module), name))
    return out


def problems_in(roots: list[type[BaseModel]]) -> list[str]:
    """What the catalogue lacks or says badly for the forms built from *roots* — one line each.
    Empty when every field has a label and one short sentence in plain words."""
    found: list[str] = []
    models: dict[str, type[BaseModel]] = {}
    for root in roots:
        _models_of(root, models)
    # a model whose editor is drawn by hand: only the fields it names are checked, as words a message may use
    named = {cls.__name__: cls for cls in _named_only() if cls.__name__ not in models}
    checked = [(cls_name, model, list(model.model_fields)) for cls_name, model in models.items()]
    checked += [(cls_name, model, [f for f in LABELS.get(cls_name, {}) if f in model.model_fields]) for cls_name, model in named.items()]
    for cls_name, model, fields_of in checked:
        for field in fields_of:
            owner = _owner_of(model, field)
            if owner is None:
                found.append(f"{cls_name}.{field}: no entry in liberty/field_labels.py")
                continue
            french = LABELS_FR.get(owner, {}).get(field)
            if french is None:
                found.append(f"{cls_name}.{field}: no French entry (LABELS_FR[{owner!r}])")
            for tag, entry in (("", LABELS[owner][field]), (" (fr)", french)):
                if entry is None:
                    continue
                title, hint = entry
                where = f"{cls_name}.{field}{tag}"
                if not title.strip() or len(title) > MAX_LABEL:
                    found.append(f"{where}: the label must be 1 to {MAX_LABEL} characters ({len(title)})")
                if not hint.strip() or len(hint) > MAX_HINT:
                    found.append(f"{where}: the hint must be 1 to {MAX_HINT} characters ({len(hint)})")
                if not hint.rstrip().endswith((".", "…", ")")):
                    found.append(f"{where}: the hint is a sentence, it ends with a full stop")
                for text in (title, hint):
                    if _NOTATION.search(text):
                        found.append(f"{where}: file notation or a code in {text!r}")
    # a French entry says what an English one says: never a class or a field of its own
    for cls_name, fields in LABELS_FR.items():
        for field in fields:
            if field not in LABELS.get(cls_name, {}):
                found.append(f"{cls_name}.{field} (fr): no English entry beside it")
    # an entry nothing uses is a field that was renamed or removed
    for cls_name, fields in LABELS.items():
        model = models.get(cls_name) or named.get(cls_name)
        owners = [m for m in models.values() if any(c.__name__ == cls_name for c in m.__mro__)]
        if model is None and not owners:
            found.append(f"{cls_name}: no such model in the forms")
            continue
        for field in fields:
            if not any(field in m.model_fields for m in owners or [model]):
                found.append(f"{cls_name}.{field}: no such field")
    return found

"""Every field of the forms built from the configuration models has a label in business words and
one short sentence of help (:mod:`liberty.field_labels`) — and the builders receive them."""

from __future__ import annotations

from fastapi.testclient import TestClient

from liberty.actions.config import SharedActionsFile
from liberty.connectors.config import ColumnHint, PoolConfig, SqlConnectorConfig
from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile
from liberty.field_labels import (
    LABELS,
    LABELS_FR,
    MAX_HINT,
    MAX_LABEL,
    apply_labels,
    is_french,
    label_of,
    problems_in,
    title_of,
)
from liberty.menus.config import MenusFile
from liberty.screens.config import RunQueryAction, ScreensFile
from tests.test_web_admin import _h, env  # noqa: F401 — the app fixture

# The models whose forms the builders draw from the schema (``GET /admin/config/schema`` labels
# exactly these): pools, SQL connectors, the dictionary, menus, screens, shared services.
FORM_ROOTS = [PoolConfig, SqlConnectorConfig, DictionaryFile, MenusFile, ScreensFile, SharedActionsFile]


def test_every_field_of_the_generated_forms_has_a_label_and_a_short_hint() -> None:
    # A field added to one of these models needs its entry: a label a consultant understands
    # ("Dictionary item", not "Dd") and one sentence, without file notation or codes.
    assert problems_in(FORM_ROOTS) == []


def test_the_labels_are_business_words_not_field_names() -> None:
    assert title_of(ColumnHint, "dd") == "Dictionary item"
    assert title_of(ColumnHint, "rules") == "Kind of field"
    assert title_of(ColumnHint, "rules_values") == "List or source"
    assert title_of(ColumnHint, "disable_on_add") == "Read only when adding"
    assert title_of(DictionaryEntry, "rules_values") == "List or source"


def test_a_model_inherits_the_entries_of_its_bases() -> None:
    # every action has an id and a label: said once, on the base class
    assert "id" not in LABELS["RunQueryAction"]
    assert label_of(RunQueryAction, "id") == LABELS["_ActionBase"]["id"]
    assert label_of(RunQueryAction, "query") == LABELS["RunQueryAction"]["query"]
    assert label_of(RunQueryAction, "no_such_field") is None


def test_the_schema_the_builders_receive_carries_them() -> None:
    schema = apply_labels(ScreensFile.model_json_schema(), ScreensFile)
    column = schema["$defs"]["ColumnHint"]["properties"]
    assert column["dd"]["title"] == "Dictionary item"
    assert column["dd"]["description"] == LABELS["ColumnHint"]["dd"][1]
    # what the model itself says is kept, behind "more"
    assert column["dd"]["x_more"].startswith("Inherit label / format / rule from this dictionary entry.")
    assert len(column["write_when"]["description"]) <= MAX_HINT < len(column["write_when"]["x_more"])
    # nothing else of the schema moved: types, groups and pickers are the model's
    assert column["dd"].get("x_enum_ref") == ColumnHint.model_json_schema()["properties"]["dd"].get("x_enum_ref")
    assert set(column) == set(ColumnHint.model_json_schema()["properties"])


def test_no_more_when_the_model_says_nothing_longer() -> None:
    schema = apply_labels(MenusFile.model_json_schema(), MenusFile)
    assert "x_more" not in schema["$defs"]["AppMenu"]["properties"]["label"]     # the model has no description
    assert schema["$defs"]["AppMenu"]["properties"]["label"]["title"] == "Application name"


def test_the_root_model_is_labelled_too() -> None:
    schema = apply_labels(PoolConfig.model_json_schema(), PoolConfig)
    assert schema["properties"]["url"]["title"] == "Address"
    assert schema["properties"]["trim_strings"]["title"] == "Trim trailing spaces"


# ── French ───────────────────────────────────────────────────────────────────────────────────


def test_every_entry_has_its_french_within_the_same_limits() -> None:
    # the same classes and fields in both catalogues (problems_in checks the French as the English)
    assert {c: set(f) for c, f in LABELS_FR.items()} == {c: set(f) for c, f in LABELS.items()}
    for cls_name, fields in LABELS_FR.items():
        for field, (title, hint) in fields.items():
            assert 0 < len(title) <= MAX_LABEL, (cls_name, field, title)
            assert 0 < len(hint) <= MAX_HINT, (cls_name, field, hint)


def test_the_language_picks_the_catalogue() -> None:
    assert title_of(ColumnHint, "multiple", "fr") == "Plusieurs codes"
    assert title_of(ColumnHint, "multiple", "fr-FR") == "Plusieurs codes"
    assert title_of(ColumnHint, "multiple", "en") == "Several codes"
    assert title_of(ColumnHint, "multiple", None) == "Several codes"
    assert title_of(ColumnHint, "multiple", "de") == "Several codes"       # no German: English
    # an inherited entry is inherited in French too
    assert label_of(RunQueryAction, "visible_when", "fr") == LABELS_FR["_ActionBase"]["visible_when"]
    assert is_french("FR") and not is_french("") and not is_french(None)


def test_an_entry_without_its_french_falls_back_to_the_english(monkeypatch) -> None:
    monkeypatch.setitem(LABELS_FR, "ColumnHint", {k: v for k, v in LABELS_FR["ColumnHint"].items() if k != "help"})
    assert label_of(ColumnHint, "help", "fr") == LABELS["ColumnHint"]["help"]
    assert any("ColumnHint.help: no French entry" in p for p in problems_in([ScreensFile]))


def test_the_schema_in_french() -> None:
    schema = apply_labels(ScreensFile.model_json_schema(), ScreensFile, "fr")
    screen = schema["$defs"]["Screen"]["properties"]
    assert screen["reader"]["title"] == "Vue Lecture"
    assert screen["period_columns"]["title"] == "Période en haut"
    assert screen["reader"]["description"] == LABELS_FR["Screen"]["reader"][1]
    column = schema["$defs"]["ColumnHint"]["properties"]
    assert column["help"]["title"] == "Aide"
    # the model's own long text stays as written (English), and shows in both languages alike
    english = apply_labels(ScreensFile.model_json_schema(), ScreensFile, "en")["$defs"]["ColumnHint"]["properties"]
    assert column["dd"]["x_more"] == english["dd"]["x_more"]
    assert {n for n, p in column.items() if "x_more" in p} == {n for n, p in english.items() if "x_more" in p}
    pool = apply_labels(PoolConfig.model_json_schema(), PoolConfig, "fr")["properties"]
    assert pool["verify_ssl"]["title"] == "Vérifier le certificat du serveur"
    assert pool["signing_key"]["title"] == "Clé de signature"


def test_the_route_answers_in_the_language_asked(env) -> None:  # noqa: F811 — the app fixture
    app, _, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        fr = client.get("/admin/config/schema", headers={**h, "X-Liberty-Lang": "fr"}).json()
        en = client.get("/admin/config/schema", headers={**h, "X-Liberty-Lang": "en"}).json()
    assert fr["pool"]["properties"]["verify_ssl"]["title"] == "Vérifier le certificat du serveur"
    assert en["pool"]["properties"]["verify_ssl"]["title"] == "Check the server's certificate"
    assert fr["screens"]["$defs"]["ColumnHint"]["properties"]["multiple"]["title"] == "Plusieurs codes"
    assert fr["actions"]["$defs"]["SharedAction"]["properties"]["steps"]["title"] == "Étapes"


def test_a_hand_drawn_editor_may_name_a_few_fields() -> None:
    # the API connector's editor is drawn by hand: the catalogue names only the fields a message needs, checked all the same
    from liberty.connectors.config import ApiConnectorConfig

    assert title_of(ApiConnectorConfig, "acting_user_all") == "Every call as the signed-in user"
    assert title_of(ApiConnectorConfig, "acting_user_all", "fr") == "Tout appel au nom de l’utilisateur"
    assert title_of(ApiConnectorConfig, "acting_user_skip_roles", "fr") == "Jamais nommés : ces rôles"
    assert not [p for p in problems_in(FORM_ROOTS) if p.startswith("ApiConnectorConfig")]

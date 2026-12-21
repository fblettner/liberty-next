"""``liberty.config_merge`` — the additive, provenance-aware merge of a shipped configuration
into the operator's live one (the rule set of liberty-apps install / Package & Deploy)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import tomli_w

from liberty.config_merge import (
    BUNDLED_DIR,
    enumerate_entities,
    flatten,
    merge_config_dir,
    merge_file,
    merge_jobs,
    resolve_path,
)


def _toml(s: str) -> dict:
    return tomllib.loads(s)


# ── the rule matrix on screens.toml ──────────────────────────────────────────────────────────
PREV = _toml("""
[screens.app.users]
label = "Users"
read_query = "users_get"
[screens.app.roles]
label = "Roles"
read_query = "roles_get"
[screens.app.legacy]
label = "Legacy"
read_query = "legacy_get"
[screens.app.old_dropped]
label = "Old"
read_query = "old_get"
""")
LIVE = _toml("""
[screens.app.users]
label = "Users"
read_query = "users_get"
[screens.app.roles]
label = "Roles (ours)"
read_query = "roles_get"
[screens.app.legacy]
label = "Legacy"
read_query = "legacy_get"
override = true
[screens.app.old_dropped]
label = "Old"
read_query = "old_get"
[screens.app.mine]
label = "Customer screen"
read_query = "mine_get"
[screens.app.gone_but_edited]
label = "edited"
read_query = "x"
""")
WHEEL = _toml("""
[screens.app.users]
label = "Users v2"
read_query = "users_get"
auto_load = true
[screens.app.roles]
label = "Roles v2"
read_query = "roles_get"
[screens.app.legacy]
label = "Legacy v2"
read_query = "legacy_get"
[screens.app.brand_new]
label = "New in this release"
read_query = "new_get"
""")
PREV2 = json.loads(json.dumps(PREV))
PREV2["screens"]["app"]["gone_but_edited"] = {"label": "shipped", "read_query": "x"}


def test_rule_matrix_with_snapshot() -> None:
    merged, rep = merge_file("screens.toml", WHEEL, LIVE, PREV2)
    s = merged["screens"]["app"]
    assert rep.added == ["screen/app: brand_new"] and "brand_new" in s
    assert rep.refreshed == ["screen/app: users"] and s["users"]["label"] == "Users v2" and s["users"]["auto_load"] is True
    assert rep.kept_modified == ["screen/app: roles"] and s["roles"]["label"] == "Roles (ours)"
    assert rep.kept_override == ["screen/app: legacy"] and s["legacy"]["label"] == "Legacy"
    assert rep.removed == ["screen/app: old_dropped"] and "old_dropped" not in s
    assert rep.kept_withdrawn == ["screen/app: gone_but_edited"] and "gone_but_edited" in s
    assert rep.kept_custom == ["screen/app: mine"] and "mine" in s
    assert rep.unchanged == 0 and rep.had_snapshot and rep.changed


def test_force_vendor_takes_modified_but_not_override() -> None:
    merged, rep = merge_file("screens.toml", WHEEL, LIVE, PREV2, force_vendor=True)
    s = merged["screens"]["app"]
    assert rep.refreshed_forced == ["screen/app: roles"] and s["roles"]["label"] == "Roles v2"
    assert rep.kept_override == ["screen/app: legacy"] and s["legacy"]["label"] == "Legacy"
    assert rep.kept_modified == []


def test_without_snapshot_modified_entities_are_kept_and_nothing_removed() -> None:
    merged, rep = merge_file("screens.toml", WHEEL, LIVE, None)
    s = merged["screens"]["app"]
    assert not rep.had_snapshot
    # users differs from the wheel and we can't tell whether the operator touched it → kept
    assert set(rep.kept_modified) == {"screen/app: users", "screen/app: roles"}
    assert s["users"]["label"] == "Users"
    assert rep.removed == [] and "old_dropped" in s  # unknown provenance → never deleted
    assert set(rep.kept_custom) == {"screen/app: old_dropped", "screen/app: mine", "screen/app: gone_but_edited"}
    assert rep.added == ["screen/app: brand_new"]


def test_unchanged_is_counted_not_rewritten() -> None:
    merged, rep = merge_file("screens.toml", LIVE, LIVE, LIVE)
    assert rep.unchanged == 5 and rep.kept_override == ["screen/app: legacy"] and not rep.changed and merged == LIVE


def test_no_live_file_takes_the_wheel() -> None:
    merged, rep = merge_file("screens.toml", WHEEL, None, None)
    assert merged == WHEEL and len(rep.added) == 4


# ── connectors.toml: pools + secrets ─────────────────────────────────────────────────────────
C_WHEEL = _toml("""
[pools.jde]
url = "oracle+oracledb://jde@stub/?service_name=STUB"
password = ""
[pools.newpool]
url = "postgresql+asyncpg://x@stub/new"
password = ""
[connectors.ais]
type = "api"
base_url = ""
auth_password = ""
[connectors.jde]
type = "sql"
pool = "jde"
[[connectors.jde.queries]]
name = "new_get"
sql = "SELECT 2"
""")
C_LIVE = _toml("""
[pools.default]
url = "postgresql+asyncpg://liberty@pg/liberty"
password = "ENC:default"
[pools.jde]
url = "oracle+oracledb://jde@REAL/?service_name=PROD"
password = "ENC:jde"
[pools.jde.dblinks]
SY = "@PROD"
[connectors.ais]
type = "api"
base_url = "https://jde.customer/jderest"
auth_password = "ENC:api"
[connectors.jde]
type = "sql"
pool = "jde"
[connectors.mine]
type = "sql"
pool = "default"
[[connectors.mine.queries]]
name = "custom_get"
sql = "SELECT 1"
""")
C_PREV = _toml("""
[pools.jde]
url = "oracle+oracledb://jde@stub/?service_name=STUB"
password = ""
[connectors.ais]
type = "api"
base_url = ""
auth_password = ""
[connectors.jde]
type = "sql"
pool = "jde"
""")


def test_connectors_pools_are_the_live_ones_and_secrets_survive() -> None:
    merged, rep = merge_file("connectors.toml", C_WHEEL, C_LIVE, C_PREV)
    pools = merged["pools"]
    assert pools["default"]["password"] == "ENC:default"                   # not in the wheel at all
    assert pools["jde"]["url"].endswith("REAL/?service_name=PROD") and pools["jde"]["dblinks"] == {"SY": "@PROD"}
    assert pools["newpool"]["password"] == ""                               # wheel-only pool arrives as a stub
    assert "pool: newpool" in rep.added and rep.pools_kept == 2
    # ais unchanged since the shipment once secrets are considered → equal to the wheel too → unchanged
    assert merged["connectors"]["ais"]["auth_password"] == "ENC:api" and merged["connectors"]["ais"]["base_url"].startswith("https://")
    # jde untouched → refreshed: the new query lands
    assert "connector: jde" in rep.refreshed and merged["connectors"]["jde"]["queries"][0]["name"] == "new_get"
    assert "connector: mine" in rep.kept_custom and merged["connectors"]["mine"]["queries"][0]["name"] == "custom_get"
    assert rep.kept_modified == []


def test_connectors_without_snapshot_take_vendor_structure_but_keep_secrets() -> None:
    merged, rep = merge_file("connectors.toml", C_WHEEL, C_LIVE, None)
    assert "connector: jde" in rep.refreshed and merged["connectors"]["jde"]["queries"][0]["name"] == "new_get"
    assert merged["connectors"]["ais"]["auth_password"] == "ENC:api"
    assert merged["pools"]["default"]["password"] == "ENC:default" and "connector: mine" in rep.kept_custom
    assert rep.kept_modified == []


def test_env_placeholders_are_filled_from_the_live_file() -> None:
    """The wheel ships install-specific hosts / users / the TLS switch as `${VAR}` or
    `${VAR:-default}`; a concrete live value wins (a boolean too), a live placeholder is left alone,
    and a literal vendor value still lands."""
    wheel = _toml('[connectors.ais]\ntype = "api"\nbase_url = "${JDE_AIS_URL}"\nverify_ssl = true\nauth_password = ""\n[connectors.x]\ntype = "api"\nbase_url = "${X_URL:-http://x}"\n')
    live = _toml('[connectors.ais]\ntype = "api"\nbase_url = "https://jde.customer/jderest"\nverify_ssl = false\nauth_password = "ENC:api"\n[connectors.x]\ntype = "api"\nbase_url = "http://real"\n')
    merged, rep = merge_file("connectors.toml", wheel, live, None)
    ais = merged["connectors"]["ais"]
    assert ais["base_url"] == "https://jde.customer/jderest" and ais["auth_password"] == "ENC:api"
    assert ais["verify_ssl"] is True                       # a real vendor change still lands
    assert merged["connectors"]["x"]["base_url"] == "http://real"          # a reference with a default is the install's too
    assert rep.secrets_restored == 2                   # x: restored, then equal to the live one (unchanged)
    merged, _ = merge_file("connectors.toml", wheel, _toml('[connectors.ais]\ntype = "api"\nbase_url = "${AIS_PROD_URL}"\n'), None)
    assert merged["connectors"]["ais"]["base_url"] == "${AIS_PROD_URL}"   # the install's own reference (several AIS) wins


def test_connectors_blanked_secret_restored_on_refresh() -> None:
    wheel = json.loads(json.dumps(C_WHEEL))
    wheel["connectors"]["ais"]["timeout"] = 30  # a real change on a secret-bearing connector
    merged, rep = merge_file("connectors.toml", wheel, C_LIVE, C_PREV)
    ais = merged["connectors"]["ais"]
    assert "connector: ais" in rep.refreshed and ais["timeout"] == 30
    assert ais["auth_password"] == "ENC:api" and ais["base_url"] == "https://jde.customer/jderest"
    assert rep.secrets_restored == 2



def test_api_environment_binding_is_the_installs() -> None:
    """`pool` + `targets` (one AIS per JDE environment) are set by the install: an upgrade keeps them,
    still brings the vendor's new endpoints, and --force-config doesn't drop them either."""
    targets = {"jde_dev": {"base_url": "https://ais-dev/jderest", "auth_password": "ENC:dev"}}
    live = json.loads(json.dumps(C_LIVE))
    live["connectors"]["ais"].update(pool="jde", targets=targets)
    wheel = json.loads(json.dumps(C_WHEEL))
    wheel["connectors"]["ais"]["timeout"] = 30
    for force in (False, True):
        merged, rep = merge_file("connectors.toml", wheel, live, C_PREV, force_vendor=force)
        ais = merged["connectors"]["ais"]
        assert "connector: ais" in rep.refreshed and ais["timeout"] == 30           # untouched otherwise → refreshed
        assert ais["pool"] == "jde" and ais["targets"] == targets
        assert ais["auth_password"] == "ENC:api"
    merged, rep = merge_file("connectors.toml", C_WHEEL, live, C_PREV)
    assert "connector: ais" not in rep.kept_modified and merged["connectors"]["ais"]["targets"] == targets

# ── menus: header + items by id, order kept, new appended ────────────────────────────────────
M_PREV = _toml("""
[menus.app]
label = "App"
[[menus.app.items]]
id = "a"
label = "A"
type = "folder"
[[menus.app.items]]
id = "b"
label = "B"
type = "folder"
""")
M_LIVE = _toml("""
[menus.app]
label = "App"
home = "dash1"
[[menus.app.items]]
id = "b"
label = "B"
type = "folder"
[[menus.app.items]]
id = "a"
label = "A renamed"
type = "folder"
[[menus.app.items]]
id = "custom"
label = "Mine"
type = "folder"
""")
M_WHEEL = _toml("""
[menus.app]
label = "App v2"
[[menus.app.items]]
id = "a"
label = "A v2"
type = "folder"
[[menus.app.items]]
id = "b"
label = "B v2"
type = "folder"
[[menus.app.items]]
id = "c"
label = "C"
type = "folder"
[menus.other]
label = "Other app"
[[menus.other.items]]
id = "o1"
label = "O1"
type = "folder"
""")


def test_menus_merge_keeps_order_home_and_custom_items() -> None:
    merged, rep = merge_file("menus.toml", M_WHEEL, M_LIVE, M_PREV)
    app = merged["menus"]["app"]
    # the operator moved an entry (b before a): his order is kept, and the new entry goes after the one it follows in the shipment
    assert [it["id"] for it in app["items"]] == ["b", "c", "a", "custom"] and rep.reordered == []
    assert app["items"][0]["label"] == "B v2"                                # untouched → refreshed
    assert app["items"][2]["label"] == "A renamed"                            # modified → kept
    assert "menu_item/app: a" in rep.kept_modified and "menu_item/app: custom" in rep.kept_custom
    assert "menu_app: app" in rep.kept_modified and app["home"] == "dash1"  # header changed (home) → kept
    assert merged["menus"]["other"]["items"][0]["id"] == "o1" and "menu_app: other" in rep.added



def _menu(*ids: str | tuple[str, str]) -> dict:
    """A menu `app` whose entries are *ids* — an id, or (id, parent)."""
    return {"menus": {"app": {"label": "App", "items": [
        {"id": i, "label": i.upper(), "type": "folder"} if isinstance(i, str) else {"id": i[0], "label": i[0].upper(), "type": "screen", "target": i[0], "parent": i[1]}
        for i in ids]}}}


def _order(wheel: dict, live: dict, prev: dict | None) -> tuple[list[str], list[str]]:
    merged, rep = merge_file("menus.toml", wheel, live, prev)
    return [it["id"] for it in merged["menus"]["app"]["items"]], rep.reordered


def test_a_menu_nobody_moved_takes_the_shipments_order() -> None:
    prev = _menu("a", "b", "c")
    # a new entry lands where it was put, and a reorder that is shipped is applied
    assert _order(_menu("c", "a", "new", "b"), _menu("a", "b", "c"), prev) == (["c", "a", "new", "b"], ["menu_app: app"])
    # the customer's own entry stays after the one it followed; an entry he removed... is added back like any new one
    assert _order(_menu("a", "new", "b", "c"), _menu("a", "b", "mine", "c"), prev) == (["a", "new", "b", "mine", "c"], ["menu_app: app"])
    assert _order(_menu("a", "b", "c"), _menu("first", "a", "b", "c"), prev) == (["first", "a", "b", "c"], [])      # nothing to move
    # an entry the shipment withdrew goes; the order of the rest is the shipment's
    assert _order(_menu("c", "a"), _menu("a", "b", "c"), prev) == (["c", "a"], ["menu_app: app"])


def test_a_menu_the_operator_reordered_keeps_his_order() -> None:
    prev = _menu("a", "b", "c")
    live = _menu("c", "b", "a")                                                           # he moved entries
    assert _order(_menu("a", "b", "c"), live, prev) == (["c", "b", "a"], [])               # a shipped order does not undo his
    # a new entry: after the one it follows in the shipment, among those of its own folder
    wheel = _menu("a", ("a1", "a"), ("a2", "a"), "b", ("b1", "b"), "c")
    live = _menu("c", "b", ("b1", "b"), "a", ("a1", "a"))
    prev = _menu("a", ("a1", "a"), "b", ("b1", "b"), "c")
    assert _order(wheel, live, prev) == (["c", "b", "b1", "a", "a1", "a2"], [])
    # the first entry of a folder goes right after its folder; a new folder with nothing before it, at the end
    wheel = _menu("z", ("z1", "z"), "a", ("a0", "a"), ("a1", "a"), "b", "c")
    assert _order(wheel, _menu("c", "b", "a", ("a1", "a")), _menu("a", ("a1", "a"), "b", "c")) == (["c", "b", "a", "a0", "a1", "z", "z1"], [])


def test_forcing_the_shipment_takes_its_order_too() -> None:
    merged, rep = merge_file("menus.toml", _menu("a", "b", "c"), _menu("c", "b", "a"), _menu("a", "b", "c"), force_vendor=True)
    assert [it["id"] for it in merged["menus"]["app"]["items"]] == ["a", "b", "c"] and rep.reordered == ["menu_app: app"]


def test_without_a_previous_shipment_the_installed_order_is_kept() -> None:
    assert _order(_menu("a", "new", "b"), _menu("b", "a"), None) == (["b", "a", "new"], [])


def test_an_order_only_change_is_written() -> None:
    _merged, rep = merge_file("menus.toml", _menu("b", "a"), _menu("a", "b"), _menu("a", "b"))
    assert rep.changed and not (rep.added or rep.refreshed or rep.removed)


# ── dictionary: scopes + top-level settings ──────────────────────────────────────────────────
def test_dictionary_scopes_and_settings() -> None:
    wheel = _toml('default_language = "en"\n[entries.A]\nlabel = "A"\n[connectors.app.entries.B]\nlabel = "B"\n[lookups.l1]\nquery = "q"\nvalue = "v"\nlabel = "l"\n')
    live = _toml('default_language = "fr"\n[entries.A]\nlabel = "A"\n')
    merged, rep = merge_file("dictionary.toml", wheel, live, None)
    assert merged["default_language"] == "fr"                       # the operator's setting wins
    assert merged["connectors"]["app"]["entries"]["B"]["label"] == "B" and "entry/app: B" in rep.added
    assert "lookup/shared: l1" in rep.added and rep.unchanged == 1


def test_enumeration_covers_every_file() -> None:
    assert dict(flatten(_toml('[actions.x]\nlabel = "x"\n'), "actions.toml")) == {("action", "x"): {"label": "x"}}
    assert resolve_path("chart/app", "c1", "charts.toml") == (["charts", "app"], "c1")
    assert resolve_path("dashboard/app", "d1", "dashboards.toml") == (["dashboards", "app"], "d1")
    assert resolve_path("sequence/app", "1", "dictionary.toml") == (["connectors", "app", "sequences"], "1")
    kinds = {k for k, _ in enumerate_entities(M_WHEEL, "menus.toml")}
    assert kinds == {"menu_app", "menu_item/app", "menu_item/other"}


# ── directory level ──────────────────────────────────────────────────────────────────────────
def _write(d: Path, files: dict[str, str | bytes]) -> None:
    for rel, body in files.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body if isinstance(body, bytes) else body.encode())


def test_merge_config_dir_end_to_end(tmp_path: Path) -> None:
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    _write(wheel, {
        "screens.toml": tomli_w.dumps(WHEEL), "theme.toml": "[theme]\nname = \"vendor\"\n",
        "presets/jde/address_book.toml": "a = 1\n", "presets/jde/new_preset.toml": "n = 1\n",
        "nomasx1-reference.tar.gz": b"v2",
    })
    _write(live, {
        "screens.toml": tomli_w.dumps(LIVE), "theme.toml": "[theme]\nname = \"customer\"\n",
        "presets/jde/address_book.toml": "a = 1\nmine = true\n",
        "nomasx1-reference.tar.gz": b"v1",
        f"{BUNDLED_DIR}/screens.toml": tomli_w.dumps(PREV2),
        f"{BUNDLED_DIR}/nomasx1-reference.tar.gz": b"v1",
    })
    # dry run: a plan, nothing written
    plan = merge_config_dir(wheel, live, dry_run=True, version="7.0.58")
    assert plan.dry_run and plan.snapshot_dir is None
    assert tomllib.loads((live / "screens.toml").read_text()) == LIVE
    assert (live / "theme.toml").read_text().endswith('"customer"\n')
    text = plan.format_plan()
    assert "dry run" in text and "+ screen/app: brand_new" in text and "! kept, changed locally" in text
    assert "presets/jde/new_preset.toml" in plan.copied and "theme.toml" in plan.preserved
    assert "presets/jde/address_book.toml" in plan.preserved          # customer edited a preset → kept
    assert "nomasx1-reference.tar.gz" in plan.refreshed_files        # identical to the previous shipment → refreshed
    assert not (live / "presets/jde/new_preset.toml").exists()

    rep = merge_config_dir(wheel, live, version="7.0.58")
    s = tomllib.loads((live / "screens.toml").read_text())["screens"]["app"]
    assert "brand_new" in s and s["users"]["label"] == "Users v2" and s["roles"]["label"] == "Roles (ours)"
    assert "old_dropped" not in s and "mine" in s
    assert (live / "theme.toml").read_text().endswith('"customer"\n')
    assert (live / "presets/jde/new_preset.toml").read_text() == "n = 1\n"
    assert (live / "presets/jde/address_book.toml").read_text() == "a = 1\nmine = true\n"
    assert (live / "nomasx1-reference.tar.gz").read_bytes() == b"v2"
    # the shipment is now the snapshot
    snap = live / BUNDLED_DIR
    assert tomllib.loads((snap / "screens.toml").read_text()) == WHEEL
    assert json.loads((snap / "manifest.json").read_text())["version"] == "7.0.58"
    assert rep.needs_review == ["screens.toml — screen/app: roles", "screens.toml — screen/app: gone_but_edited"]
    # second run: nothing to do
    again = merge_config_dir(wheel, live, version="7.0.58")
    assert not any(f.changed for f in again.files) and again.copied == [] and again.refreshed_files == []


def test_merge_config_dir_fresh_install(tmp_path: Path) -> None:
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    _write(wheel, {"screens.toml": tomli_w.dumps(WHEEL), "theme.toml": "[theme]\n", "presets/x.toml": "x = 1\n"})
    rep = merge_config_dir(wheel, live, version="1")
    assert tomllib.loads((live / "screens.toml").read_text()) == WHEEL
    assert sorted(rep.copied) == ["presets/x.toml", "theme.toml"]
    assert len(rep.files[0].added) == 4


def test_invalid_live_toml_is_reported_not_crashed(tmp_path: Path) -> None:
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    _write(wheel, {"screens.toml": tomli_w.dumps(WHEEL)})
    _write(live, {"screens.toml": "this is = not toml ["})
    rep = merge_config_dir(wheel, live)
    assert rep.errors and "screens.toml" in rep.errors[0] and rep.files == []
    assert (live / "screens.toml").read_text() == "this is = not toml ["


# ── nomaflow jobs ────────────────────────────────────────────────────────────────────────────
def _job(jid: str, steps: list[str], **kw) -> dict:
    return {"id": jid, "steps": [{"type": "python", "name": n, "callable": "m:f"} for n in steps], **kw}


def test_jobs_operator_fields_survive_a_product_change() -> None:
    """The operator scheduled and enabled a job and set its application; the product adds a step:
    the step lands, the schedule / enabled / preset / param value stay, a new param comes in."""
    from liberty.config_merge import merge_jobs
    prev = {"jobs": [_job("collect", ["A"], enabled=False, params={"apps_id": 1})]}
    live = {"meta": {"retention": {"days": 7}}, "jobs": [_job(
        "collect", ["A"], enabled=True, schedule="0 2 * * *", params={"apps_id": 3},
        presets=[{"name": "p", "step_enabled": {"A": False}}])]}
    wheel = {"meta": {"retention": {"days": 30}}, "jobs": [_job("collect", ["A", "B"], enabled=False, params={"apps_id": 1, "lang": "fr"})]}
    merged, rep = merge_jobs(wheel, live, prev)
    j = merged["jobs"][0]
    assert [s["name"] for s in j["steps"]] == ["A", "B"]
    assert j["schedules"] == [{"name": "collect", "schedule": "0 2 * * *", "enabled": True}] and j["presets"] == [{"name": "p", "step_enabled": {"A": False}}]
    assert j["params"] == {"apps_id": 3, "lang": "fr"}
    assert merged["meta"] == {"retention": {"days": 7}}                    # the live policies win
    assert rep.refreshed == ["job: collect"] and any("kept your" in n for n in rep.notes)



def test_jobs_steps_turned_off_by_the_operator_survive() -> None:
    """``disabled_steps`` (the LDAP step of an install without LDAP) is the operator's: kept across an
    upgrade that changes the job's steps, and it never makes the job look changed locally."""
    from liberty.config_merge import merge_jobs
    prev = {"jobs": [_job("collect", ["A", "LDAP"])]}
    live = {"jobs": [_job("collect", ["A", "LDAP"], disabled_steps=["LDAP"])]}
    wheel = {"jobs": [_job("collect", ["A", "LDAP", "B"])]}
    merged, rep = merge_jobs(wheel, live, prev)
    j = merged["jobs"][0]
    assert [s["name"] for s in j["steps"]] == ["A", "LDAP", "B"] and j["disabled_steps"] == ["LDAP"]
    assert rep.refreshed == ["job: collect"]

def test_jobs_vendor_defaults_move_when_the_operator_never_touched_them() -> None:
    from liberty.config_merge import merge_jobs
    prev = {"jobs": [_job("r", ["A"], schedule="0 6 1 * *")]}
    live = {"jobs": [_job("r", ["A"], schedule="0 6 1 * *")]}
    wheel = {"jobs": [_job("r", ["A"], schedule="0 7 1 * *")]}
    merged, _ = merge_jobs(wheel, live, prev)
    assert merged["jobs"][0]["schedules"] == [{"name": "r", "schedule": "0 7 1 * *", "enabled": True}]


def test_jobs_withdrawn_custom_override_and_edited_steps() -> None:
    from liberty.config_merge import merge_jobs
    prev = {"jobs": [_job("old", ["A"]), _job("edited", ["A"]), _job("forked", ["A"])]}
    live = {"jobs": [
        _job("old", ["A"], schedule="*/5 * * * *"),            # withdrawn, only scheduled → removed
        _job("edited", ["A", "MINE"]),                          # operator changed the steps → kept
        _job("forked", ["X"], override=True),                   # the operator's fork → kept
        _job("mine", ["A"]),                                    # never shipped → custom, kept
    ]}
    wheel = {"jobs": [_job("edited", ["A", "B"]), _job("forked", ["A", "B"]), _job("new", ["A"])]}
    merged, rep = merge_jobs(wheel, live, prev)
    ids = [j["id"] for j in merged["jobs"]]
    assert ids == ["edited", "forked", "new", "mine"]
    assert rep.removed == ["job: old"] and rep.kept_modified == ["job: edited"]
    assert rep.kept_override == ["job: forked"] and rep.kept_custom == ["job: mine"] and rep.added == ["job: new"]
    forced, frep = merge_jobs(wheel, live, prev, force_vendor=True)
    assert [s["name"] for s in forced["jobs"][0]["steps"]] == ["A", "B"] and frep.refreshed_forced == ["job: edited"]


def test_jobs_without_a_previous_shipment_and_presets_of_removed_steps() -> None:
    """First upgrade with this merge: no snapshot. The live operator fields still win, the steps
    come from the wheel, a job absent from the wheel is kept (it may be the operator's), and a
    preset entry naming a step that no longer exists is dropped (the job would not load)."""
    from liberty.config_merge import merge_jobs
    live = {"jobs": [_job("c", ["A", "GONE"], schedule="0 1 * * *", presets=[{"name": "p", "step_enabled": {"GONE": False, "A": True}}]), _job("legacy", ["A"])]}
    wheel = {"jobs": [_job("c", ["A", "B"])]}
    merged, rep = merge_jobs(wheel, live, None)
    c = merged["jobs"][0]
    assert [s["name"] for s in c["steps"]] == ["A", "B"] and c["schedules"][0]["schedule"] == "0 1 * * *"
    assert c["presets"] == [{"name": "p", "step_enabled": {"A": True}}]
    assert rep.kept_custom == ["job: legacy"] and any("removed step" in n for n in rep.notes)


def test_jobs_file_merge_writes_and_snapshots(tmp_path: Path) -> None:
    from liberty.config_merge import merge_jobs_file
    from liberty.jobs.schema import JobsFile
    wheel = tmp_path / "wheel.toml"
    wheel.write_text(tomli_w.dumps({"jobs": [_job("c", ["A", "B"])]}))
    dst, snap = tmp_path / "live" / "jobs.toml", tmp_path / ".bundled" / "jobs.toml"
    rep = merge_jobs_file(wheel, {"jobs": [_job("c", ["A"], schedule="0 1 * * *")]}, dst, snap)
    doc = tomllib.loads(dst.read_text())
    JobsFile.model_validate(doc)
    assert doc["jobs"][0]["schedules"][0]["schedule"] == "0 1 * * *" and snap.read_bytes() == wheel.read_bytes() and rep.refreshed
    dry = tmp_path / "dry" / "jobs.toml"
    merge_jobs_file(wheel, None, dry, tmp_path / "dry-snap.toml", dry_run=True)
    assert not dry.exists()


def test_env_reference_with_default_keeps_a_live_boolean() -> None:
    """The wheel ships the AIS TLS check as `${JDE_AIS_VERIFY_SSL:-true}`; an install that switched
    it off in Settings (a TOML boolean) keeps it off across an upgrade, with or without a previous
    shipment on record, and the connector's new endpoint still lands."""
    wheel = _toml('[connectors.ais]\ntype = "api"\nbase_url = "${JDE_AIS_URL}"\nverify_ssl = "${JDE_AIS_VERIFY_SSL:-true}"\n[[connectors.ais.endpoints]]\nname = "new"\npath = "/new"\n')
    live = _toml('[connectors.ais]\ntype = "api"\nbase_url = "https://jde.customer/jderest"\nverify_ssl = false\n')
    for prev in (None, _toml('[connectors.ais]\ntype = "api"\nbase_url = "${JDE_AIS_URL}"\nverify_ssl = "${JDE_AIS_VERIFY_SSL:-true}"\n')):
        merged, rep = merge_file("connectors.toml", wheel, live, prev)
        ais = merged["connectors"]["ais"]
        assert ais["verify_ssl"] is False and ais["base_url"] == "https://jde.customer/jderest"
        assert [e["name"] for e in ais.get("endpoints", [])] == ["new"], rep


def test_a_sql_connectors_databases_are_the_installs() -> None:
    """The database a connector runs on and the others a user may switch to are set per installation: a shipment —
    forced or not, with or without an earlier one on record — refreshes the queries and leaves them."""
    wheel = _toml('[connectors.jde]\ntype = "sql"\npool = "jde"\n[[connectors.jde.queries]]\nname = "new_get"\nsql = "SELECT 2"\n')
    live = _toml('[connectors.jde]\ntype = "sql"\npool = "jde_prd"\npools = ["jde_test"]\n[[connectors.jde.queries]]\nname = "old_get"\nsql = "SELECT 1"\n')
    prev = _toml('[connectors.jde]\ntype = "sql"\npool = "jde"\n[[connectors.jde.queries]]\nname = "old_get"\nsql = "SELECT 1"\n')
    for previous, force in ((prev, False), (prev, True), (None, False), (None, True)):
        merged, _rep = merge_file("connectors.toml", wheel, live, previous, force_vendor=force)
        jde = merged["connectors"]["jde"]
        assert (jde["pool"], jde["pools"]) == ("jde_prd", ["jde_test"]), (previous is None, force)
        assert jde["queries"][0]["name"] == "new_get"


def test_jobs_schedules_are_the_installations_whatever_shape_each_side_writes() -> None:
    """An installation upgraded from before 7.0.95: its file writes a schedule on the job and on a preset, the new
    shipment writes ``schedules``. The schedules the operator set are kept, in the shape of the moment; a job he
    never scheduled takes the shipment's."""
    from liberty.config_merge import merge_jobs
    prev = {"jobs": [_job("report", ["A"], schedule="0 6 1 * *", enabled=False), _job("collect", ["A"], enabled=False)]}
    live = {"jobs": [
        _job("report", ["A"], schedule="0 6 1 * *", enabled=False),                                    # as shipped
        _job("collect", ["A"], enabled=False, presets=[{"name": "Nightly", "schedule": "0 2 * * *", "params": {"apps_id": 2}}]),
    ]}
    wheel = {"jobs": [
        _job("report", ["A"], label="Monthly report", schedules=[{"name": "Monthly", "schedule": "0 6 1 * *", "enabled": False}]),
        _job("collect", ["A"], label="Collect everything"),
    ]}
    merged, _ = merge_jobs(wheel, live, prev)
    by = {j["id"]: j for j in merged["jobs"]}
    assert by["report"]["schedules"] == [{"name": "Monthly", "schedule": "0 6 1 * *", "enabled": False}]
    assert by["collect"]["schedules"] == [{"name": "Nightly", "preset": "Nightly", "schedule": "0 2 * * *", "enabled": True}]
    assert by["collect"]["presets"] == [{"name": "Nightly", "params": {"apps_id": 2}}]
    assert "schedule" not in by["report"] and "enabled" not in by["collect"]


# ── interfaces.toml: one entity per interface ────────────────────────────────────────────────
def _iface(table: str, **kw) -> dict:
    return {"label": table, "source": {"pool": "jde", "table": f"#SCHEMA.DTA#.{table}"},
            "target": {"pool": "default", "table": table.lower(), "mode": "merge", "keys": ["ID"]}, **kw}


def test_interfaces_merge_per_interface() -> None:
    """The rule set of every mergeable file, per ``interfaces.<id>``: a new one added, an untouched one refreshed, one the
    operator changed kept (``override`` kept for good), one withdrawn removed when untouched, his own kept."""
    prev = {"interfaces": {"f0101": _iface("F0101"), "f03b11": _iface("F03B11"), "f0411": _iface("F0411"), "old": _iface("OLD")}}
    live = {"interfaces": {"f0101": _iface("F0101"), "f03b11": _iface("F03B11", batch_size=5000),
                           "f0411": _iface("F0411", load="full", override=True), "old": _iface("OLD"), "mine": _iface("MINE")}}
    delta = {"load": "delta", "delta": {"column": "UPMJ", "kind": "jdedate", "time_column": "UPMT"}}
    wheel = {"interfaces": {"f0101": _iface("F0101", **delta), "f03b11": _iface("F03B11", **delta), "f0411": _iface("F0411", **delta),
                            "f0006": _iface("F0006")}}
    merged, rep = merge_file("interfaces.toml", wheel, live, prev)
    got = merged["interfaces"]
    assert rep.added == ["interface: f0006"] and "f0006" in got
    assert rep.refreshed == ["interface: f0101"] and got["f0101"]["load"] == "delta"
    assert rep.kept_modified == ["interface: f03b11"] and got["f03b11"]["batch_size"] == 5000 and "load" not in got["f03b11"]
    assert rep.kept_override == ["interface: f0411"] and got["f0411"]["load"] == "full"
    assert rep.removed == ["interface: old"] and "old" not in got
    assert rep.kept_custom == ["interface: mine"] and "mine" in got
    assert resolve_path("interface", "f0101", "interfaces.toml") == (["interfaces"], "f0101")
    from liberty.etl.interfaces import InterfacesFile                 # the merged file loads (override included)
    InterfacesFile.model_validate(merged)


def test_interfaces_file_is_merged_by_the_installer_not_kept_whole(tmp_path: Path) -> None:
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    shipped = {"interfaces": {"f0101": _iface("F0101")}}
    _write(wheel, {"interfaces.toml": tomli_w.dumps({"interfaces": {"f0101": _iface("F0101", load="delta", delta={"column": "UPMJ", "kind": "jdedate"}),
                                                                       "f0411": _iface("F0411")}})})
    _write(live, {"interfaces.toml": tomli_w.dumps({"interfaces": {**shipped["interfaces"], "mine": _iface("MINE")}}),
                  f"{BUNDLED_DIR}/interfaces.toml": tomli_w.dumps(shipped)})
    rep = merge_config_dir(wheel, live, version="2")
    assert "interfaces.toml" not in rep.preserved
    got = tomllib.loads((live / "interfaces.toml").read_text())["interfaces"]
    assert set(got) == {"f0101", "f0411", "mine"} and got["f0101"]["load"] == "delta"


# ── the applications an installation does not take (liberty.applications) ───────────────────
_APPS_WHEEL = {
    "connectors.toml": '[pools.demo]\nurl = "postgresql+asyncpg://u@pg/demo"\n[connectors.demo]\ntype = "sql"\npool = "demo"\n'
                       '[connectors.main]\ntype = "sql"\npool = "main"\n[pools.main]\nurl = "postgresql+asyncpg://u@pg/main"\n',
    "screens.toml": '[screens.demo.sales]\nlabel = "Sales v2"\nread_query = "q"\n[screens.demo.new]\nlabel = "New"\nread_query = "q"\n'
                    '[screens.main.users]\nlabel = "Users"\nread_query = "q"\n',
    "menus.toml": '[menus.demo]\nlabel = "Demo"\n[[menus.demo.items]]\nid = "sales"\ntype = "screen"\ntarget = "sales"\n'
                  '[menus.main]\nlabel = "Main"\n[[menus.main.items]]\nid = "users"\ntype = "screen"\ntarget = "users"\n',
    "dictionary.toml": '[connectors.demo.entries.AMOUNT]\nlabel = "Amount"\n[entries.CODE]\nlabel = "Code"\n',
    "applications.toml": '[applications.demo]\noptional = true\nlabel = "Demo"\n',
}
_DEMO_PREV = {
    "screens.toml": '[screens.demo.sales]\nlabel = "Sales"\nread_query = "q"\n[screens.main.users]\nlabel = "Users"\nread_query = "q"\n',
}


def test_a_fresh_install_leaves_an_optional_application_out(tmp_path: Path) -> None:
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    _write(wheel, {**_APPS_WHEEL, "applications.local.toml": '[applications.demo]\nstate = "added"\n'})   # never a shipment's
    rep = merge_config_dir(wheel, live, version="1")
    assert rep.skipped_applications == ["demo"] and "application demo not installed here" in rep.format_plan()
    assert set(tomllib.loads((live / "screens.toml").read_text())["screens"]) == {"main"}
    assert set(tomllib.loads((live / "menus.toml").read_text())["menus"]) == {"main"}
    conn = tomllib.loads((live / "connectors.toml").read_text())
    assert set(conn["connectors"]) == {"main"} and set(conn["pools"]) == {"main"}
    assert not tomllib.loads((live / "dictionary.toml").read_text()).get("connectors")
    assert not (live / "applications.local.toml").exists()
    # the shipment is on record whole: the add job reads the application from it
    assert "demo" in tomllib.loads((live / BUNDLED_DIR / "screens.toml").read_text())["screens"]
    assert (live / "applications.toml").read_text() == _APPS_WHEEL["applications.toml"]


def test_an_optional_application_already_installed_or_added_keeps_its_upgrades(tmp_path: Path) -> None:
    for choice in ("", '[applications.demo]\nstate = "added"\n'):
        wheel, live = tmp_path / f"w{len(choice)}", tmp_path / f"l{len(choice)}"
        _write(wheel, _APPS_WHEEL)
        _write(live, {**_DEMO_PREV, f"{BUNDLED_DIR}/screens.toml": _DEMO_PREV["screens.toml"], "applications.local.toml": choice})
        rep = merge_config_dir(wheel, live, version="2")
        assert rep.skipped_applications == []
        demo = tomllib.loads((live / "screens.toml").read_text())["screens"]["demo"]
        assert demo["sales"]["label"] == "Sales v2" and "new" in demo


def test_a_removed_application_is_not_brought_back(tmp_path: Path) -> None:
    """Removed here (liberty-app-remove): the shipment's entities of the application are neither added nor reported as
    withdrawn; one the operator kept by hand stays as it is; the vendor's declaration is refreshed whatever its copy."""
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    _write(wheel, {**_APPS_WHEEL, "applications.toml": '[applications.demo]\noptional = false\n'})
    _write(live, {
        "screens.toml": '[screens.main.users]\nlabel = "Users"\nread_query = "q"\n[screens.demo.mine]\nlabel = "Kept"\nread_query = "q"\n',
        f"{BUNDLED_DIR}/screens.toml": _DEMO_PREV["screens.toml"],
        "applications.local.toml": '[applications.demo]\nstate = "removed"\n',
        "applications.toml": "# an old copy\n",
    })
    rep = merge_config_dir(wheel, live, version="3")
    assert rep.skipped_applications == ["demo"]
    screens = tomllib.loads((live / "screens.toml").read_text())["screens"]
    assert screens["demo"] == {"mine": {"label": "Kept", "read_query": "q"}} and set(screens) == {"demo", "main"}
    srep = next(f for f in rep.files if f.file == "screens.toml")
    assert srep.added == [] and srep.removed == [] and srep.kept_withdrawn == [] and srep.kept_custom == [] and srep.skipped == 2
    assert "applications.toml" in rep.refreshed_files and (live / "applications.toml").read_text() == '[applications.demo]\noptional = false\n'
    assert "removed" in (live / "applications.local.toml").read_text()


def test_the_jobs_of_an_application_not_taken() -> None:
    wheel = {"jobs": [_job("demo-load", ["a"], applications=["demo"]), _job("main-run", ["a"], applications=["main"]),
                      _job("both", ["a"], applications=["demo", "main"])]}
    merged, rep = merge_jobs(wheel, None, None, skip_apps=["demo"])
    assert [j["id"] for j in merged["jobs"]] == ["main-run", "both"] and rep.skipped == 1
    live = {"jobs": [_job("demo-load", ["old"], applications=["demo"]), _job("main-run", ["a"], applications=["main"])]}
    merged, rep = merge_jobs(wheel, live, {"jobs": [_job("demo-load", ["old"], applications=["demo"])]}, skip_apps=["demo"])
    got = {j["id"]: j for j in merged["jobs"]}
    assert [s["name"] for s in got["demo-load"]["steps"]] == ["old"]          # as it is: neither refreshed nor withdrawn
    assert rep.kept_custom == [] and rep.removed == [] and rep.refreshed == []


def test_an_application_no_longer_in_the_shipment_is_handed_over_to_its_packages(tmp_path: Path) -> None:
    """A delivery that stops carrying an application (it travels as a package now): an installation that has it keeps it
    as it is — nothing withdrawn, its jobs untouched — and the version last delivered becomes the previous version of
    its first package (<config>/.bundled/apps/<app>/config), so that import is an ordinary upgrade."""
    from liberty.app_package import APPS_SNAPSHOT, CONFIG_DIR

    wheel1, wheel2, live = tmp_path / "w1", tmp_path / "w2", tmp_path / "live"
    both = {k: v for k, v in _APPS_WHEEL.items() if k != "applications.toml"}       # demo delivered, not optional
    _write(wheel1, both)
    merge_config_dir(wheel1, live, version="1")
    assert "demo" in tomllib.loads((live / "screens.toml").read_text())["screens"]
    # the operator changes a demo screen, then a delivery without demo arrives
    screens = (live / "screens.toml").read_text().replace('label = "Sales v2"', 'label = "Our sales"')
    (live / "screens.toml").write_text(screens)
    _write(live / BUNDLED_DIR / "plugins" / "nomaflow", {"jobs.toml": '[[jobs]]\nid = "demo-load"\napplications = ["demo"]\n'})
    _write(tmp_path / "plugins" / "demo", {"plugin.py": "def f():\n    return 1\n"})               # its code as installed
    _write(wheel2, {
        "connectors.toml": '[connectors.main]\ntype = "sql"\npool = "main"\n[pools.main]\nurl = "postgresql+asyncpg://u@pg/main"\n',
        "screens.toml": '[screens.main.users]\nlabel = "Users 2"\nread_query = "q"\n',
        "menus.toml": '[menus.main]\nlabel = "Main"\n[[menus.main.items]]\nid = "users"\ntype = "screen"\ntarget = "users"\n',
        "dictionary.toml": '[entries.CODE]\nlabel = "Code"\n',
    })
    dry = merge_config_dir(wheel2, live, version="2", dry_run=True)
    assert dry.handed_over == ["demo"] and "demo" in dry.skipped_applications and "no longer in this delivery" in dry.format_plan()
    assert not (live / BUNDLED_DIR / APPS_SNAPSHOT).exists()                       # a dry run writes nothing
    rep = merge_config_dir(wheel2, live, version="2")
    assert rep.handed_over == ["demo"]
    after = tomllib.loads((live / "screens.toml").read_text())["screens"]
    assert after["demo"]["sales"]["label"] == "Our sales" and set(after["demo"]) == {"sales", "new"}   # nothing withdrawn
    assert after["main"]["users"]["label"] == "Users 2"                                                  # the rest upgraded
    conn = tomllib.loads((live / "connectors.toml").read_text())
    assert "demo" in conn["connectors"] and "demo" in conn["pools"]
    snap = live / BUNDLED_DIR / APPS_SNAPSHOT / "demo" / CONFIG_DIR
    delivered = tomllib.loads((snap / "screens.toml").read_text())["screens"]["demo"]
    assert delivered["sales"]["label"] == "Sales v2"                                # the version DELIVERED, not the operator's
    assert [j["id"] for j in tomllib.loads((snap / "jobs.toml").read_text())["jobs"]] == ["demo-load"]
    # it became a package of this installation: in the library, versioned with the delivery it came with, its code's
    # digests on record, installed from a package of that version
    import json

    from liberty.app_package import library_dir, package_info
    from liberty.applications import read_choices

    kept = sorted(library_dir(live).glob("demo-*.zip"))
    assert [k.name for k in kept] == ["demo-1.zip"] and package_info(kept[0])["version"] == "1"
    info = json.loads((snap.parent / "package.json").read_text())
    assert info["version"] == "1" and "plugin.py" in info["files"]
    assert read_choices(live)["demo"]["source"] == "package" and read_choices(live)["demo"]["version"] == "1"
    # the next delivery: still handed over (the previous shipment no longer has it, the baseline stays as written)
    (snap / "screens.toml").write_text((snap / "screens.toml").read_text())
    rep3 = merge_config_dir(wheel2, live, version="3")
    assert "demo" in tomllib.loads((live / "screens.toml").read_text())["screens"]
    assert rep3.files and all(f.removed == [] for f in rep3.files)


def test_what_a_carried_package_brings_is_never_withdrawn_shared_pieces_included(tmp_path: Path) -> None:
    """The shipment carries every application as a package (``<wheel>/../packages``) and ships none of their entities:
    an installation keeps each one as it is — even a piece no application owned before (a connection several of them
    used, now delivered by a base package) — and each package's previous version is what the previous shipment held
    for exactly its keys and jobs. Their jobs are said (``package_jobs``) for the jobs merge."""
    import json
    import zipfile

    from liberty.app_package import APPS_SNAPSHOT, CONFIG_DIR

    shared = ('[connectors.common]\ntype = "sql"\npool = "common"\napplications = ["demo", "main"]\n'
              '[pools.common]\nurl = "postgresql+asyncpg://u@pg/common"\n')
    wheel1, wheel2, live = tmp_path / "w1" / "config", tmp_path / "w2" / "config", tmp_path / "live"
    first = {k: v for k, v in _APPS_WHEEL.items() if k != "applications.toml"}
    first["connectors.toml"] = first["connectors.toml"] + shared
    _write(wheel1, first)
    merge_config_dir(wheel1, live, version="1")
    assert "common" in tomllib.loads((live / "connectors.toml").read_text())["connectors"]
    # the next shipment: only main's config; demo and the base (owning `common` outright) travel as packages
    _write(wheel2, {
        "connectors.toml": '[connectors.main]\ntype = "sql"\npool = "main"\n[pools.main]\nurl = "postgresql+asyncpg://u@pg/main"\n',
        "screens.toml": '[screens.main.users]\nlabel = "Users"\nread_query = "q"\n',
        "menus.toml": '[menus.main]\nlabel = "Main"\n[[menus.main.items]]\nid = "users"\ntype = "screen"\ntarget = "users"\n',
    })
    packages = tmp_path / "w2" / "packages"
    packages.mkdir()

    def pack(app: str, files: dict[str, str]) -> None:
        with zipfile.ZipFile(packages / f"{app}-2.zip", "w") as zf:
            zf.writestr(f"{app}/manifest.toml", f'id = "{app}"\nversion = "2"\n')
            zf.writestr(f"{app}/package.json", json.dumps({"version": "2"}))
            for name, text in files.items():
                zf.writestr(f"{app}/config/{name}", text)

    pack("base", {"connectors.toml": shared.replace('applications = ["demo", "main"]\n', 'applications = ["demo", "main"]\npackage = "base"\n'),
                  "jobs.toml": '[[jobs]]\nid = "common-refresh"\napplications = ["demo", "main"]\npackage = "base"\n'})
    pack("demo", {"screens.toml": '[screens.demo.sales]\nlabel = "Sales v3"\nread_query = "q"\n'})
    rep = merge_config_dir(wheel2, live, version="2")
    assert rep.handed_over == ["base", "demo"] and rep.package_jobs == ["common-refresh"]
    conn = tomllib.loads((live / "connectors.toml").read_text())
    assert "common" in conn["connectors"] and "common" in conn["pools"]                 # never withdrawn
    assert all(f.removed == [] for f in rep.files)
    base = tomllib.loads((live / BUNDLED_DIR / APPS_SNAPSHOT / "base" / CONFIG_DIR / "connectors.toml").read_text())
    assert set(base["connectors"]) == {"common"} and set(base["pools"]) == {"common"}   # as the previous shipment held it
    # an installation that never had demo: nothing of it is added by the shipment (its package is in the library)
    fresh = tmp_path / "fresh"
    rep = merge_config_dir(wheel2, fresh, version="2")
    assert rep.handed_over == [] and "demo" not in tomllib.loads((fresh / "screens.toml").read_text())["screens"]

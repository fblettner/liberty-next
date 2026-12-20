---
name: liberty-assistant
description: the map of liberty-next's AI assistant (liberty/ai: the agentic loop, page context, tools — connector, instance, ops, write, app tools —, sensitive data, usage record, MCP server and the Claude Desktop extension, attachments, evaluation set). Read it before changing or reviewing the assistant, a tool, MCP or anything under liberty/ai (consult the claude-api skill too).
---

# liberty-assistant

Moved verbatim from liberty-next's CLAUDE.md map on 2026-12-20 (it is loaded only when a task touches this domain). Keep it current when the code changes — a new module, a route, a rule — as CLAUDE.md is kept.

```
  ai/                     assistant.py (streaming agentic loop; the page context = a 2nd uncached system
                          block), tools.py, connector_tools.py, scaffold_tools.py (proposal-only), routes.py
                          (SSE; `/ai/tools` also lists the pickable models + starters), catalog.py (the model list),
                          appconfig.py (ai.toml: what the APPS ship — starters per app / screen, playbooks),
                          instance_tools.py (describe_instance [app], search_catalog, list_playbooks / load_playbook: read app.state at call time;
                          connector_tools.py = list_connectors [connector / search; an overview on a large install] + sql_query [own row cap;
                          runs through web/connectors.select_events like a screen's read; `filters` = the dictionary binds]),
                          ops_tools.py (jobs_status / server_log / integrity_checks — opt-in `[ai] ops_tools`),
                          sensitive data: `[ai] hide_sensitive` + `sensitive` on a dictionary item / screen column → `SQLConnector.sensitive_columns`,
                          `Column.sensitive`; left out of sql_query rows, write / action cards, the Explorer's headings (`tools.hides_sensitive`) and the
                          page context (services/aiContext `withoutSensitive`); not what a user types, an API result or an app's own tool,
                          write_tools.py (api_run = an API endpoint marked `writable`, refused by api_call — card / `POST /ai/api-run`; job_form / job_run through web/jobs' user routes; screen_form / screen_write / screen_write_many (≤ 50 records, one card) / screen_action — opt-in `[ai] write_tools`, permission `ai:write`: one record
                          through its screen via screens/save.py, one of its actions via screens/actions.py; proposes a card in the chat
                          (`POST /ai/screen-write` / `/ai/screen-action` apply it), does it over MCP — `tools.current_channel`),
                          app_tools.py (the tools the APPS ship: `[ai.<app>.tools.<id>]` = a plugin `j_` function offered as `<app>_<id>`,
                          allow-listed like call_plugin, permission `plugin:<callable>` (`liberty:develop` = a developer's), framework objects injected; a ToolRegistry provider read at call time;
                          `writes = true`: the function takes `apply` — in the chat called with false, its answer a card (kind `app_tool`) that
                          `POST /ai/app-tool` applies (`applying`), over MCP done at once; needs `[ai] write_tools` and `ai:write`),
                          usage.py (the audit and usage record: ly2_ai_call, one row per turn — who, model, tokens, tools, never the question /
                          answer / rows; TurnRecorder fed by the chat route; read by web/ai_usage.py = /admin/ai-usage, Monitoring → AI usage),
                          mcp_server.py (the /mcp endpoint, `[ai] mcp_enabled`: the official `mcp` package's low-level server + stateless Streamable HTTP manager
                          over ToolRegistry.offered / execute; the caller = a personal access token, `auth/routes.principal_from_personal_token`),
                          mcp_extension.py + mcpb/ (the Claude Desktop extension `liberty.mcpb`, zipped at `GET /auth/mcp/extension`: manifest + a
                          Node stdio bridge posting to /mcp with a personal token — for a server not reachable from the internet),
                          attachments.py (a file attached to a question: image / PDF as base64 blocks, xlsx / csv through the file_load reader and
                          text files as text; `POST /ai/attachments`, `[ai] attachment_max_mb`; the chat route accepts text / image / document parts only),
                          evals.py (the evaluation set: cases in TOML, played against a live server, checked on tools / texts / figures)
```

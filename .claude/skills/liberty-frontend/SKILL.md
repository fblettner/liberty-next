---
name: liberty-frontend
description: the map of liberty-next's frontend (frontend/src: providers, api/client, auth / workspace / tabs contexts, common/ components, every page folder — TableView, Settings builders, Nomaflow, Explorer, AppPage, Chat… — services/, types/, locales, theme, the bundle). Read it BEFORE changing or reviewing anything under liberty-next/frontend/src, or when a task names a page, a component or a builder of the web interface.
---

# liberty-frontend

Moved verbatim from liberty-next's CLAUDE.md map on 2026-12-20 (it is loaded only when a task touches this domain). Keep it current when the code changes — a new module, a route, a rule — as CLAUDE.md is kept.

```
main.tsx / App.tsx     providers (Branding → Modals → Auth → Sio → Workspace → Tabs); routes are thin
                       <TabRoute> markers; screens render inside components/TabHost (every open tab
                       stays mounted, each inside an ErrorBoundary + Suspense)
api/client.ts          fetch wrapper: X-Liberty-Lang / X-Liberty-Pool headers, single-flight 401
                       refresh, streamSSE (AI) and streamNDJSON (SQL rows); apiFetch / apiDownload /
                       apiUpload for files; every path through resolveApiPath (the <base href> the
                       server writes from [app] base_path — never a raw fetch to an absolute path)
auth/ workspace/ tabs/ sio/ branding/   the contexts (tabs/dirtyGuard.ts = unsaved changes known to the shell: a page says `useDirtyGuard(dirty)`,
                       closing a tab / all tabs, the language switch and the browser's reload ask first; a dirty tab is never closed by single-tab mode or the cap — `tabs/openTab.ts`, tested — and the tab strip marks it; AuthContext, WorkspaceContext = connectors +
                       menus + screens + license + current app / pool, TabsContext, SioContext)
common/                shared primitives: Button Card Input SearchSelect (a list of code + description lines is ordered on the CODE: services/options.ts; a long list or one with columns is also offered as a table in a dialog, LookupDialog — the narrowing shared by both is in services/options.ts, tested) ParamInput (THE field a declared parameter is filled in: a dictionary lookup named by `ParamDef.lookup` / `lookup_connector` / `lookup_binds` — `DictionaryFile.param_lookup`, services/paramLookup.ts, tested —, a few fixed choices, or typed; used by the screen's parameter form, the HTTP runner and a test step) CallableSelect (THE picker of an application's function, grouped by application / module: services/callables.ts, tested) Checkbox FileInput Tag Banner Spinner
                       PageLayout Diagram (a server-laid-out diagram, drawn: see liberty/diagram.py) flowKit (the flows' dotted canvas with zoom, shared with Diagram) HeaderActions (a page's Save / Discard placed in the page header) Modal Modals(useModals) ErrorDetails ErrorBoundary SchemaForm
                       SchemaNavigator SubNav EditorModalShell LocalizedTexts (a record's texts in the other languages — its `l` table —
                       under the field itself; logic in services/localized.ts, tested) DateRangeFilter (presets + two-month
                       calendar + date basis; logic in services/period.ts) DatePicker (one date, typed or picked;
                       both on the shared MonthGrid) PortalPanel (fixed popover); NOT barrelled (heavy): DataTable
                       (TanStack grid: virtualized, grouping, filters, edit mode, context menu,
                       saved views), Markdown, SqlEditor (Monaco, lazy), SqlWizardModal (its parser / generator in
                       services/sqlParse.ts, tested), SqlTestRunner; builderShell.ts (the builders' Shell / Toolbar / Empty)
pages/TableView/       the data screen: index (params, streaming run), ResultTable (grid + bulk edit
                       + import + row menu + export; EditCell = the inline-edit control, resultColumns.ts = the pure
                       column helpers, tested; useRowMenu = the row context menu: state, runner, popup; useBatchEdit = the Bulk edit
                       state + its Save and row hooks; useImport = file / dialog / paste import into it), ScreenDialog (the form, nested tabs; useRecordLock = its row lock), useActionPrompt
                       (the prompt_fields dialog, shared by the grid and the form), PairsField (a `pairs` column: name = value lines as fields, an endpoint's parameters with `params_of`; services/pairs.ts, tested), FormatValue (url / email /
                       color: link, mailto, swatch — safe values only, services/cells.formatLink), FilterPanel (a date column = a
                       period, logic in services/serverFilters.ts, tested),
                       actionRunner.ts (chain / if / loop / return runtime), Summary / Tree / Chart views
pages/Settings/Applications/  Liberty → Applications (ApplicationsManager: list + AppManagerPanel — About / What changes / Versions /
                      History and logs; logic in services/applicationsManager.ts), ApplicationPage (/liberty/applications/<app>),
                      ImportAppModal, UpgradeAllModal, NewWorkspaceModal (Start in VS Code), SourceApps, LicenseKeys / PackageSources
                      live beside AppBuilder
pages/Settings/        one *Builder per config section + the Visual Designer (ScreenEditor = a screen as six stages drawn as
                       a flow: ScreenStages + services/screenStages.ts, tested; its columns as a list with the picked column's
                       settings beside: ScreenColumnsPane; the record form's builder: ScreenVisualBuilder; its actions as a tree: ActionTreeView, their kinds in actionKinds.ts), ApiConnectorEditor, wizards, ConfigVersions,
                       AccessBuilder (+ Access/: roles grouped by application — roleGroups.ts —, RoleEditor panel (Menus / Other access /
                       Data scope / People), MenuTree Hidden|Read|Read and change in words, OtherAccess, CheckUser (checkRows.ts),
                       permissions.ts = strings ⇄ tree model + the backend's glob matcher, ScopeRulesEditor +
                       scopeRules.ts = data-scope rules / attributes helpers, both tested),
                       ExplorerBuilder (the model drawn: ExplorerDiagram + services/explorerDiagram.ts, tested; the picked
                       entity / relation edited beside),
                       MenusBuilder (the tree moved by drag and drop: services/menuTree.ts, tested),
                       ConnectorsBuilder (sections as stage cards with counts, a table / query opened BESIDE its list;
                       ConnectorsTableEditor = a table as stages; services/connectorFigures.ts, tested),
                       DictionaryBuilder (each record's line says what it is: services/dictionaryMarks.ts, tested),
                       DashboardEditorModal (cards moved by drag and drop, sized by their corner: services/dashLayout.ts, tested),
                       PoolsBuilder (a pool as stages — StageStrip, shared with the screen designer —, its URL as fields:
                       services/poolUrl.ts, tested; Test connection = POST /admin/config/pools/test, connectors/db.try_pool),
                       AppBuilder (its sections as a grouped list, the picked one beside: services/appSections.ts, tested),
                       ReportsBuilder, ThemeBuilder (+ ThemePreview: a piece of the app in dark and light;
                       services/themeDraft.ts, tested), TechnicalDashboard,
                       Package / ChangePackages / IntegrityBuilder (reached from nomaflow pages)
pages/Nomaflow/        JobsList, JobEditor (+ UserParamsEditor: what a user may set when starting the job — services/jobParams.ts, tested),
                       ScheduleJobModal ("Schedule a job": one named schedule of a job — its preset, its own shared-parameter values, its `pool`, when, active —, opened from the Schedule page, the Jobs page's *when* column and the job editor's Schedules section; services/jobSchedules.ts, tested), StepEditor (the step forms; what they share — field grid, Hint, name = value rows, schema picker — is stepFields.tsx; a form in its own file imports from there: FileLoadForm.tsx, its logic in services/fileLoad.ts, tested), RunDetail, Schedule, RetentionPanel
pages/Explorer/        the Data Explorer page: index (model, the AnalysisDefinition, runs, drill, views), FieldsPane
                       (+ calculated fields), Shelves (rows / measures / filters chips), PeriodBar, ResultTable, PivotView,
                       ChartView (bar / line / pie via TableView/ChartCanvas, KPI), CalcModal (Test before Save),
                       RecordDialog (a detail row in its screen's dialog), SaveModal, DashboardsView (tiles grid, each
                       running a saved analysis); logic in services/explorer.ts (definition ⇄ requests, filter bag,
                       click-to-add), services/explorerPivot.ts (pivot tree, chart shaping, KPI totals), both tested,
                       services/explorerSaved.ts (the saved routes, dashboard shape); shapes in types/explorer.ts
pages/AppPage/         a page an application ships (index = fetch + import the module, problems said; sdk.ts = THE CONTRACT
                       handed to it — add fields, never rename; PageGrid.tsx = `sdk.Grid` (a row opens on `detail`, contract version 3); `useAssistantContext(title, facts)` = what the page tells the chat (version 4: services/aiContext kind `page`, `pageFacts`), `sdk.download(path, name, body)` = a file a route answers, given to the user (version 6: a report as PDF), `sdk.Record` = a screen's own record form opened from the page (PageRecord.tsx, version 8: add / change a record through the screen, its rules included), `sdk.Import` = the screens' import dialog opened from the page, one screen or a workbook with a sheet per screen (PageImport.tsx; the rules shared with the grid's import: TableView/importRules.ts), `sdk.workbook` = an Excel file of sheets, `sdk.Grid`'s `toolbarEnd` / `noExport` (version 9), `sdk.pool()` = the environment picked for the application (version 10), the shared grid in a column / row shape of the
                       contract's own, the DataTable loaded lazily; `tabs/pageTabs.appPageOf` / `callableRef`, tested)
pages/DashboardView/ Chat/ (components/AiDrawer: docked beside the page, a floating window, or the full page `/assistant` = Chat/AssistantPage — services/aiWindow, tested; the turn's progress card: services/aiProgress, tested) Reports/ Notifications/ (the inbox; components/NotificationBell
                       in the header, live via SioContext.subscribeNotifications) ScreenAssistant/ HttpRunner/ Monitoring/ Login/
services/ types/       no-React helpers (deepLinks = a link that opens a page ON something: `/job/<id>?name=value`,
                       `/liberty/connectors?connector=&create=&q=`, tested; lookups, cells, gridViews, poolSchema, sqlCompletion, aiContext = the
                       page context the TableView publishes and the chat drawer sends, aiChat = starters / persisted
                       history / picked model…) and the backend response shapes
locales/{en,fr}.ts     react-i18next; keys must exist in both (fr is typed against en)
theme.ts + index.css   the tokens (CSS vars; dark default, .theme-light)
```

Bundle: entry ≈ 226 kB gz (react / locales / socket / table vendor chunks preloaded);
Monaco, xlsx, recharts, markdown are lazy chunks (`vite.config.ts` `manualChunks` — Vite's
preload helper is pinned to the `react` chunk on purpose, see the comment there).

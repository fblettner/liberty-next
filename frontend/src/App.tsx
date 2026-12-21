import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth } from "./auth/AuthContext";
import { Centered } from "./common";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import ChangePasswordRequired from "./pages/Login/ChangePasswordRequired";
import ResetPassword from "./pages/Login/ResetPassword";
import OidcCallback from "./pages/OidcCallback";
import OAuthAuthorize from "./pages/OAuthAuthorize";
import { useTabs, type TabKind } from "./tabs/TabsContext";
import { pageTabTarget } from "./tabs/pageTabs";
import { useWorkspace } from "./workspace/WorkspaceContext";
import { settingsRedirect } from "./services/libertyMenu";

// Framework pages are code-split; the SQL/HTTP screens aren't routed directly — they live as
// tabs (see components/TabHost), and these route components just open/activate the matching tab.
// The configuration editors are pages of the Liberty Next workspace (`/liberty/<page>`), page tabs
// like the others; /settings only redirects there. AI assistant is no longer a routed page — it lives in a
// right-side drawer toggled from the utility bar (see components/AiDrawer). The /chat URL is gone.
// nomaflow Jobs / Schedule / Runs, the Liberty Next pages and the Reports list are hosted as
// `page` workspace TABS (TabHost's path → component registry, src/tabs/pageTabs.ts), so clicking a
// page menu item opens a tab instead of replacing the active tab's content. Their routes below are
// TabRoute markers. The job editor stays a direct Outlet page (transient, reached from a button);
// NomaflowRunDetail is its own `nomaflow_run` tab.

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <Centered />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  // a temporary password: the new one first (the server refuses everything else until then)
  if (user.must_change_password && user.provider === "local") return <ChangePasswordRequired />;
  return <>{children}</>;
}

// A `/sql/:connector/:target` or `/http/:connector/:target` route — just opens/activates the
// tab for it; the TabHost (in Layout) does the actual rendering. Dashboards live at
// `/dashboard/:target` (no connector segment in the URL); nomaflow run detail lives at
// `/nomaflow/runs/:runId` and uses the route param as the tab target. All non-SQL/HTTP kinds
// reuse the same TabRoute marker pattern — the only divergence is which URL param feeds
// ``target``.
function TabRoute({ kind }: { kind: TabKind }) {
  const { connector = "", target = "", runId = "" } = useParams();
  const { pathname, search } = useLocation();
  const { openOrActivate } = useTabs();
  useEffect(() => {
    if (kind === "page") {
      // The route path IS the page tab's target (one tab per page path) — an application's page with the values of
      // its link (one tab per object it opens on).
      openOrActivate({ kind, connector: "", target: pageTabTarget(pathname, search) });
    } else if (kind === "monitoring") {
      openOrActivate({ kind, connector: "", target: "" });
    } else if (kind === "nomaflow_run" && runId) {
      openOrActivate({ kind, connector: "", target: runId });
    } else if ((kind === "dashboard" || kind === "job") && target) {
      openOrActivate({ kind, connector: "", target });
    } else if (connector && target) {
      openOrActivate({ kind, connector, target });
    }
  }, [kind, connector, target, runId, pathname, search, openOrActivate]);
  return null;
}

// The former Settings page (`/settings?tab=…`) and nomaflow's deployment pages moved to the Liberty
// Next workspace (`/liberty/<page>`): old links and bookmarks land on the new page.
function SettingsRedirect() {
  const { search } = useLocation();
  return <Navigate to={settingsRedirect(search)} replace />;
}

// Index landing ("/") — the app's resting state when no tab is open. Closing all tabs / the last
// tab navigates here. If the current app has a configured home page (menus.toml `home` → its
// resolved `home_path`, e.g. /dashboard/<id>), redirect there; otherwise a blank content area
// (the sidebar + tab strip's app title still frame it). The Connectors landing page was removed —
// connectors are managed and queried entirely from Settings now.
function Home() {
  const { menus, apps, currentApp } = useWorkspace();
  const { state } = useLocation();
  if (!menus) return <Centered />; // still loading — don't flash blank, then redirect
  const app = currentApp ?? (apps?.length === 1 ? apps[0].name : null);
  const home = app ? menus[app]?.home_path : null;
  // a home that is no route came back here through the catch-all: stay, rather than go round for ever
  const unknown = (state as { unknown?: string } | null)?.unknown;
  if (home && unknown !== home.split("?")[0]) return <Navigate to={home} replace />;
  return null; // blank content area
}

// Any path no route knows: the landing, told which path it was (Home does not send the browser back to it).
function UnknownPath() {
  const { pathname } = useLocation();
  return <Navigate to="/" replace state={{ unknown: pathname }} />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/oidc/callback" element={<OidcCallback />} />
      {/* the consent page of the OAuth sign-in (an external client through the MCP endpoint): outside the Layout */}
      <Route path="/oauth/authorize" element={<OAuthAuthorize />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<Home />} />
        <Route path="sql/:connector/:target" element={<TabRoute kind="sql" />} />
        {/* A designed screen by id — ``:connector`` carries the screen's app, ``:target`` its id. */}
        <Route path="screen/:connector/:target" element={<TabRoute kind="screen" />} />
        <Route path="http/:connector/:target" element={<TabRoute kind="http" />} />
        <Route path="dashboard/:target" element={<TabRoute kind="dashboard" />} />
        {/* A nomaflow job for the user to run (a `job` menu item) — its own tab kind. */}
        <Route path="job/:target" element={<TabRoute kind="job" />} />
        <Route path="settings" element={<SettingsRedirect />} />
        <Route path="monitoring" element={<TabRoute kind="monitoring" />} />
        <Route path="developer" element={<TabRoute kind="page" />} />
        {/* the Liberty Next workspace's pages (superuser): the configuration editors, deployment, documentation */}
        <Route path="liberty/:page" element={<TabRoute kind="page" />} />
        {/* an application's page, opened from Liberty Next → Applications (pages/Settings/Applications/ApplicationPage) */}
        <Route path="liberty/applications/:app" element={<TabRoute kind="page" />} />
        {/* nomaflow feature area — Jobs / Schedule / Runs open as `page` tabs (TabHost renders them);
            the Job editor too (one tab per job edited). Package / Changes / Integrity moved to Liberty Next. */}
        <Route path="nomaflow" element={<TabRoute kind="page" />} />
        <Route path="nomaflow/jobs/:id" element={<TabRoute kind="page" />} />
        <Route path="nomaflow/schedule" element={<TabRoute kind="page" />} />
        <Route path="nomaflow/runs" element={<TabRoute kind="page" />} />
        <Route path="nomaflow/package" element={<Navigate to="/liberty/package" replace />} />
        <Route path="nomaflow/changes" element={<Navigate to="/liberty/changes" replace />} />
        <Route path="nomaflow/integrity" element={<Navigate to="/liberty/integrity" replace />} />
        <Route path="notifications" element={<TabRoute kind="page" />} />
        <Route path="assistant" element={<TabRoute kind="page" />} />
        <Route path="explorer" element={<TabRoute kind="page" />} />
        <Route path="cutover/:app" element={<TabRoute kind="page" />} />
        {/* several screens of an application as the tabs of one page (a menu entry naming its screens) */}
        <Route path="screens/:app/:entry" element={<TabRoute kind="page" />} />
        <Route path="explorer/:app/:model" element={<TabRoute kind="page" />} />
        {/* a saved analysis (a) or dashboard (d) published in a menu */}
        <Route path="explorer/:app/:model/:kind/:saved" element={<TabRoute kind="page" />} />
        {/* a page an application ships: plugins/<app>/pages/<page>.js (pages/AppPage) */}
        <Route path="app/:app/:page" element={<TabRoute kind="page" />} />
        {/* nomaflow run detail is hosted by TabHost as a `nomaflow_run` workspace tab — the
            TabRoute marker just opens/activates the tab; the actual rendering happens in
            TabHost so the run-detail page sits in the tab strip alongside Job Runs / Users / … */}
        <Route path="nomaflow/runs/:runId" element={<TabRoute kind="nomaflow_run" />} />
        {/* reports feature area — flat list of available reports + run dialog.
            Operators add a menu entry of type='page' target='/reports' to surface
            it in their sidebar; the API endpoints live in liberty/web/reports.py. */}
        <Route path="reports" element={<TabRoute kind="page" />} />
        <Route path="*" element={<UnknownPath />} />
      </Route>
    </Routes>
  );
}

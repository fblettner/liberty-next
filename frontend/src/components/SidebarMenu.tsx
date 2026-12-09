// The current app's navigation tree, rendered in the Sidebar. Folders start
// collapsed (these menus can be large), except any on the path to the screen
// you're currently on, which auto-open. Leaves link to the query (TableView) /
// endpoint (HttpRunner) screens. Each folder's
// children are wrapped so their indent + a thin left "rail" come from the wrap
// (rather than per-row padding) — the rail forms one continuous line under the
// parent's chevron, the standard file-tree look.
//
// Permission pruning + label localization happened server-side (GET /api/menus);
// this is pure rendering. A menu node's optional `icon` field is resolved against
// a small lucide whitelist (so the bundle doesn't have to ship all 1500 icons).
import { useMemo, useState, type ComponentType } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { leafPath, leafRoute } from '../services/menuPath'
import { fillUrlTemplate, safeUrl } from '../services/urlTemplate'
import { resolveSource } from '../pages/TableView/actionRunner'
import styled from '@emotion/styled'
import {
  ChevronRight,
  ChevronDown,
  Download,
  Eye,
  FolderPlus,
  FolderUp,
  HardDrive,
  Send,
  MessageSquare,
  // The icon whitelist — extend as more menus reference icons. Pick from
  // https://lucide.dev/icons (the schema's `icon` field is the lucide name).
  Activity,
  AlertCircle,
  BarChart3,
  Bell,
  Briefcase,
  Percent,
  Building,
  Calendar,
  Clock,
  Database,
  FileText,
  Filter, FilterX,
  LayoutDashboard,
  Compass,
  FileBarChart,
  Code2,
  Rocket,
  Receipt,
  BookOpen,
  ShieldAlert,
  ShieldCheck,
  Wrench,
  Pause, Play,
  RefreshCw,
  Upload,
  Folder,
  Globe,
  Grid3x3,
  Key,
  Layers,
  Link2,
  Lock,
  Mail,
  Network,
  Package,
  Search,
  Settings,
  Shield,
  Table,
  Tag,
  TrendingUp,
  User,
  UserCheck,
  Users,
  Wand2,
  GitCompare,
  Sparkles,
  Palette,
  History,
  type LucideIcon, Workflow, Plus, Zap, BellRing, BellOff, Check, Trash2, MailOpen, ExternalLink, ArrowUp, ArrowDown,
} from 'lucide-react'
import { colors, fontSize, fonts, radius } from '../theme'
import type { AppMenuTree, MenuNode } from '../types/menus'
import { SHELL } from '../services/opener'

type OnAction = (action: NonNullable<MenuNode['action']>) => void

const ICONS: Record<string, LucideIcon> = {
  activity: Activity, alert: AlertCircle, barchart: BarChart3, bell: Bell,
  briefcase: Briefcase, building: Building, calendar: Calendar, clock: Clock,
  database: Database, file: FileText, filetext: FileText, filter: Filter,
  folder: Folder, globe: Globe, grid: Grid3x3, key: Key,
  layers: Layers, link: Link2, lock: Lock, mail: Mail,
  network: Network, package: Package, search: Search, settings: Settings,
  shield: Shield, table: Table, tag: Tag, trendingup: TrendingUp,
  user: User, usercheck: UserCheck, users: Users,
  play: Play, pause: Pause, upload: Upload, refreshcw: RefreshCw, filterx: FilterX,
  layoutdashboard: LayoutDashboard, compass: Compass, filebarchart: FileBarChart, code: Code2,
  rocket: Rocket, receipt: Receipt, wand: Wand2, gitcompare: GitCompare, sparkles: Sparkles, palette: Palette, history: History, book: BookOpen, shieldcheck: ShieldCheck, shieldalert: ShieldAlert, wrench: Wrench, workflow: Workflow,
  plus: Plus, zap: Zap, bellring: BellRing, belloff: BellOff,
  check: Check, trash: Trash2, mailopen: MailOpen, externallink: ExternalLink,
  arrowup: ArrowUp, arrowdown: ArrowDown,
  // a file manager's (an application's page: download, preview, new folder, folder upload, comments, a drive)
  download: Download, eye: Eye, folderplus: FolderPlus, folderup: FolderUp, messagesquare: MessageSquare, harddrive: HardDrive, send: Send,
  // rates and taxes (an application's tax codes)
  percent: Percent,
}
export function iconFor(name: string | undefined): LucideIcon | null {
  return name ? (ICONS[name.toLowerCase().replace(/[^a-z0-9]/g, '')] ?? null) : null
}

// The renderable icon names (sorted) — exposed so editors offer only icons the sidebar can actually
// draw (the whitelist above), rather than the full 1500-icon lucide set.
export const MENU_ICON_NAMES: string[] = Object.keys(ICONS).sort()

const INDENT_PX = 14 // ChildrenWrap margin-left — places the rail under the parent's chevron
const CHEVRON_W = 19 // a leaf's left padding past the row base — lines its label up with folder labels

const SectionLabel = styled.div`
  font-size: ${fontSize.micro};
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.09em;
  color: ${colors.text.muted};
  padding: 6px 10px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-shrink: 0;
`

const rowBase = `
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  border: 1px solid transparent;
  border-radius: ${radius.md};
  font-size: ${fontSize.base};
  font-family: ${fonts.sans};
  line-height: 1.3;
  text-align: left;
  /* a long label takes a second line (LeafLabel) instead of being cut after a few words */
  overflow: hidden;
  transition: background 0.12s, color 0.12s, border-color 0.12s;
  flex-shrink: 0;
  & > svg { flex-shrink: 0; }
`

const FolderRow = styled.button`
  ${rowBase}
  background: none;
  cursor: pointer;
  font-weight: 600;
  color: ${colors.text.secondary};
  padding: 7px 8px;
  & svg { flex-shrink: 0; opacity: 0.6; }
  &:hover { color: ${colors.text.primary}; background: var(--hover-subtle); }
`

const leafCss = `
  ${rowBase}
  color: ${colors.text.muted};
  padding: 7px 8px 7px ${CHEVRON_W + 8}px;
  & svg { flex-shrink: 0; opacity: 0.65; }
  &:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; text-decoration: none; }
  &.active {
    background: ${colors.blue.bg};
    border-color: ${colors.blue.border};
    color: ${colors.text.primary};
    font-weight: 500;
    & svg { opacity: 1; }
  }
`
const Leaf = styled(NavLink)`${leafCss}`
// An entry opening a page on fixed values (``?view=jobs``): the router's link matches the path alone, so this one
// says itself whether it is the active entry (several entries may share one page).
const FixedLeaf = styled(Link)`${leafCss}`

// A ``url`` leaf — an external address opened in a new tab; looks like any other leaf.
const UrlLeaf = styled.a`
  ${rowBase}
  color: ${colors.text.muted};
  padding: 7px 8px 7px ${CHEVRON_W + 8}px;
  & svg { flex-shrink: 0; opacity: 0.65; }
  &:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; text-decoration: none; }
`

const ActionLeaf = styled.button`
  ${rowBase}
  background: none;
  cursor: pointer;
  color: ${colors.text.muted};
  padding: 7px 8px 7px ${CHEVRON_W + 8}px;
  & svg { flex-shrink: 0; opacity: 0.65; }
  &:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; }
`

const DeadLeaf = styled.span`
  ${rowBase}
  color: ${colors.text.muted};
  opacity: 0.55;
  padding: 7px 8px 7px ${CHEVRON_W + 8}px;
`

// A folder's children get this wrap — the indent is its margin, the rail its border.
const ChildrenWrap = styled.div`
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-left: ${INDENT_PX}px;
  border-left: 1px solid ${colors.border};
  flex-shrink: 0;
  min-height: 0;
`

// An entry's label: up to two lines, then cut (its full text is the row's tooltip).
const LeafLabel = styled.span`
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2;
  overflow: hidden; overflow-wrap: anywhere; min-width: 0;
`


/** Folder ids on the path to the leaf whose route is `activePath` — so the menu opens to "you are here". */
function ancestorsOfActive(nodes: MenuNode[], activePath: string, app: string): Set<string> {
  const out = new Set<string>()
  const walk = (ns: MenuNode[], ancestors: string[]): boolean => {
    for (const n of ns) {
      if (n.items) {
        if (walk(n.items, [...ancestors, n.id])) return true
      } else if (leafPath(n, app) === activePath) {
        ancestors.forEach((a) => out.add(a))
        return true
      }
    }
    return false
  }
  walk(nodes, [])
  return out
}

/** Two routes alike: the same path and the same values, in any order. */
function sameRoute(a: string, b: string): boolean {
  const [pa, qa = ''] = a.split('?'), [pb, qb = ''] = b.split('?')
  const norm = (q: string) => [...new URLSearchParams(q).entries()].sort(([x], [y]) => x.localeCompare(y)).map(([k, v]) => `${k}=${v}`).join('&')
  return pa === pb && norm(qa) === norm(qb)
}

function NodeIcon({ node, fallback }: { node: MenuNode; fallback?: ComponentType<{ size?: number }> }) {
  const Icon = iconFor(node.icon) ?? fallback
  return Icon ? <Icon size={14} /> : null
}

function Node({ node, openIds, app, onAction }: { node: MenuNode; openIds: Set<string>; app: string; onAction?: OnAction }) {
  const location = useLocation()
  const [open, setOpen] = useState(() => openIds.has(node.id))  // collapsed by default; the path to the active screen auto-opens
  if (node.items) {
    const Chev = open ? ChevronDown : ChevronRight
    return (
      <>
        <FolderRow onClick={() => setOpen((o) => !o)} title={node.label}>
          <Chev size={13} />
          <NodeIcon node={node} />
          <LeafLabel>{node.label}</LeafLabel>
        </FolderRow>
        {open && (
          <ChildrenWrap>
            {node.items.map((c) => <Node key={c.id} node={c} openIds={openIds} app={app} onAction={onAction} />)}
          </ChildrenWrap>
        )}
      </>
    )
  }
  const to = leafRoute(node, app)           // with the entry's fixed parameters
  const inner = (
    <>
      <NodeIcon node={node} />
      <LeafLabel>{node.label}</LeafLabel>
    </>
  )
  if (node.action && onAction) return <ActionLeaf type="button" title={node.label} onClick={() => onAction(node.action!)}>{inner}</ActionLeaf>
  if (node.type === 'url') {
    // the built-ins (``#LOGIN_USER#``) filled in; only http(s) or a path of this server is linked
    const href = safeUrl(fillUrlTemplate(node.target ?? '', (n) => resolveSource(n, { INPUT: {} }, {})))
    if (href) return <UrlLeaf href={href} target="_blank" rel="noopener noreferrer" title={node.label}>{inner}</UrlLeaf>
  }
  // an entry opening a page on fixed values (``?view=jobs``) is the active one only on those values — the router
  // matches the path alone, and several entries may share one page
  if (to?.includes('?')) {
    const on = sameRoute(`${location.pathname}${location.search}`, to)
    return <FixedLeaf to={to} state={SHELL} title={node.label} className={on ? 'active' : undefined} aria-current={on ? 'page' : undefined}>{inner}</FixedLeaf>
  }
  return to ? (
    <Leaf to={to} state={SHELL} end title={node.label}>{inner}</Leaf>
  ) : (
    <DeadLeaf title={node.label}>{inner}</DeadLeaf>
  )
}

export default function SidebarMenu({ menu, onAction }: { menu: AppMenuTree; onAction?: OnAction }) {
  const { pathname } = useLocation()
  const openIds = useMemo(() => ancestorsOfActive(menu.items, pathname, menu.app), [menu, pathname])
  if (menu.items.length === 0) return null
  return (
    <>
      <SectionLabel title={menu.label}>{menu.label}</SectionLabel>
      {menu.items.map((node) => (
        <Node key={node.id} node={node} openIds={openIds} app={menu.app} onAction={onAction} />
      ))}
    </>
  )
}

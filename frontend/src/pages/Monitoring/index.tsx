// Monitoring page — the live runtime view (connected users, held locks, per-pool SQLAlchemy
// stats, AI / license / runtime info, the live log tail) and the Server log (the log file:
// search, export, download, levels per module), AI usage (the assistant's audit and usage record)
// and Retention (every store's policy, size, preview and purge). Its own workspace tab, above Settings. A developer
// (`liberty:develop`) reads it: no AI usage (an audit record of who asked), no purge, no levels set, no export.
import { Suspense, lazy, useState } from 'react'
import { Activity, Archive, ScrollText, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { PageLayout, Centered, ViewCards } from '../../common'
import { useAuth } from '../../auth/AuthContext'
import { colors } from '../../theme'

const TechnicalDashboard = lazy(() => import('../Settings/TechnicalDashboard'))
const ServerLog = lazy(() => import('./ServerLog'))
const RetentionCenter = lazy(() => import('./RetentionCenter'))
const AiUsage = lazy(() => import('./AiUsage'))
const TAB_KEY = 'liberty.monitoring.tab'

export default function Monitoring() {
  const { t } = useTranslation()
  const superuser = !!useAuth().user?.is_superuser
  type Tab = 'live' | 'log' | 'ai' | 'retention'
  const [picked, setTab] = useState<Tab>(() => { try { const v = localStorage.getItem(TAB_KEY); return v === 'log' || v === 'ai' || v === 'retention' ? v : 'live' } catch { return 'live' } })
  const tab: Tab = picked === 'ai' && !superuser ? 'live' : picked
  const pick = (v: Tab) => { setTab(v); try { localStorage.setItem(TAB_KEY, v) } catch { /* ignore */ } }
  return (
    <PageLayout icon={<Activity size={18} />} title={t('nav.monitoring')}>
      <div style={{ marginBottom: 14 }}>
        <ViewCards<Tab> compact value={tab} onChange={pick} items={[
          { id: 'live', label: t('serverLog.tabLive'), desc: t('serverLog.tabLiveDesc'), icon: <Activity size={15} />, color: colors.green.main },
          { id: 'log', label: t('serverLog.tabLog'), desc: t('serverLog.tabLogDesc'), icon: <ScrollText size={15} />, color: colors.blue.main },
          ...(superuser ? [{ id: 'ai' as const, label: t('aiUsage.tab'), desc: t('aiUsage.tabDesc'), icon: <Sparkles size={15} />, color: colors.purple.main }] : []),
          { id: 'retention', label: t('retentionCenter.tab'), desc: t('retentionCenter.tabDesc'), icon: <Archive size={15} />, color: colors.orange.main },
        ]} />
      </div>
      <Suspense fallback={<Centered />}>
        {tab === 'live' ? <TechnicalDashboard /> : tab === 'log' ? <ServerLog /> : tab === 'ai' ? <AiUsage /> : <RetentionCenter />}
      </Suspense>
    </PageLayout>
  )
}

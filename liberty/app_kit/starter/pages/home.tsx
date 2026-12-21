// __Label__ → Home: the items per status, from the Python function functions.j_summary. A page is a function given
// the framework's contract (sdk.d.ts: React, the shared components, call…) that returns a React component. Built
// into home.js by `liberty-app build __app__` (the menu entry /app/__app__/home opens it).
import type { PageSdk } from './sdk'

export default function page(sdk: PageSdk) {
  const { React, ui } = sdk
  const h = React.createElement          // what the pages' JSX compiles to: never name a parameter `h`
  void h
  const { useEffect, useState } = React
  const { PageLayout, Banner, Button } = ui as any

  return function Home() {
    const [data, setData] = useState<{ statuses: { STATUS: string; ITEMS: number }[]; total: number } | null>(null)
    const [error, setError] = useState('')
    const load = () => {
      setError('')
      sdk.call<{ statuses: { STATUS: string; ITEMS: number }[]; total: number }>('functions:j_summary')
        .then(setData)
        .catch((e: any) => setError(String(e?.message ?? e)))
    }
    useEffect(load, [])
    return (
      <PageLayout title="__Label__" description="The items per status.">
        {error && <Banner $tone="error">{error}</Banner>}
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginBottom: 12 }}>
          {(data?.statuses ?? []).map((s) => (
            <div key={s.STATUS} style={{ padding: '10px 14px', borderRadius: 8, border: '1px solid var(--border)' }}>
              <div style={{ fontSize: 22, fontWeight: 600 }}>{s.ITEMS}</div>
              <div style={{ opacity: 0.7 }}>{s.STATUS || '—'}</div>
            </div>
          ))}
          {data && data.total === 0 && <span>No item yet: add some in Items.</span>}
        </div>
        <Button $size="sm" $variant="ghost" onClick={load}>Refresh</Button>
      </PageLayout>
    )
  }
}

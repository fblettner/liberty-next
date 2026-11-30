// Developer reference → Command line (C12): every console script the package installs (read from
// its entry points) and, from each one's argparse parser, its global options and sub-commands with
// their arguments — usage, values, defaults, choices. Left, the scripts and their commands; right,
// the script's summary or the command's detail.
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Check, ChevronsDownUp, ChevronsUpDown, Copy, Search } from 'lucide-react'
import { Banner, Button, Centered, NavList, NavSplit, Panel, SimpleTable, Tag } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { ApiError } from '../../api/client'
import { filterCommands, getCliReference } from '../../services/devref'
import type { CliArgument, CliReference, CliScript } from '../../types/devref'
import { Doc } from './Doc'
import { Head, Main, NavSearch, NavTools } from './styled'

// a part of the detail: the shared Panel, kept at its height in the scrolling column
const PART = { flexShrink: 0 } as const
const Usage = styled.div`
  display: flex; align-items: flex-start; gap: 8px; padding: 8px 10px; border: 1px solid ${colors.border}; border-radius: ${radius.md};
  background: ${colors.bg.input};
  & code { flex: 1; font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary}; white-space: pre-wrap; overflow-wrap: anywhere; }
`
const Table = styled(SimpleTable)`
  & td { color: ${colors.text.secondary}; }
  & .mono { color: ${colors.text.primary}; white-space: nowrap; }
  & .flags { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 4px; }
`
const Link = styled.button`border: none; background: none; padding: 0; cursor: pointer; font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.blue.main};
  &:hover { text-decoration: underline; }`
const Muted = styled.span`color: ${colors.text.muted};`
/** a list line's id: the script and the command (null = the script's overview) */
const itemId = (script: string, command: string | null) => JSON.stringify([script, command])

function CopyUsage({ text }: { text: string }) {
  const { t } = useTranslation()
  const [done, setDone] = useState(false)
  const copy = () => { void navigator.clipboard?.writeText(text).then(() => { setDone(true); window.setTimeout(() => setDone(false), 1200) }) }
  return (
    <Usage>
      <code>{text}</code>
      <Button type="button" $variant="ghost" $size="sm" onClick={copy} title={t('developer.cliCopy')}>{done ? <Check size={14} /> : <Copy size={14} />}</Button>
    </Usage>
  )
}

function Arguments({ args }: { args: CliArgument[] }) {
  const { t } = useTranslation()
  if (!args.length) return <Muted>{t('developer.cliNoArguments')}</Muted>
  return (
    <Table>
      <thead><tr><th>{t('developer.cliArgument')}</th><th>{t('developer.cliValue')}</th><th>{t('developer.cliDefault')}</th><th>{t('developer.colDescription')}</th></tr></thead>
      <tbody>
        {args.map((a) => (
          <tr key={a.name}>
            <td className="mono">{a.name}</td>
            <td className="mono">{a.value ?? (a.positional ? '' : <Muted>—</Muted>)}</td>
            <td className="mono">{a.default === null || a.default === '' ? <Muted>—</Muted> : String(a.default)}</td>
            <td>
              {a.help ?? <Muted>—</Muted>}
              {(a.required || a.repeat || a.choices.length > 0) && (
                <div className="flags">
                  {a.required && <Tag $tone="orange">{t('developer.cliRequired')}</Tag>}
                  {a.repeat && <Tag>{t('developer.cliRepeat')}</Tag>}
                  {a.choices.map((c) => <Tag key={c} $tone="blue">{c}</Tag>)}
                </div>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </Table>
  )
}

export default function CliView() {
  const { t } = useTranslation()
  const [ref, setRef] = useState<CliReference | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [sel, setSel] = useState<{ script: string; command: string | null }>({ script: '', command: null })
  const [open, setOpen] = useState<Record<string, boolean>>({})

  useEffect(() => {
    getCliReference().then((r) => { setRef(r); setSel((s) => (s.script ? s : { script: r.scripts[0]?.name ?? '', command: null })) })
      .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))
  }, [])
  const groups = useMemo(() => filterCommands(ref?.scripts ?? [], q), [ref, q])

  if (error) return <Banner $tone="error">{error}</Banner>
  if (!ref) return <Centered />
  const script: CliScript | undefined = ref.scripts.find((s) => s.name === sel.script)
  const command = script?.commands.find((c) => c.name === sel.command) ?? null
  const selId = sel.script ? itemId(sel.script, sel.command) : null
  const pickId = (id: string) => { const [s, c] = JSON.parse(id) as [string, string | null]; setSel({ script: s, command: c }) }
  return (
    <NavSplit>
      <NavList width="280px" value={selId} onPick={pickId}
        header={(
          <NavTools>
            <NavSearch><Search size={13} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('developer.cliSearch')} /></NavSearch>
            <Button type="button" $variant="ghost" $size="sm" title={t('developer.impactExpandAll')}
              onClick={() => setOpen(Object.fromEntries(groups.map((g) => [g.script.name, true])))}><ChevronsUpDown size={14} /></Button>
            <Button type="button" $variant="ghost" $size="sm" title={t('developer.impactCollapseAll')}
              onClick={() => setOpen({})}><ChevronsDownUp size={14} /></Button>
          </NavTools>
        )}
        groups={groups.map((g) => {
          // folded by default; a search shows the matches open
          const folded = !q.trim() && !open[g.script.name]
          return {
            id: g.script.name, title: g.script.name, count: g.commands.length,
            fold: { open: !folded, onToggle: () => setOpen((o) => ({ ...o, [g.script.name]: folded })) },
            items: [
              { id: itemId(g.script.name, null), title: t('developer.cliOverview'), aside: t('developer.cliCommandsN', { count: g.script.commands.length }) },
              ...g.commands.map((c) => ({ id: itemId(g.script.name, c.name), title: c.name, mono: true, sub: c.help ?? undefined, hint: c.help ?? c.name })),
            ],
          }
        })} />
      <Main style={{ overflow: 'auto' }}>
        {script && (
          <>
            <Head style={{ flexDirection: 'column', alignItems: 'stretch', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap' }}>
                <span className="title">{command ? `${script.name} ${command.name}` : script.name}</span>
                {command?.aliases.map((a) => <Tag key={a}>{t('developer.cliAlias', { name: a })}</Tag>)}
                <span className="sub">{script.file}{script.line ? `:${script.line}` : ''} · {script.entry}</span>
              </div>
              {command ? (command.description || command.help) && <Doc text={command.description || command.help || ''} />
                : script.description && <Doc text={script.description} />}
              <CopyUsage text={command ? command.usage : script.usage} />
            </Head>
            {command ? (
              <Panel title={t('developer.cliArguments')} wide style={PART}>
                <Arguments args={command.arguments} />
              </Panel>
            ) : (
              <>
                {script.options.length > 0 && (
                  <Panel title={t('developer.cliGlobalOptions')} wide style={PART}>
                    <Arguments args={script.options} />
                  </Panel>
                )}
                <Panel title={t('developer.cliCommands')} wide style={PART}>
                  {script.commands.length === 0 ? <Muted>{t('developer.cliNoCommands')}</Muted> : (
                    <Table>
                      <thead><tr><th>{t('developer.cliCommand')}</th><th>{t('developer.colDescription')}</th><th>{t('developer.cliArguments')}</th></tr></thead>
                      <tbody>
                        {script.commands.map((c) => (
                          <tr key={c.name}>
                            <td><Link type="button" onClick={() => setSel({ script: script.name, command: c.name })}>{c.name}</Link></td>
                            <td>{c.help ?? <Muted>—</Muted>}</td>
                            <td className="mono">{c.arguments.length || <Muted>—</Muted>}</td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                </Panel>
              </>
            )}
          </>
        )}
      </Main>
    </NavSplit>
  )
}

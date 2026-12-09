// The pure core of the action runner: dotted-path resolution over the chain context, ParamBind
// resolution (value / source / default dispatch) and Condition evaluation with v1's Y/N
// truthiness. Shaped after NOMAJDE's F00926 "Import Security" chain (INPUT + a captured
// select step + a loop element). No network, no React.
import { describe, expect, it, vi } from 'vitest'
import { evalCondition, resolveBinds, resolveSource, type ChainCtx } from './actionRunner'

const ctx: ChainCtx = {
  INPUT: { LYF00950: 'Y', ROLE: 'ADMIN', EMPTY: '' },
  select_workbench: {
    rows: [{ FSSETY: '1', FSOBNM: 'P0101' }, { FSSETY: '3', FSOBNM: 'P4210' }],
    first_row: { FSSETY: '1', FSOBNM: 'P0101' },
    success: true,
  },
  loop: { OBNM: 'P4210' },
}
const form = { USR_ID: 'JDE', usr_name: 'ann' }

describe('resolveSource', () => {
  it('plain keys: chain context first, then the form (case-insensitive)', () => {
    expect(resolveSource('INPUT', ctx, form)).toBe(ctx.INPUT)
    expect(resolveSource('USR_ID', ctx, form)).toBe('JDE')
    expect(resolveSource('USR_NAME', ctx, form)).toBe('ann') // Postgres lower-cases, v1 binds are upper
    expect(resolveSource('missing', ctx, form)).toBeUndefined()
  })
  it('dotted paths walk objects case-insensitively and index arrays numerically', () => {
    expect(resolveSource('INPUT.LYF00950', ctx, form)).toBe('Y')
    expect(resolveSource('input.lyf00950', ctx, form)).toBe('Y')
    expect(resolveSource('select_workbench.first_row.FSOBNM', ctx, form)).toBe('P0101')
    expect(resolveSource('select_workbench.rows.1.FSOBNM', ctx, form)).toBe('P4210')
    expect(resolveSource('select_workbench.rows.9.FSOBNM', ctx, form)).toBeUndefined()
    expect(resolveSource('loop.OBNM', ctx, form)).toBe('P4210')
    expect(resolveSource('nope.deeper', ctx, form)).toBeUndefined()
  })
  it('built-ins resolve from the runtime', () => {
    expect(resolveSource('#SYSDATE#', ctx, form)).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    expect(resolveSource('#CURRENT_TIME#', ctx, form)).toMatch(/^\d{2}:\d{2}:\d{2}$/)
    expect(resolveSource('#NOPE#', ctx, form)).toBeUndefined()
  })
})

describe('resolveBinds', () => {
  it('value wins over source; source over default; a literal default binds verbatim', () => {
    const out = resolveBinds(
      [
        { param: 'A', value: 'lit', source: 'INPUT.ROLE' },
        { param: 'B', source: 'INPUT.ROLE', default: 'x' },
        { param: 'C', source: 'INPUT.EMPTY', default: '0' },
        { param: 'D', source: 'INPUT.MISSING' },
      ],
      ctx, form,
    )
    expect(out).toEqual({ A: 'lit', B: 'ADMIN', C: '0' })
    expect('D' in out).toBe(false)
  })
  it('a default that is a built-in or a path is resolved, not bound as text', () => {
    const out = resolveBinds(
      [
        { param: 'TODAY', source: 'INPUT.MISSING', default: '#SYSDATE#' },
        { param: 'OB', source: 'INPUT.MISSING', default: 'select_workbench.first_row.FSOBNM' },
        { param: 'TYPO', source: 'INPUT.MISSING', default: 'no.such.path' },
      ],
      ctx, form,
    )
    expect(out.TODAY).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    expect(out.OB).toBe('P0101')
    expect('TYPO' in out).toBe(false) // a mistyped path never binds the path string itself
  })
})

describe('evalCondition', () => {
  it('equals / not_equals compare as strings; has_rows / no_rows look at arrays', () => {
    expect(evalCondition({ source: 'INPUT.LYF00950', operator: 'equals', value: 'Y' }, ctx, form)).toBe(true)
    expect(evalCondition({ source: 'INPUT.LYF00950', operator: 'not_equals', value: 'Y' }, ctx, form)).toBe(false)
    expect(evalCondition({ source: 'select_workbench.rows', operator: 'has_rows' }, ctx, form)).toBe(true)
    expect(evalCondition({ source: 'INPUT.MISSING', operator: 'no_rows' }, ctx, form)).toBe(true)
  })
  it("truthy follows v1's convention: N / 0 / false / blank are false, anything else true", () => {
    const t = (v: unknown) => evalCondition({ source: 'X', operator: 'truthy' }, { INPUT: {}, X: v }, form)
    for (const falsy of ['N', 'n', 'No', '0', 'false', '', null, undefined, 0, false]) expect(t(falsy)).toBe(false)
    for (const truthy of ['Y', 'y', '1', 'AC', 1, true, 'anything']) expect(t(truthy)).toBe(true)
    expect(evalCondition({ source: 'INPUT.LYF00950', operator: 'falsy' }, ctx, form)).toBe(false)
  })
  it('contains: the value is part of it, whatever the letter case (the form now on top)', () => {
    const top = { INPUT: {}, ok: { first_row: { currentApp: 'P03B11_W03B11A_ZJDE0001' } } }
    expect(evalCondition({ source: 'ok.first_row.currentApp', operator: 'contains', value: 'w03b11a' }, top, form)).toBe(true)
    expect(evalCondition({ source: 'ok.first_row.currentApp', operator: 'contains', value: 'W03B11C' }, top, form)).toBe(false)
  })
  it('greater_than / less_than compare numerically', () => {
    expect(evalCondition({ source: 'select_workbench.rows.1.FSSETY', operator: 'greater_than', value: '2' }, ctx, form)).toBe(true)
    expect(evalCondition({ source: 'select_workbench.rows.0.FSSETY', operator: 'less_than', value: '2' }, ctx, form)).toBe(true)
  })
})


describe('navigate', () => {
  it('hands the inline flag to the navigate dependency', async () => {
    const { runChain } = await import('./actionRunner')
    const calls: unknown[][] = []
    const deps = { defaultConnector: 'nomasx1', navigate: (...args: unknown[]) => { calls.push(args) } }
    await runChain([{ id: 'a', type: 'navigate', to: 'roles_get', param_binds: [{ param: 'USR_ID', source: 'usr_id' }], inline: true } as never], {}, { usr_id: '42' }, deps as never)
    await runChain([{ id: 'b', type: 'navigate', screen: 'roles', param_binds: [] } as never], {}, {}, deps as never)
    expect(calls).toEqual([['roles_get', 'nomasx1', { USR_ID: '42' }, undefined, true], ['', 'nomasx1', {}, 'roles', undefined]])
  })
})

describe('open_url', () => {
  it('fills the URL from the row and opens it; refuses another scheme', async () => {
    const { runChain } = await import('./actionRunner')
    const opened: [string, boolean][] = []
    const deps = { defaultConnector: 'jdedwards', openUrl: (u: string, t: boolean) => { opened.push([u, t]) } }
    const ok = await runChain([{ id: 'jde', type: 'open_url', url: 'https://jde.example.com/jde?user={AUUSER}' } as never], {}, { AUUSER: 'JDE USER' }, deps as never)
    expect(ok.ok).toBe(true)
    expect(opened).toEqual([['https://jde.example.com/jde?user=JDE%20USER', true]])
    const bad = await runChain([{ id: 'x', type: 'open_url', url: '{U}', new_tab: false } as never], {}, { U: 'javascript:alert(1)' }, deps as never)
    expect(bad.ok).toBe(false)
    expect(opened).toHaveLength(1)
  })
})

describe('ask_assistant', () => {
  it('hands the question filled from the row to the chat and ends the chain there', async () => {
    const { runChain } = await import('./actionRunner')
    const asked: [string, boolean][] = []
    const deps = { defaultConnector: 'nomaubl', askAssistant: (q: string, send: boolean) => { asked.push([q, send]) } }
    const row = { RULE: 'BR-CO-15', MESSAGE: 'VAT total wrong', DOC: 9012, DCT: 'RI' }
    const out = await runChain([
      { id: 'why', type: 'ask_assistant', question: 'Help me understand this error: rule {RULE}, message {MESSAGE}, document {DOC} {DCT}' },
      { id: 'after', type: 'refresh' },
    ] as never, {}, row, deps as never)
    expect(asked).toEqual([['Help me understand this error: rule BR-CO-15, message VAT total wrong, document 9012 RI', true]])
    expect(out.ok).toBe(true)
    expect(out.cancelled).toBe(false)
    expect(out.refresh).toBe(false)                         // the step after it did not run
    await runChain([{ id: 'draft', type: 'ask_assistant', question: 'About {DOC}: ', send: false } as never], {}, row, deps as never)
    expect(asked[1]).toEqual(['About 9012:', false])
    const empty = await runChain([{ id: 'none', type: 'ask_assistant', question: '{MISSING}' } as never], {}, row, deps as never)
    expect(empty.ok).toBe(false)
    expect(asked).toHaveLength(2)
  })
})

describe('confirm names the environment', () => {
  it('fills the message: the call_action\'s input, #POOL# = the environment the screen runs on', async () => {
    const { runChain } = await import('./actionRunner')
    const { setConnectorPools, setCurrentPool } = await import('../../api/client')
    const asked: string[] = []
    const deps = {
      defaultConnector: 'jde',
      requestPrompt: async () => ({}),
      confirm: async (m: string) => { asked.push(m); return false },
      sharedActions: {
        reset_password: {
          params: [{ name: 'user' }],
          steps: [{ id: 'ask', type: 'confirm', message: 'Reset the password of {INPUT.user} on #POOL#?' }],
        },
      },
    } as unknown as Parameters<typeof runChain>[3]
    const actions = [{ id: 'reset', type: 'call_action', ref: 'reset_password', param_binds: [{ param: 'user', source: 'ULUSER' }] }] as unknown as Parameters<typeof runChain>[0]
    try {
      setConnectorPools({ jde: { pool: 'jde_prod', pools: ['jde_dev', 'jde_prod'] }, other: { pool: 'other', pools: ['other'] } })
      setCurrentPool('jde_dev')                     // picked in the menu, and the screen's connector has it
      const r = await runChain(actions, {}, { ULUSER: 'LYTEST01' }, deps)
      setCurrentPool(null)                          // nothing picked → the connector's own pool
      await runChain(actions, {}, { ULUSER: 'LYTEST01' }, deps)
      setCurrentPool('other')                       // a pool the screen's connector doesn't have → its own
      await runChain(actions, {}, { ULUSER: 'LYTEST01' }, deps)
      expect(asked).toEqual([
        'Reset the password of LYTEST01 on jde_dev?',
        'Reset the password of LYTEST01 on jde_prod?',
        'Reset the password of LYTEST01 on jde_prod?',
      ])
      expect(r.cancelled).toBe(true)
    } finally {
      setCurrentPool(null); setConnectorPools({})
    }
  })
})

describe('download', () => {
  it('hands over a text of the chain, named from the row and the chain', async () => {
    const { runChain } = await import('./actionRunner')
    const saved: { name: string; type: string; size: number }[] = []
    const deps = { defaultConnector: 'app', saveFile: (blob: Blob, name: string) => { saved.push({ name, type: blob.type, size: blob.size }) } }
    const step = { id: 'save', type: 'download', source: 'INPUT.xml', filename: '{DOC}_{INPUT.suffix}', content_type: 'application/xml' }
    const ok = await runChain([step as never], { xml: '<a/>', suffix: 'cii.xml' }, { DOC: '8001' }, deps as never)
    expect(ok.error ?? '').toBe('')
    expect(saved).toEqual([{ name: '8001_cii.xml', type: 'application/xml', size: 4 }])
  })
  it('refuses to hand over nothing', async () => {
    const { runChain } = await import('./actionRunner')
    const out = await runChain([{ id: 'save', type: 'download', source: 'MISSING', filename: 'x.txt' } as never], {}, {}, { defaultConnector: 'app', saveFile: () => {} } as never)
    expect(out.ok).toBe(false)
    expect(out.error).toContain('nothing to download')
  })
})

describe('notify tones', () => {
  it('the strongest tone asked for is the one the messages read in', async () => {
    const { runChain, strongerTone } = await import('./actionRunner')
    expect(strongerTone('ok', 'warn')).toBe('warn')
    expect(strongerTone('error', 'warn')).toBe('error')
    expect(strongerTone(undefined, 'ok')).toBe('ok')
    const out = await runChain([{ id: 'a', type: 'notify', message: 'done', tone: 'ok' }, { id: 'b', type: 'notify', message: 'but look', tone: 'warn' }] as never, {}, {}, { defaultConnector: 'app' } as never)
    expect(out.tone).toBe('warn')
    expect(out.warnings).toEqual(['done', 'but look'])
  })
})

describe('a shared action that works in a session of its server', () => {
  it('is handed to the server as a whole; what it bound and returned goes on in the chain', async () => {
    const { runChain } = await import('./actionRunner')
    const { api } = await import('../../api/client')
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      ok: true, returned: { DOC: 968 }, messages: ['Invoice entered'], context: { gl: { first_row: { DOC: 968 }, rows: [{ DOC: 968 }], success: true } },
    })
    const deps = {
      defaultConnector: 'jde',
      requestPrompt: async () => ({}),
      confirm: async () => true,
      sharedActions: {
        invoice: {
          id: 'invoice', runs_on_server: true, params: [{ name: 'customer' }],
          steps: [{ id: 'open', type: 'call_api', connector: 'ais', endpoint: 'stack_open' }],
        },
      },
    } as unknown as Parameters<typeof runChain>[3]
    const actions = [
      { id: 'enter', type: 'call_action', ref: 'invoice', param_binds: [{ param: 'customer', source: 'AN8' }] },
      { id: 'said', type: 'notify', message: 'Document {gl.first_row.DOC}' },
    ] as unknown as Parameters<typeof runChain>[0]
    try {
      const r = await runChain(actions, {}, { AN8: '4242' }, deps)
      // ONE call: the whole action on the server, its inputs as the chain has them — its steps are not called from here
      expect(post).toHaveBeenCalledTimes(1)
      expect(post).toHaveBeenCalledWith('/api/actions/invoice/run', { inputs: { customer: '4242' } })
      expect(r.ok).toBe(true)
      expect(r.returnedValues).toEqual({ DOC: 968 })
      expect(r.warnings).toEqual(['Invoice entered', 'Document 968'])
      // refused on the server: the chain stops with its error
      post.mockResolvedValueOnce({ ok: false, error: 'G/L Distribution: Error: Account invalid' })
      const refused = await runChain(actions, {}, { AN8: '4242' }, deps)
      expect(refused.ok).toBe(false)
      expect(refused.error).toBe('G/L Distribution: Error: Account invalid')
    } finally {
      post.mockRestore()
    }
  })
})

describe('fail', () => {
  it('stops the chain with its message, filled, whatever stop_on_error says', async () => {
    const { runChain } = await import('./actionRunner')
    const deps = { defaultConnector: 'jde', requestPrompt: async () => ({}), confirm: async () => true } as unknown as Parameters<typeof runChain>[3]
    const actions = [
      { id: 'stop', type: 'fail', message: 'Invoice {INPUT.DOC} was not entered', stop_on_error: false },
      { id: 'after', type: 'notify', message: 'never said' },
    ] as unknown as Parameters<typeof runChain>[0]
    const r = await runChain(actions, { DOC: '968' }, {}, deps)
    expect(r.ok).toBe(false)
    expect(r.error).toBe('Invoice 968 was not entered')
    expect(r.warnings).toEqual([])
  })
})

describe('an endpoint step called again, and what it expects', () => {
  it('calls again while a warning holds the form, then checks; a check that fails stops with its words', async () => {
    const { runChain } = await import('./actionRunner')
    const { api } = await import('../../api/client')
    const answers = [
      { success: true, json: { form: 'W03B11A' }, warnings: 'Date in a future year' },
      { success: true, json: { form: 'W03B11C' } },
    ]
    const post = vi.spyOn(api, 'post').mockImplementation(async () => answers.shift())
    const deps = { defaultConnector: 'jde', requestPrompt: async () => ({}), confirm: async () => true } as unknown as Parameters<typeof runChain>[3]
    const step = {
      id: 'invoice', type: 'call_api', connector: 'ais', endpoint: 'stack_add',
      again_when: { source: 'this.first_row.form', operator: 'contains', value: 'w03b11a' },
      again_endpoint: 'stack_press', again_binds: [{ param: 'BUTTON', value: '4' }],
      expect: { source: 'this.first_row.form', operator: 'contains', value: 'W03B11C' },
      expect_message: 'The invoice was not accepted: {this.warnings}',
    }
    const after = { id: 'said', type: 'notify', message: 'on {invoice.first_row.form} ({invoice.warnings})' }
    try {
      const r = await runChain([step, after] as unknown as Parameters<typeof runChain>[0], {}, {}, deps)
      expect(post.mock.calls.map((c) => c[0])).toEqual(['/api/http/ais/stack_add', '/api/http/ais/stack_press'])
      expect(post.mock.calls[1][1]).toEqual({ BUTTON: '4' })
      expect(r.ok).toBe(true)
      expect(r.warnings).toEqual(['on W03B11C (Date in a future year)'])           // the answer called again is the step's
      // no warning: not called again — and the form did not go on: stopped, with the step's words
      post.mockReset()
      post.mockImplementation(async () => ({ success: true, json: { form: 'W03B11A' } }))
      const stopped = await runChain([{ ...step, again_when: { source: 'this.warnings', operator: 'truthy' } }, after] as unknown as Parameters<typeof runChain>[0], {}, {}, deps)
      expect(post).toHaveBeenCalledTimes(1)
      expect(stopped.ok).toBe(false)
      expect(stopped.error).toBe('The invoice was not accepted: ')
    } finally {
      post.mockRestore()
    }
  })
})

describe('a query step that says what it expects', () => {
  it('stops the run with its words when its rows do not satisfy it', async () => {
    const { runChain } = await import('./actionRunner')
    const { api } = await import('../../api/client')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ rows: [], statement_type: 'SELECT' })
    const deps = { defaultConnector: 'main', requestPrompt: async () => ({}), confirm: async () => true } as unknown as Parameters<typeof runChain>[3]
    const step = { id: 'read', type: 'run_query', query: 'codes_get', param_binds: [{ param: 'KY', source: 'KY' }],
      expect: { source: 'this.rows', operator: 'has_rows' }, expect_message: 'No code {KY}' }
    try {
      const r = await runChain([step] as unknown as Parameters<typeof runChain>[0], {}, { KY: '999' }, deps)
      expect(r.ok).toBe(false)
      expect(r.error).toBe('No code 999')
    } finally {
      post.mockRestore()
    }
  })
})

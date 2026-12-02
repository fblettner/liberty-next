import { describe, expect, it } from 'vitest'
import { partLines, runState } from './applications'

describe('applications added or removed', () => {
  it('says the parts in a fixed order, the jobs last, the empty ones left out', () => {
    expect(partLines({ files: { 'connectors.toml': 2, 'screens.toml': 7, 'menus.toml': 9, 'roles.toml': 0, 'odd.toml': 1 }, jobs: ['a', 'b'], pools: [], shared: [], dependents: [] }))
      .toEqual([{ part: 'screens', n: 7 }, { part: 'menus', n: 9 }, { part: 'connectors', n: 2 }, { part: 'odd', n: 1 }, { part: 'jobs', n: 2 }])
    expect(partLines({ files: {}, jobs: [], pools: [], shared: [], dependents: [] })).toEqual([])
  })
  it('reads a run as the follow window does', () => {
    expect(runState({ run: { state: 'RUNNING' }, logs: '2026-12-02 12:00:01,5 INFO applications run=r1 screens.toml: 7 entities of demo removed\n' }))
      .toEqual({ state: 'running', summary: 'screens.toml: 7 entities of demo removed', error: null })
    expect(runState({ run: { state: 'FAILED', error_message: 'demo cannot be removed' }, logs: '' }))
      .toEqual({ state: 'failed', summary: null, error: 'demo cannot be removed' })
    expect(runState({}).state).toBe('running')
  })
})

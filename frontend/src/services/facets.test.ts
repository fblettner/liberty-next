import { describe, expect, it } from 'vitest'
import { facetBinds, facetGroups, pickedOf, pickedValues, withPicked } from './facets'

const ROWS = [
  { GROUP: 'fix', GROUP_LABEL: 'To correct', TONE: 'red', VALUE: 9907, LABEL: '9907 – Import failed', COUNT: 12 },
  { group: 'fix', group_label: 'To correct', tone: 'red', value: '213', label: '213 – Rejected', count: '9' },
  { GROUP: 'done', GROUP_LABEL: 'Completed', TONE: 'green', VALUE: '205', LABEL: '205 – Approved', COUNT: 96 },
  { GROUP: 'other', GROUP_LABEL: 'Other', TONE: 'mauve', VALUE: null },
]

describe('facetGroups', () => {
  it('gathers the values in their groups, in the rows\' order, with the sums', () => {
    const g = facetGroups(ROWS)
    expect(g.map((x) => [x.id, x.label, x.tone, x.count])).toEqual([['fix', 'To correct', 'red', 21], ['done', 'Completed', 'green', 96], ['other', 'Other', 'neutral', 0]])
    expect(g[0].values).toEqual([{ value: '9907', label: '9907 – Import failed', count: 12 }, { value: '213', label: '213 – Rejected', count: 9 }])
    expect(g[2].values).toEqual([])
  })
})

describe('the pick', () => {
  const [fix] = facetGroups(ROWS)
  it('reads the values a filter carries', () => {
    expect(pickedValues({ val: ' 213, 9907 ,' })).toEqual(['213', '9907'])
    expect(pickedValues(undefined)).toEqual([])
  })
  it('says how much of a group is picked', () => {
    expect(pickedOf(fix, [])).toBe('none')
    expect(pickedOf(fix, ['213'])).toBe('some')
    expect(pickedOf(fix, ['213', '9907', '205'])).toBe('all')
  })
  it('ticks and unticks', () => {
    expect(withPicked(['205'], ['9907', '213'], true)).toEqual(['205', '9907', '213'])
    expect(withPicked(['205', '213'], ['213', '9907'], false)).toEqual(['205'])
  })
})

describe('facetBinds', () => {
  it('reads the counts with the run\'s binds, without the column\'s own and the grid\'s', () => {
    expect(facetBinds({ DIRECTION: 'I', UPDATED_from: '2026-11-01', STATUS: '213', status_op: 'equals', KCO: '00020', _sort: 'DOC', _limit: '5' }, 'STATUS'))
      .toEqual({ DIRECTION: 'I', UPDATED_from: '2026-11-01', KCO: '00020' })
  })
  it('keeps a side list\'s note beside the count', () => {
    const [g] = facetGroups([{ GROUP: 'platform', GROUP_LABEL: 'Platform', VALUE: 'global', LABEL: 'Global settings', COUNT: 135, NOTE: '26 gaps' },
      { GROUP: 'platform', VALUE: 'oidc', LABEL: 'OIDC', COUNT: 16, NOTE: ' ' }])
    expect(g.values).toEqual([{ value: 'global', label: 'Global settings', count: 135, note: '26 gaps' }, { value: 'oidc', label: 'OIDC', count: 16 }])
  })
})

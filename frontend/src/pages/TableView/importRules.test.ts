import { describe, expect, it } from 'vitest'
import type { Column } from '../../types/connectors'
import { headerMap, mapSheetRows } from './importRules'

const yesNo = { kind: 'enum', values: [{ value: 'Y', label: 'Yes' }, { value: 'N', label: 'No' }] } as Column['rule']

describe('headerMap', () => {
  it('reads the code of a coded column whose label is its name, not its description', () => {
    // what a grid export writes: "Active (ID)" = the code, then "Active" = the description
    const cols = [{ name: 'active', label: 'Active', rule: yesNo }, { name: 'side', label: 'Who acts', rule: yesNo }] as Column[]
    const rows = mapSheetRows([{ 'Active (ID)': 'Y', Active: 'Yes', 'Who acts (ID)': 'N', 'Who acts': 'No' }], headerMap(cols, '(ID)'))
    expect(rows).toEqual([{ active: 'Y', side: 'N' }])
  })

  it('still reads a coded column exported alone under its label', () => {
    const cols = [{ name: 'active', label: 'Active', rule: yesNo, show: 'code' }] as Column[]
    expect(mapSheetRows([{ Active: 'Y' }], headerMap(cols, '(ID)'))).toEqual([{ active: 'Y' }])
  })

  it('reads a plain column by its name or its label', () => {
    const cols = [{ name: 'app_name', label: 'Name' }] as Column[]
    expect(mapSheetRows([{ Name: 'x' }, { APP_NAME: 'y' }], headerMap(cols, '(ID)'))).toEqual([{ app_name: 'x' }, { app_name: 'y' }])
  })
})

// The page contract's declarations (liberty/app_sdk/sdk.d.ts, shipped in the wheel and copied into every application's
// pages) kept in step with what buildSdk really hands a page: every field of the object and of its `ui` declared, none
// declared that is not there, the same version.
import { describe, expect, it } from 'vitest'
import * as ui from '../../common'
import { buildSdk, PAGE_SDK_VERSION } from './sdk'
// the file as text (Vite's `?raw`): the frontend has no Node types, and the declarations live in the Python package
import DTS from '../../../../liberty/app_sdk/sdk.d.ts?raw'

/** the members of `export interface <name> { … }`: a line indented by two spaces that starts with a name */
function members(name: string): string[] {
  const lines = DTS.split('\n')
  const start = lines.findIndex((l) => new RegExp(`^export interface ${name}\\b.*\\{\\s*$`).test(l))
  expect(start, `interface ${name} in sdk.d.ts`).toBeGreaterThanOrEqual(0)
  const out: string[] = []
  for (const line of lines.slice(start + 1)) {
    if (/^\}/.test(line)) break
    const m = /^ {2}([A-Za-z_$][\w$]*)\??\s*[:(<]/.exec(line)
    if (m) out.push(m[1])
  }
  return out
}

const sorted = (xs: Iterable<string>) => Array.from(new Set(xs)).sort()

describe('the page contract declarations (liberty/app_sdk/sdk.d.ts)', () => {
  it('name the contract version', () => {
    const m = /Page contract version:\s*(\d+)/.exec(DTS)
    expect(m?.[1]).toBe(String(PAGE_SDK_VERSION))
  })

  it('declare every field of the page sdk, and only those', () => {
    expect(sorted(members('PageSdk'))).toEqual(sorted(Object.keys(buildSdk('app', 'page'))))
  })

  it('declare every member of sdk.ui, and only those', () => {
    expect(sorted(members('PageUi'))).toEqual(sorted(Object.keys(ui)))
  })
})

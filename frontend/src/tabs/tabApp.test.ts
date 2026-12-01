import { describe, expect, it } from 'vitest'
import { tabApp } from './TabsContext'

describe('tabApp', () => {
  it('names the application a tab belongs to', () => {
    expect(tabApp({ kind: 'screen', connector: 'nomajde', target: 'f0092' })).toBe('nomajde')
    expect(tabApp({ kind: 'sql', connector: 'jdedwards', target: 'f0092_get' })).toBe('jdedwards')
    expect(tabApp({ kind: 'dashboard', connector: '', target: 'nomajde.overview' })).toBe('nomajde')
    expect(tabApp({ kind: 'page', connector: '', target: '/explorer/nomajde/security' })).toBe('nomajde')
    expect(tabApp({ kind: 'page', connector: '', target: '/explorer' })).toBeNull()
    expect(tabApp({ kind: 'page', connector: '', target: '/app/nomaubl/xsl' })).toBe('nomaubl')
    expect(tabApp({ kind: 'page', connector: '', target: '/app/nomaubl/pdfxml?document=demo' })).toBe('nomaubl')
    expect(tabApp({ kind: 'page', connector: '', target: '/cutover/nomajde' })).toBe('nomajde')
    expect(tabApp({ kind: 'page', connector: '', target: '/screens/nomasx1/security' })).toBe('nomasx1')
    expect(tabApp({ kind: 'page', connector: '', target: '/liberty/screens' })).toBeNull()
    expect(tabApp({ kind: 'job', connector: '', target: 'nomajde-dictionary-refresh' })).toBe('')
  })
})

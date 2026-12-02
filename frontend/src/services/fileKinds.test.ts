import { describe, expect, it } from 'vitest'
import { fileKind, languageOf, layOut, sizeText } from './fileKinds'

describe('fileKinds', () => {
  it('a file is known by its name, else its media type', () => {
    expect(fileKind('F0411Z1.PDF')).toBe('pdf')
    expect(fileKind('logo.svg')).toBe('image')
    expect(fileKind('invoice.xml')).toBe('text')
    expect(fileKind('noext', 'application/json')).toBe('text')
    expect(fileKind('archive.zip')).toBe('other')
    expect(languageOf('map.xsl')).toBe('xml')
    expect(languageOf('data.csv')).toBe('plaintext')
  })
  it('XML laid out: one element per line, a text on its element line', () => {
    expect(layOut('<?xml version="1.0"?><a><b>1</b><c/><d><e>x y</e></d><f></f></a>', 'xml')).toBe(
      '<?xml version="1.0"?>\n<a>\n  <b>1</b>\n  <c/>\n  <d>\n    <e>x y</e>\n  </d>\n  <f></f>\n</a>')
    expect(layOut('{"a":[1,2]}', 'json')).toBe('{\n  "a": [\n    1,\n    2\n  ]\n}')
    expect(layOut('not json', 'json')).toBe('not json')
  })
  it('sizes in words', () => {
    expect(sizeText(840 * 1024)).toBe('840 KB')
    expect(sizeText(2.4 * 1024 * 1024)).toBe('2.4 MB')
    expect(sizeText(12)).toBe('12 B')
    expect(sizeText(2.4 * 1024 * 1024, 'fr').replace(/\s/g, ' ')).toBe('2,4 Mo')
  })
})

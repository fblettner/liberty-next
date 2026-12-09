import { describe, expect, it } from 'vitest'
import { keptFromText } from './apiSession'

describe('keptFromText', () => {
  it('reads name = path lines and leaves out what is not one', () => {
    expect(keptFromText('stackId = stackId\n stateId=stateId \nrid = rid\n\n= nothing\nbad name = x\nempty =\nform = fs.form.title'))
      .toEqual({ stackId: 'stackId', stateId: 'stateId', rid: 'rid', form: 'fs.form.title' })
  })
})

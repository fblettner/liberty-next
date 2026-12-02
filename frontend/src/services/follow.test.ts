import { afterEach, describe, expect, it, vi } from 'vitest'
import { cancelJob, ended, follow, followedJobs, forget, progressOf, showJob, type FollowState } from './follow'

const flush = async () => { for (let i = 0; i < 5; i++) await Promise.resolve() }
afterEach(() => { for (const j of followedJobs()) forget(j.id); vi.useRealTimers() })

describe('follow', () => {
  it('reads the state until the job ends, then the step goes on with the last state', async () => {
    vi.useFakeTimers()
    const states: FollowState[] = [{ state: 'running', total: 4, processed: 1 }, { state: 'running', total: 4, processed: 3 }, { state: 'succeeded', total: 4, processed: 4, succeeded: 4, failed: 0 }]
    const poll = vi.fn(async () => states.shift()!)
    const done = follow({ key: 'card', title: 'Resend', poll, everyMs: 1000 })
    await flush()
    expect(followedJobs()[0].state.processed).toBe(1)
    expect(progressOf(followedJobs()[0].state)).toBe(0.25)
    await vi.advanceTimersByTimeAsync(1000)
    expect(followedJobs()[0].state.processed).toBe(3)
    await vi.advanceTimersByTimeAsync(1000)
    expect(await done).toMatchObject({ state: 'succeeded', succeeded: 4 })
    expect(poll).toHaveBeenCalledTimes(3)
    expect(ended(followedJobs()[0].state)).toBe(true)
    showJob(followedJobs()[0].id, false)                    // an ended job's window closed: forgotten
    expect(followedJobs()).toHaveLength(0)
  })

  it('run in background: the step goes on at once, the job is still followed, its window opened again', async () => {
    vi.useFakeTimers()
    let n = 0
    const done = follow({ key: 'card', title: 'Resend', poll: async () => ({ state: ++n >= 3 ? 'succeeded' : 'running' }), everyMs: 500 })
    await flush()
    const id = followedJobs()[0].id
    showJob(id, false)
    expect(await done).toBe('background')
    expect(followedJobs()[0].open).toBe(false)
    await vi.advanceTimersByTimeAsync(1000)
    expect(ended(followedJobs()[0].state)).toBe(true)        // followed to its end, in the background
    showJob(id, true)
    expect(followedJobs()[0].open).toBe(true)
  })

  it('a cancel is asked of the job; its state says when it has stopped', async () => {
    vi.useFakeTimers()
    let stop = false
    const cancel = vi.fn(async () => { stop = true })
    const done = follow({ key: 'card', title: 'Resend', poll: async () => ({ state: stop ? 'cancelled' : 'running' }), cancel, everyMs: 500 })
    await flush()
    expect(followedJobs()[0].cancellable).toBe(true)
    await cancelJob(followedJobs()[0].id)
    expect(cancel).toHaveBeenCalledOnce()
    expect(followedJobs()[0].cancelling).toBe(true)
    await vi.advanceTimersByTimeAsync(500)
    expect(await done).toMatchObject({ state: 'cancelled' })
  })

  it('a state that cannot be read five times running ends the job as failed, with the reason', async () => {
    vi.useFakeTimers()
    const done = follow({ key: 'card', title: 'Resend', poll: async () => { throw new Error('gone') }, everyMs: 100 })
    await vi.advanceTimersByTimeAsync(1000)
    expect(await done).toMatchObject({ state: 'failed', error: 'gone' })
  })

  it('progress: from the counts, none when the job does not say, full when it has ended', () => {
    expect(progressOf({ state: 'running' })).toBeNull()
    expect(progressOf({ state: 'running', total: 10, succeeded: 3, failed: 2 })).toBe(0.5)
    expect(progressOf({ state: 'failed' })).toBe(1)
  })
})

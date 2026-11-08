import { describe, expect, it, vi } from 'vitest'
import { usePagination, type PageEnvelope, type PageRequestContext } from '../src/composables/usePagination'

type Row = { id: number }

function envelope(page: number, size: number, total: number, ids: number[]): PageEnvelope<Row> {
  return { items: ids.map((id) => ({ id })), total, page, size }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => { resolve = done })
  return { promise, resolve }
}

describe('usePagination', () => {
  it('loads pages, moves next and prev within bounds', async () => {
    const calls: PageRequestContext[] = []
    const pager = usePagination<Row>(async (request) => {
      calls.push(request)
      return envelope(request.page, request.size, 3, [request.page])
    }, { size: 2 })

    await pager.load(0)
    expect(pager.items.value).toEqual([{ id: 0 }])
    expect(pager.total.value).toBe(3)
    expect(pager.page.value).toBe(0)

    await pager.next()
    expect(pager.page.value).toBe(1)
    expect(calls.map((call) => call.page)).toEqual([0, 1])

    await pager.next()
    expect(pager.page.value).toBe(1)

    await pager.prev()
    expect(pager.page.value).toBe(0)
  })

  it('discards a stale response when a newer page was requested', async () => {
    const first = deferred<PageEnvelope<Row>>()
    const second = deferred<PageEnvelope<Row>>()
    const pager = usePagination<Row>((request) => request.page === 0 ? first.promise : second.promise, { size: 2 })

    const firstLoad = pager.load(0)
    const secondLoad = pager.load(1)
    second.resolve(envelope(1, 2, 2, [1]))
    await secondLoad
    first.resolve(envelope(0, 2, 2, [0]))
    await firstLoad

    expect(pager.items.value).toEqual([{ id: 1 }])
    expect(pager.page.value).toBe(1)
  })

  it('exposes a readable error and clears loading', async () => {
    const pager = usePagination<Row>(async () => { throw new Error('列表加载失败') })
    await pager.load(0)
    expect(pager.error.value).toBe('列表加载失败')
    expect(pager.loading.value).toBe(false)
    expect(pager.items.value).toEqual([])
  })

  it('reset returns to the first empty page', async () => {
    const pager = usePagination<Row>(async (request) => envelope(request.page, request.size, 5, [1]), { size: 2 })
    await pager.load(1)
    pager.reset()
    expect(pager.page.value).toBe(0)
    expect(pager.total.value).toBe(0)
    expect(pager.items.value).toEqual([])
  })
})

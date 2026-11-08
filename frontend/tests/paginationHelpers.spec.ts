import { describe, expect, it, vi } from 'vitest'
import { fetchAllPages, pageItems, pageQuery } from '../src/api/pagination'

describe('pagination helpers', () => {
  it('builds an explicit page query', () => {
    expect(pageQuery()).toBe('page=0&size=100')
    expect(pageQuery(2, 10)).toBe('page=2&size=10')
  })

  it('unwraps envelopes and keeps legacy arrays', () => {
    expect(pageItems([1, 2])).toEqual([1, 2])
    expect(pageItems({ items: [3, 4] })).toEqual([3, 4])
  })

  it('walks every page until the reported total is reached', async () => {
    const fetchPage = vi.fn(async (page: number, size: number) => ({
      items: page < 3 ? [page * size + 1] : [],
      total: 3,
      page,
      size,
    }))
    await expect(fetchAllPages(fetchPage)).resolves.toEqual([1, 101, 201])
    expect(fetchPage).toHaveBeenCalledTimes(3)
    expect(fetchPage.mock.calls[0]).toEqual([0, 100])
  })
})

import { describe, expect, it } from 'vitest'
import { pageItems, pageQuery } from '../src/api/pagination'

describe('pagination helpers', () => {
  it('builds an explicit page query', () => {
    expect(pageQuery()).toBe('page=0&size=100')
    expect(pageQuery(2, 10)).toBe('page=2&size=10')
  })

  it('unwraps envelopes and keeps legacy arrays', () => {
    expect(pageItems([1, 2])).toEqual([1, 2])
    expect(pageItems({ items: [3, 4] })).toEqual([3, 4])
  })
})

import type { PageEnvelope } from '../composables/usePagination'

export const MAX_PAGE_SIZE = 100

export type PagePayload<T> = T[] | Pick<PageEnvelope<T>, 'items'>

/** Query string for callers that need a bounded slice rather than a paginated UI. */
export function pageQuery(page = 0, size = MAX_PAGE_SIZE) {
  return `page=${page}&size=${size}`
}

/** Accepts either the legacy array or the envelope so a page can migrate independently. */
export function pageItems<T>(payload: PagePayload<T>): T[] {
  return Array.isArray(payload) ? payload : payload.items
}

/**
 * Reads every page for lists that genuinely need the full set (for example a resource selector).
 * Stops on an empty page as a safety valve against a misbehaving total.
 */
export async function fetchAllPages<T>(
  fetchPage: (page: number, size: number) => Promise<PageEnvelope<T>>,
  pageSize = MAX_PAGE_SIZE,
): Promise<T[]> {
  const all: T[] = []
  let page = 0
  let total = Number.POSITIVE_INFINITY
  while (all.length < total) {
    const result = await fetchPage(page, pageSize)
    all.push(...result.items)
    total = result.total
    if (!result.items.length) break
    page += 1
  }
  return all
}

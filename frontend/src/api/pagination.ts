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

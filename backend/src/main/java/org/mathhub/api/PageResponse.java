package org.mathhub.api;

import java.util.List;

public record PageResponse<T>(List<T> items, long total, int page, int size) {
    public static <T> PageResponse<T> legacy(List<T> items) {
        return new PageResponse<>(items, 0, 0, 0);
    }

    public static <T> PageResponse<T> of(List<T> items, long total, PageQuery query) {
        return new PageResponse<>(items, total, query.page(), query.size());
    }

    /**
     * Legacy callers receive the raw array; paginated callers receive this envelope.
     */
    public Object unwrap(PageQuery query) {
        return query.paged() ? this : items;
    }
}

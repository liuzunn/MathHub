package org.mathhub.api;

/**
 * Parsed pagination query. Presence of either raw parameter switches the response from the
 * legacy array to the pagination envelope; the parser keeps that decision explicit so services
 * can skip the COUNT query on legacy calls.
 */
public record PageQuery(boolean paged, int page, int size) {
    public static final int DEFAULT_SIZE = 20;
    public static final int MAX_SIZE = 100;

    public static PageQuery legacy() {
        return new PageQuery(false, 0, 0);
    }

    public static PageQuery parse(String pageRaw, String sizeRaw) {
        if (pageRaw == null && sizeRaw == null) {
            return legacy();
        }
        int page = pageRaw == null ? 0 : parseInteger("page", pageRaw);
        int size = sizeRaw == null ? DEFAULT_SIZE : parseInteger("size", sizeRaw);
        if (page < 0) {
            throw new InvalidPageParameterException("page", "必须为大于等于 0 的整数");
        }
        if (size < 1 || size > MAX_SIZE) {
            throw new InvalidPageParameterException("size", "必须为 1 到 " + MAX_SIZE + " 之间的整数");
        }
        return new PageQuery(true, page, size);
    }

    public long offset() {
        return (long) page * size;
    }

    private static int parseInteger(String field, String raw) {
        if (raw.isBlank()) {
            throw new InvalidPageParameterException(field, "必须为整数");
        }
        try {
            return Integer.parseInt(raw.strip());
        } catch (NumberFormatException exception) {
            throw new InvalidPageParameterException(field, "必须为整数");
        }
    }
}

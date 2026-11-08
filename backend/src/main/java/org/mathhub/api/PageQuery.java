package org.mathhub.api;

import java.util.LinkedHashMap;
import java.util.Map;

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
        int page = 0;
        int size = DEFAULT_SIZE;
        Map<String, String> errors = new LinkedHashMap<>();
        if (pageRaw != null) {
            Integer parsed = parseInteger("page", pageRaw, errors);
            if (parsed != null) {
                if (parsed < 0) {
                    errors.put("page", "必须为大于等于 0 的整数");
                } else {
                    page = parsed;
                }
            }
        }
        if (sizeRaw != null) {
            Integer parsed = parseInteger("size", sizeRaw, errors);
            if (parsed != null) {
                if (parsed < 1 || parsed > MAX_SIZE) {
                    errors.put("size", "必须为 1 到 " + MAX_SIZE + " 之间的整数");
                } else {
                    size = parsed;
                }
            }
        }
        if (!errors.isEmpty()) {
            throw new InvalidPageParameterException(errors);
        }
        return new PageQuery(true, page, size);
    }

    public long offset() {
        return (long) page * size;
    }

    private static Integer parseInteger(String field, String raw, Map<String, String> errors) {
        if (raw.isBlank()) {
            errors.put(field, "必须为整数");
            return null;
        }
        try {
            return Integer.parseInt(raw.strip());
        } catch (NumberFormatException exception) {
            errors.put(field, "必须为整数");
            return null;
        }
    }
}

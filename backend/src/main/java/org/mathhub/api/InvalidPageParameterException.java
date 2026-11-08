package org.mathhub.api;

import java.util.LinkedHashMap;
import java.util.Map;

/** Invalid page/size input, mapped to 400 with one or more field-scoped details entries. */
public class InvalidPageParameterException extends RuntimeException {
    private final Map<String, String> details;

    public InvalidPageParameterException(String field, String reason) {
        this(Map.of(field, reason));
    }

    public InvalidPageParameterException(Map<String, String> details) {
        super(details.values().stream().findFirst().orElse("分页参数无效"));
        this.details = Map.copyOf(new LinkedHashMap<>(details));
    }

    public String getField() {
        return details.keySet().iterator().next();
    }

    public Map<String, String> getDetails() {
        return details;
    }
}

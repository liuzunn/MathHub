package org.mathhub.api;

/** Invalid page/size input, mapped to 400 with a field-scoped details entry. */
public class InvalidPageParameterException extends RuntimeException {
    private final String field;

    public InvalidPageParameterException(String field, String reason) {
        super(reason);
        this.field = field;
    }

    public String getField() {
        return field;
    }
}

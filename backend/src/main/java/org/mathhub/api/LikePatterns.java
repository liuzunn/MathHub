package org.mathhub.api;

/** Escapes LIKE wildcards so user input matches literally, using MySQL's default backslash escape. */
public final class LikePatterns {
    private LikePatterns() {
    }

    public static String contains(String raw) {
        String value = raw == null ? "" : raw.strip();
        String escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_");
        return "%" + escaped + "%";
    }
}

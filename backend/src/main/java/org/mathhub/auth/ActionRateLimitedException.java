package org.mathhub.auth;

/**
 * Thrown when an authenticated, sensitive action (for example changing a password) is attempted too
 * often. Separate from {@link LoginRateLimitedException} because the message shown to the user differs.
 */
public class ActionRateLimitedException extends RuntimeException {
    private final long retryAfterSeconds;

    public ActionRateLimitedException(long retryAfterSeconds) {
        super("Too many attempts");
        this.retryAfterSeconds = retryAfterSeconds;
    }

    public long getRetryAfterSeconds() {
        return retryAfterSeconds;
    }
}

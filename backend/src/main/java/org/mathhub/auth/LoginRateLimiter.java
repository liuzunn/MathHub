package org.mathhub.auth;

import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * In-memory failed-login throttle. A single-instance deployment owns one counter map; if the API
 * is ever scaled out this needs a shared store, so the limitation is documented in the deployment notes.
 */
@Component
public class LoginRateLimiter {
    private final Map<String, Window> windows = new ConcurrentHashMap<>();
    private final int maxAttempts;
    private final Duration window;
    private final Duration block;

    public LoginRateLimiter(
            @Value("${mathhub.auth.login.max-attempts:5}") int maxAttempts,
            @Value("${mathhub.auth.login.window:PT10M}") Duration window,
            @Value("${mathhub.auth.login.block:PT5M}") Duration block) {
        this.maxAttempts = Math.max(maxAttempts, 1);
        this.window = window;
        this.block = block;
    }

    /** Seconds until the key may try again, or 0 when it is currently allowed. */
    public long retryAfterSeconds(String key) {
        Window current = windows.get(key);
        Instant now = Instant.now();
        if (current == null || current.blockedUntil() == null || !current.blockedUntil().isAfter(now)) {
            return 0;
        }
        long seconds = Duration.between(now, current.blockedUntil()).toSeconds();
        // Round any partial second up so the client never receives "retry in 0 seconds".
        return Math.max(seconds, 1);
    }

    public void recordFailure(String key) {
        Instant now = Instant.now();
        windows.compute(key, (ignored, current) -> {
            if (current == null || windowExpired(current, now)) {
                return new Window(1, now, null);
            }
            int failures = current.failures() + 1;
            if (failures >= maxAttempts) {
                return new Window(failures, current.firstFailure(), now.plus(block));
            }
            return new Window(failures, current.firstFailure(), null);
        });
        if (windows.size() > 5000) {
            windows.entrySet().removeIf(entry -> windowExpired(entry.getValue(), now));
        }
    }

    public void reset(String key) {
        windows.remove(key);
    }

    private boolean windowExpired(Window current, Instant now) {
        if (current.blockedUntil() != null) {
            return now.isAfter(current.blockedUntil());
        }
        return now.isAfter(current.firstFailure().plus(window));
    }

    private record Window(int failures, Instant firstFailure, Instant blockedUntil) {
    }
}

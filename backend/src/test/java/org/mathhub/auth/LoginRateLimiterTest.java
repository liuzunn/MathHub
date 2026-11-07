package org.mathhub.auth;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Duration;
import org.junit.jupiter.api.Test;

class LoginRateLimiterTest {

    @Test
    void blocksAfterConfiguredFailures() {
        LoginRateLimiter limiter = new LoginRateLimiter(3, Duration.ofMinutes(10), Duration.ofMinutes(5));

        limiter.recordFailure("student|127.0.0.1");
        limiter.recordFailure("student|127.0.0.1");
        assertEquals(0, limiter.retryAfterSeconds("student|127.0.0.1"));

        limiter.recordFailure("student|127.0.0.1");
        assertTrue(limiter.retryAfterSeconds("student|127.0.0.1") > 0);
    }

    @Test
    void successfulLoginClearsFailures() {
        LoginRateLimiter limiter = new LoginRateLimiter(2, Duration.ofMinutes(10), Duration.ofMinutes(5));
        limiter.recordFailure("student|10.0.0.1");
        limiter.reset("student|10.0.0.1");
        limiter.recordFailure("student|10.0.0.1");

        assertEquals(0, limiter.retryAfterSeconds("student|10.0.0.1"));
    }

    @Test
    void blockExpiresAndStartsAFreshWindow() throws InterruptedException {
        LoginRateLimiter limiter = new LoginRateLimiter(2, Duration.ofMinutes(10), Duration.ofMillis(80));
        limiter.recordFailure("student|10.0.0.2");
        limiter.recordFailure("student|10.0.0.2");
        assertTrue(limiter.retryAfterSeconds("student|10.0.0.2") > 0);

        Thread.sleep(150);
        assertEquals(0, limiter.retryAfterSeconds("student|10.0.0.2"));

        limiter.recordFailure("student|10.0.0.2");
        assertEquals(0, limiter.retryAfterSeconds("student|10.0.0.2"));
    }
}

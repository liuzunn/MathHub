package org.mathhub.api;

import static org.junit.jupiter.api.Assertions.assertEquals;

import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.junit.jupiter.api.Test;

class PaginationMetricsTest {

    @Test
    void recordsLegacyCallsPerEndpoint() {
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        PaginationMetrics metrics = new PaginationMetrics(registry);

        metrics.recordLegacy("GET /api/v1/courses");
        metrics.recordLegacy("GET /api/v1/courses");
        metrics.recordLegacy("GET /api/v1/chat/sessions");

        assertEquals(2.0, registry.get(PaginationMetrics.LEGACY_COUNTER)
                .tag("endpoint", "GET /api/v1/courses").counter().count());
        assertEquals(1.0, registry.get(PaginationMetrics.LEGACY_COUNTER)
                .tag("endpoint", "GET /api/v1/chat/sessions").counter().count());
    }
}

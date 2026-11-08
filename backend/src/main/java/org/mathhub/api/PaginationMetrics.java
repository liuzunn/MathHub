package org.mathhub.api;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.stereotype.Component;

/**
 * Aggregatable legacy-pagination counter. Keeps the D5 removal gate measurable instead of
 * relying on log scraping; metrics are exposed read-only to administrators.
 */
@Component
public class PaginationMetrics {
    public static final String LEGACY_COUNTER = "mathhub.pagination.legacy";
    private final MeterRegistry registry;

    public PaginationMetrics(MeterRegistry registry) {
        this.registry = registry;
    }

    public void recordLegacy(String endpoint) {
        Counter.builder(LEGACY_COUNTER)
                .description("List requests that still use the legacy array response")
                .tag("endpoint", endpoint)
                .register(registry)
                .increment();
    }
}

package org.mathhub.analysis;

import com.fasterxml.jackson.databind.JsonNode;

/** Browser-facing views for the analysis module. Nullable columns stay nullable (no Map.of). */
public final class AnalysisViews {
    private AnalysisViews() {
    }

    public record DatasetView(
            long id,
            String title,
            Long courseId,
            long uploaderId,
            Integer rowCount,
            Integer columnCount,
            String sha256,
            String status,
            String errorCode,
            String errorMessage,
            String createdAt,
            JsonNode variables) {
    }

    public record RunView(
            long id,
            long datasetId,
            String mode,
            String status,
            JsonNode plan,
            JsonNode result,
            String interpretation,
            String modelName,
            JsonNode warnings,
            Long durationMs,
            String createdAt,
            String finishedAt,
            String errorCode,
            String errorMessage) {
    }
}

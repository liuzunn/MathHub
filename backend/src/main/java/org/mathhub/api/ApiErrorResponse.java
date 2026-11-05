package org.mathhub.api;

public record ApiErrorResponse(String code, String message, String traceId, Object details) {}

package org.mathhub.api;

import jakarta.servlet.http.HttpServletRequest;
import java.util.Map;
import java.util.UUID;
import java.util.stream.Collectors;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.mathhub.auth.ActionRateLimitedException;
import org.mathhub.auth.LoginRateLimitedException;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.server.ResponseStatusException;

@RestControllerAdvice
public class ApiExceptionHandler {
    private static final Logger LOG = LoggerFactory.getLogger(ApiExceptionHandler.class);
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ApiErrorResponse> invalidRequest(MethodArgumentNotValidException exception) {
        Map<String, String> details = exception.getBindingResult().getFieldErrors().stream()
                .collect(Collectors.toMap(
                        error -> error.getField(),
                        error -> error.getDefaultMessage() == null ? "Invalid value" : error.getDefaultMessage(),
                        (first, ignored) -> first));
        return error(HttpStatus.BAD_REQUEST, "VALIDATION_FAILED", "请检查提交内容。", details);
    }

    @ExceptionHandler(DuplicateKeyException.class)
    public ResponseEntity<ApiErrorResponse> duplicateKey() {
        return error(HttpStatus.CONFLICT, "DUPLICATE_VALUE", "用户名或邮箱已被使用。", null);
    }

    @ExceptionHandler(DataIntegrityViolationException.class)
    public ResponseEntity<ApiErrorResponse> invalidRelation() {
        return error(HttpStatus.CONFLICT, "RELATION_CONFLICT", "关联数据不存在或违反唯一性约束。", null);
    }

    @ExceptionHandler(InvalidPageParameterException.class)
    public ResponseEntity<ApiErrorResponse> invalidPageParameter(InvalidPageParameterException exception) {
        return error(HttpStatus.BAD_REQUEST, "VALIDATION_FAILED", "请检查分页参数。",
                exception.getDetails());
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ApiErrorResponse> typeMismatch(MethodArgumentTypeMismatchException exception) {
        String field = exception.getName();
        Class<?> requiredType = exception.getRequiredType();
        String reason = requiredType != null && Number.class.isAssignableFrom(requiredType)
                ? "必须为数字" : "参数格式不正确";
        return error(HttpStatus.BAD_REQUEST, "VALIDATION_FAILED", "请检查请求参数。", Map.of(field, reason));
    }

    @ExceptionHandler(NumberFormatException.class)
    public ResponseEntity<ApiErrorResponse> numberFormat(NumberFormatException exception) {
        return error(HttpStatus.BAD_REQUEST, "VALIDATION_FAILED", "参数格式不正确。", null);
    }

    @ExceptionHandler(ResponseStatusException.class)
    public ResponseEntity<ApiErrorResponse> responseStatus(ResponseStatusException exception) {
        HttpStatus status = HttpStatus.valueOf(exception.getStatusCode().value());
        return error(status, "REQUEST_FAILED", exception.getReason() == null ? "请求未完成。" : exception.getReason(), null);
    }

    @ExceptionHandler(LoginRateLimitedException.class)
    public ResponseEntity<ApiErrorResponse> loginRateLimited(LoginRateLimitedException exception) {
        long retryAfter = exception.getRetryAfterSeconds();
        return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                .header("Retry-After", String.valueOf(retryAfter))
                .body(new ApiErrorResponse("TOO_MANY_REQUESTS",
                        "登录尝试过于频繁，请在 " + retryAfter + " 秒后重试。",
                        UUID.randomUUID().toString(), Map.of("retryAfterSeconds", retryAfter)));
    }

    @ExceptionHandler(ActionRateLimitedException.class)
    public ResponseEntity<ApiErrorResponse> actionRateLimited(ActionRateLimitedException exception) {
        long retryAfter = exception.getRetryAfterSeconds();
        return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                .header("Retry-After", String.valueOf(retryAfter))
                .body(new ApiErrorResponse("TOO_MANY_REQUESTS",
                        "操作过于频繁，请在 " + retryAfter + " 秒后重试。",
                        UUID.randomUUID().toString(), Map.of("retryAfterSeconds", retryAfter)));
    }

    @ExceptionHandler(MaxUploadSizeExceededException.class)
    public ResponseEntity<ApiErrorResponse> uploadTooLarge() {
        return error(HttpStatus.PAYLOAD_TOO_LARGE, "UPLOAD_TOO_LARGE", "上传文件超过大小限制。", null);
    }

    @ExceptionHandler(AccessDeniedException.class)
    public ResponseEntity<ApiErrorResponse> accessDenied() {
        return error(HttpStatus.FORBIDDEN, "ACCESS_DENIED", "当前账号无权访问此资源。", null);
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiErrorResponse> unexpected(HttpServletRequest request, Exception exception) {
        LOG.error("Unhandled exception for {} {}", request.getMethod(), request.getRequestURI(), exception);
        return error(HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "服务暂时无法完成请求。", null);
    }

    private ResponseEntity<ApiErrorResponse> error(HttpStatus status, String code, String message, Object details) {
        return ResponseEntity.status(status)
                .body(new ApiErrorResponse(code, message, UUID.randomUUID().toString(), details));
    }
}
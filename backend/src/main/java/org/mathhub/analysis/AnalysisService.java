package org.mathhub.analysis;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Supplier;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.mathhub.ai.AiInternalClient;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.resources.LocalFileStorage;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.DefaultTransactionDefinition;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import static org.springframework.http.HttpStatus.*;

/**
 * Analysis module service. AI calls deliberately stay outside transactions: runs are created in a
 * short transaction, the AI service is called without holding a database connection, and the
 * terminal state is written in a second short transaction (see batch-A contract §3.2).
 */
@Service
public class AnalysisService {
    static final String STATUS_PROBING = "probing";
    static final String STATUS_READY = "ready";
    static final String STATUS_FAILED = "failed";
    static final String STATUS_RUNNING = "running";
    static final String STATUS_SUCCEEDED = "succeeded";
    static final String ERROR_FILE_INVALID = "analysis_file_invalid";
    static final String ERROR_AI_UNAVAILABLE = "analysis_ai_unavailable";
    static final String ERROR_TOO_LARGE = "analysis_too_large";
    static final String ERROR_RUN_FAILED = "analysis_run_failed";
    static final String XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    static final long MAX_REPORT_BYTES = 5L * 1024 * 1024;
    private static final Logger LOG = LoggerFactory.getLogger(AnalysisService.class);
    private static final String AI_UNAVAILABLE_MESSAGE = "分析服务暂不可用，请稍后重试。";
    private static final DateTimeFormatter FILE_DATE = DateTimeFormatter.ofPattern("yyyyMMdd");
    private static final String DATASET_COLUMNS = "d.id,d.course_id,d.uploader_id,d.title,d.original_filename,"
            + "d.storage_key,d.mime_type,d.size_bytes,d.sha256,d.row_count,d.column_count,d.columns_json,"
            + "d.status,d.error_code,d.error_message,d.created_at";
    private static final String DATASET_SELECT = "SELECT " + DATASET_COLUMNS + " FROM analysis_datasets d ";
    private static final String RUN_COLUMNS = "id,dataset_id,requested_by,analysis_type,plan_json,status,result_json,"
            + "interpretation,model_name,warnings_json,error_code,error_message,duration_ms,created_at,finished_at";

    private final JdbcTemplate jdbc;
    private final LocalFileStorage storage;
    private final AiInternalClient ai;
    private final ObjectMapper objectMapper;
    private final PlatformTransactionManager transactionManager;
    private final long maxFileBytes;
    private final int maxRows;
    private final int maxColumns;
    private final ConcurrentMap<Long, AtomicInteger> inFlightRuns = new ConcurrentHashMap<>();

    public AnalysisService(JdbcTemplate jdbc, LocalFileStorage storage, AiInternalClient ai,
            ObjectMapper objectMapper, PlatformTransactionManager transactionManager,
            @Value("${mathhub.analysis.max-file-bytes:10485760}") long maxFileBytes,
            @Value("${mathhub.analysis.max-rows:20000}") int maxRows,
            @Value("${mathhub.analysis.max-columns:60}") int maxColumns) {
        this.jdbc = jdbc;
        this.storage = storage;
        this.ai = ai;
        this.objectMapper = objectMapper;
        this.transactionManager = transactionManager;
        this.maxFileBytes = maxFileBytes;
        this.maxRows = maxRows;
        this.maxColumns = maxColumns;
    }

    public AnalysisViews.DatasetView upload(String title, Long courseId, MultipartFile file, MathHubUserPrincipal user) {
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(BAD_REQUEST, "请选择一个数据文件。");
        }
        if (file.getSize() > maxFileBytes) {
            throw new ResponseStatusException(PAYLOAD_TOO_LARGE, "数据文件超过 " + limitMegabytes() + " MiB 限制。");
        }
        String cleanTitle = title(title);
        String rawFilename = file.getOriginalFilename();
        String extension = extension(rawFilename);
        if (!"csv".equals(extension) && !"xlsx".equals(extension)) {
            throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE, "仅支持 CSV 与 XLSX 数据文件。");
        }
        String mimeType = "csv".equals(extension) ? "text/csv" : XLSX_MIME;
        String originalFilename = filename(rawFilename, "dataset." + extension);
        byte[] bytes;
        try {
            bytes = file.getBytes();
        } catch (IOException exception) {
            throw new ResponseStatusException(BAD_REQUEST, "无法读取上传文件。");
        }
        if (bytes.length == 0) {
            throw new ResponseStatusException(BAD_REQUEST, "数据文件不能为空。");
        }
        validateContent(bytes, extension);
        String storageKey;
        try {
            storageKey = storage.store(file, extension);
        } catch (IOException exception) {
            throw new ResponseStatusException(INTERNAL_SERVER_ERROR, "数据文件保存失败。");
        }
        long datasetId;
        try {
            jdbc.update("INSERT INTO analysis_datasets(course_id,uploader_id,title,original_filename,storage_key,mime_type,size_bytes,sha256,status) VALUES(?,?,?,?,?,?,?,?, 'probing')",
                    courseId, user.getId(), cleanTitle, originalFilename, storageKey, mimeType,
                    (long) bytes.length, sha256(bytes));
            datasetId = lastInsertId();
            audit(user.getId(), "analysis.dataset.uploaded", "analysis_dataset", datasetId);
        } catch (RuntimeException exception) {
            storage.deleteQuietly(storageKey);
            throw exception;
        }
        profileDataset(datasetId, originalFilename, bytes);
        return get(datasetId);
    }

    public AnalysisViews.DatasetView reprofile(long datasetId, MathHubUserPrincipal user) {
        DatasetRow dataset = datasetRow(datasetId);
        byte[] bytes;
        try {
            bytes = Files.readAllBytes(storage.resolve(dataset.storageKey()));
        } catch (IOException exception) {
            throw new ResponseStatusException(NOT_FOUND, "数据文件不存在，无法重新画像。");
        }
        jdbc.update("UPDATE analysis_datasets SET status='probing', error_code=NULL, error_message=NULL WHERE id=?",
                datasetId);
        profileDataset(datasetId, dataset.originalFilename(), bytes);
        return get(datasetId);
    }

    public PageResponse<AnalysisViews.DatasetView> list(MathHubUserPrincipal user, PageQuery query, Long courseId) {
        PageQuery effective = query.paged() ? query : new PageQuery(true, 0, PageQuery.DEFAULT_SIZE);
        boolean admin = user.getRoleCodes().contains("admin");
        StringBuilder where = new StringBuilder("""
                WHERE (d.uploader_id = ? OR ? = 1 OR (d.course_id IS NOT NULL AND (c.owner_id = ? OR EXISTS (
                    SELECT 1 FROM course_members cm WHERE cm.course_id = d.course_id AND cm.user_id = ?))))""");
        List<Object> arguments = new ArrayList<>(List.of(
                user.getId(), admin ? 1 : 0, user.getId(), user.getId()));
        if (courseId != null) {
            where.append(" AND d.course_id = ?");
            arguments.add(courseId);
        }
        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM analysis_datasets d "
                + "LEFT JOIN courses c ON c.id = d.course_id " + where, Long.class, arguments.toArray());
        List<Object> pageArguments = new ArrayList<>(arguments);
        pageArguments.add(effective.size());
        pageArguments.add(effective.offset());
        List<AnalysisViews.DatasetView> items = jdbc.query(DATASET_SELECT
                        + "LEFT JOIN courses c ON c.id = d.course_id " + where
                        + " ORDER BY d.created_at DESC, d.id DESC LIMIT ? OFFSET ?",
                (result, rowNumber) -> view(mapDataset(result)), pageArguments.toArray());
        return PageResponse.of(items, total == null ? 0 : total, effective);
    }

    public AnalysisViews.DatasetView get(long datasetId) {
        return view(datasetRow(datasetId));
    }

    public PageResponse<AnalysisViews.RunView> listRuns(long datasetId, PageQuery query) {
        PageQuery effective = query.paged() ? query : new PageQuery(true, 0, PageQuery.DEFAULT_SIZE);
        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM analysis_runs WHERE dataset_id = ?",
                Long.class, datasetId);
        List<Object> pageArguments = new ArrayList<>(List.of(datasetId, effective.size(), effective.offset()));
        List<AnalysisViews.RunView> items = jdbc.query("SELECT " + RUN_COLUMNS
                        + " FROM analysis_runs WHERE dataset_id = ? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (result, rowNumber) -> runView(mapRun(result)), pageArguments.toArray());
        return PageResponse.of(items, total == null ? 0 : total, effective);
    }

    public DownloadView download(long datasetId) {
        DatasetRow dataset = datasetRow(datasetId);
        try {
            return new DownloadView(Files.readAllBytes(storage.resolve(dataset.storageKey())),
                    dataset.originalFilename(), dataset.mimeType());
        } catch (IOException exception) {
            throw new ResponseStatusException(NOT_FOUND, "数据文件不存在。");
        }
    }

    public void delete(long datasetId, MathHubUserPrincipal user) {
        DatasetRow dataset = datasetRow(datasetId);
        audit(user.getId(), "analysis.dataset.deleted", "analysis_dataset", datasetId);
        inTransaction(() -> {
            jdbc.update("DELETE FROM analysis_runs WHERE dataset_id = ?", datasetId);
            jdbc.update("DELETE FROM analysis_datasets WHERE id = ?", datasetId);
            return null;
        });
        // The file is removed only after the transaction committed: a failed unlink is a warning
        // for the future cleanup job, never a reason to roll back a committed delete.
        storage.deleteQuietly(dataset.storageKey());
    }

    public AnalysisViews.RunView run(long datasetId, RunSubmission submission, MathHubUserPrincipal user) {
        DatasetRow dataset = datasetRow(datasetId);
        String mode = mode(submission);
        if (!STATUS_READY.equals(dataset.status())) {
            throw new ResponseStatusException(CONFLICT, "数据集尚未完成画像，请先重试画像。");
        }
        acquireRun(user.getId());
        try {
            byte[] bytes = readDatasetBytes(dataset);
            String specJson = specJson(submission, mode);
            long runId = inTransaction(() -> {
                jdbc.update("INSERT INTO analysis_runs(dataset_id,requested_by,analysis_type,status) VALUES(?,?,?, 'running')",
                        datasetId, user.getId(), mode);
                return lastInsertId();
            });
            long startedAt = System.nanoTime();
            Map<?, ?> response;
            try {
                response = ai.analysisRun(bytes, dataset.originalFilename(), specJson);
            } catch (RestClientResponseException exception) {
                long durationMs = durationMillis(startedAt);
                if (exception.getStatusCode().is4xxClientError()) {
                    failRun(runId, user, ERROR_FILE_INVALID, "分析请求无法完成，请检查数据与变量设置。", durationMs);
                    throw new ResponseStatusException(UNPROCESSABLE_ENTITY, "分析请求无法完成，请检查数据与变量设置。");
                }
                LOG.warn("analysis run failed runId={} code={}", runId, ERROR_AI_UNAVAILABLE);
                failRun(runId, user, ERROR_AI_UNAVAILABLE, AI_UNAVAILABLE_MESSAGE, durationMs);
                throw new ResponseStatusException(BAD_GATEWAY, AI_UNAVAILABLE_MESSAGE);
            } catch (RestClientException exception) {
                long durationMs = durationMillis(startedAt);
                LOG.warn("analysis run unavailable runId={}", runId);
                failRun(runId, user, ERROR_AI_UNAVAILABLE, AI_UNAVAILABLE_MESSAGE, durationMs);
                throw new ResponseStatusException(BAD_GATEWAY, AI_UNAVAILABLE_MESSAGE);
            }
            long durationMs = durationMillis(startedAt);
            JsonNode document = extractDocument(response);
            String resultJson = document == null ? null : json(document);
            if (resultJson == null) {
                failRun(runId, user, ERROR_RUN_FAILED, "分析结果为空，请稍后重试。", durationMs);
                throw new ResponseStatusException(BAD_GATEWAY, "分析结果为空，请稍后重试。");
            }
            String interpretation = text(document.get("interpretation"));
            if (interpretation == null) {
                interpretation = text(document.get("narrative"));
            }
            String planJson = json(document.get("plan"));
            String warningsJson = json(warnings(document));
            String modelName = text(document.get("model"));
            String storedInterpretation = interpretation;
            String storedModel = modelName;
            long storedDuration = durationMs;
            inTransaction(() -> {
                jdbc.update("UPDATE analysis_runs SET status='succeeded', plan_json=?, result_json=?, interpretation=?, model_name=?, warnings_json=?, error_code=NULL, error_message=NULL, duration_ms=?, finished_at=UTC_TIMESTAMP() WHERE id=?",
                        planJson, resultJson, storedInterpretation, storedModel, warningsJson, storedDuration, runId);
                return null;
            });
            audit(user.getId(), "analysis.run.created", "analysis_run", runId);
            return runView(runRow(runId));
        } finally {
            releaseRun(user.getId());
        }
    }

    public AnalysisViews.RunView getRun(long runId) {
        return runView(runRow(runId));
    }

    public ReportView report(long runId) {
        RunRow run = runRow(runId);
        if (!STATUS_SUCCEEDED.equals(run.status())) {
            throw new ResponseStatusException(CONFLICT, "该分析尚未成功完成，无法导出报告。");
        }
        DatasetRow dataset = datasetRow(run.datasetId());
        JsonNode document = readTree(run.resultJson());
        if (document == null) {
            throw new ResponseStatusException(CONFLICT, "分析结果缺失，无法导出报告。");
        }
        JsonNode reportDocument = reportDocument(document, run.interpretation());
        byte[] content;
        try {
            content = ai.analysisReport(reportDocument);
        } catch (RestClientException exception) {
            throw new ResponseStatusException(BAD_GATEWAY, "报告生成服务暂不可用，请稍后重试。");
        }
        if (content == null || content.length == 0) {
            throw new ResponseStatusException(BAD_GATEWAY, "报告生成失败，请稍后重试。");
        }
        if (content.length > MAX_REPORT_BYTES) {
            throw new ResponseStatusException(BAD_GATEWAY, "报告文件超过 5 MiB，无法下载。");
        }
        String date = LocalDate.now(ZoneOffset.UTC).format(FILE_DATE);
        String title = dataset.title() == null || dataset.title().isBlank() ? "数据集" : dataset.title().strip();
        // Keep the .docx suffix: the sanitizer truncates to 200 characters, so shorten the title part.
        int titleBudget = Math.max(1, 200 - "分析报告-".length() - 1 - date.length() - ".docx".length());
        if (title.length() > titleBudget) {
            title = title.substring(0, titleBudget);
        }
        return new ReportView(content, filename("分析报告-" + title + "-" + date + ".docx", "分析报告.docx"));
    }

    /**
     * Batch B contract §1.2: attach the persisted AI interpretation to the POC result document sent
     * to the report builder. A blank interpretation keeps the batch-A payload untouched, and the
     * deep copy guarantees the stored result_json node itself is never mutated.
     */
    private JsonNode reportDocument(JsonNode document, String interpretation) {
        if (interpretation == null || interpretation.isBlank() || !document.isObject()) {
            return document;
        }
        ObjectNode enriched = ((ObjectNode) document).deepCopy();
        enriched.put("interpretation", interpretation);
        return enriched;
    }

    /** POC result documents keep warnings under meta/dataset; accept both plus a top-level array. */
    private JsonNode warnings(JsonNode document) {
        JsonNode warnings = document.get("warnings");
        if (warnings == null) {
            warnings = document.path("meta").path("warnings");
        }
        if (warnings.isMissingNode()) {
            warnings = document.path("dataset").path("warnings");
        }
        return warnings.isMissingNode() ? null : warnings;
    }

    private void profileDataset(long datasetId, String filename, byte[] bytes) {
        try {
            Map<?, ?> profile = ai.analysisProfile(bytes, filename, "{}");
            applyProfile(datasetId, profile);
        } catch (RestClientResponseException exception) {
            if (exception.getStatusCode().is4xxClientError()) {
                failDataset(datasetId, ERROR_FILE_INVALID, "数据文件无法解析，请检查文件格式、表头与编码。");
                throw new ResponseStatusException(UNPROCESSABLE_ENTITY, "数据文件无法解析，请检查文件格式、表头与编码。");
            }
            LOG.warn("analysis profile unavailable datasetId={}", datasetId);
            failDataset(datasetId, ERROR_AI_UNAVAILABLE, "分析服务暂不可用，请稍后重试画像。");
            throw new ResponseStatusException(BAD_GATEWAY, "分析服务暂不可用，请稍后重试画像。");
        } catch (RestClientException exception) {
            LOG.warn("analysis profile unavailable datasetId={}", datasetId);
            failDataset(datasetId, ERROR_AI_UNAVAILABLE, "分析服务暂不可用，请稍后重试画像。");
            throw new ResponseStatusException(BAD_GATEWAY, "分析服务暂不可用，请稍后重试画像。");
        }
    }

    private void applyProfile(long datasetId, Map<?, ?> profile) {
        Map<?, ?> dataset = asMap(profile == null ? null : profile.get("dataset"));
        Integer rows = intValue(dataset, "rows", "n_rows");
        Integer columns = intValue(dataset, "columns", "n_columns");
        if ((rows != null && rows > maxRows) || (columns != null && columns > maxColumns)) {
            String message = "数据行数或列数超过分析上限（" + maxRows + " 行 / " + maxColumns + " 列）。";
            failDataset(datasetId, ERROR_TOO_LARGE, message);
            throw new ResponseStatusException(PAYLOAD_TOO_LARGE, message);
        }
        jdbc.update("UPDATE analysis_datasets SET status='ready', row_count=?, column_count=?, columns_json=?, error_code=NULL, error_message=NULL WHERE id=?",
                rows, columns, json(profile), datasetId);
    }

    private void failDataset(long datasetId, String errorCode, String message) {
        jdbc.update("UPDATE analysis_datasets SET status='failed', error_code=?, error_message=? WHERE id=?",
                errorCode, truncate(message), datasetId);
    }

    private void failRun(long runId, MathHubUserPrincipal user, String errorCode, String message, long durationMs) {
        inTransaction(() -> {
            jdbc.update("UPDATE analysis_runs SET status='failed', error_code=?, error_message=?, duration_ms=?, finished_at=UTC_TIMESTAMP() WHERE id=?",
                    errorCode, truncate(message), durationMs, runId);
            return null;
        });
        audit(user.getId(), "analysis.run.created", "analysis_run", runId);
    }

    private String mode(RunSubmission submission) {
        String mode = submission == null || submission.mode() == null ? null : submission.mode().strip();
        if (!"auto".equals(mode) && !"explicit".equals(mode)) {
            throw new ResponseStatusException(BAD_REQUEST, "运行模式必须是 auto 或 explicit。");
        }
        return mode;
    }

    private String specJson(RunSubmission submission, String mode) {
        ObjectNode spec = objectMapper.createObjectNode();
        spec.put("mode", mode);
        if (submission.goal() != null && !submission.goal().isBlank()) {
            spec.put("goal", submission.goal().strip());
        }
        if (submission.variables() != null) {
            spec.set("variables", submission.variables());
        }
        if (submission.typeOverrides() != null) {
            spec.set("typeOverrides", submission.typeOverrides());
        }
        if (submission.options() != null) {
            spec.set("options", submission.options());
        }
        try {
            return objectMapper.writeValueAsString(spec);
        } catch (JsonProcessingException exception) {
            throw new ResponseStatusException(BAD_REQUEST, "运行参数无法解析。");
        }
    }

    private byte[] readDatasetBytes(DatasetRow dataset) {
        try {
            return Files.readAllBytes(storage.resolve(dataset.storageKey()));
        } catch (IOException exception) {
            throw new ResponseStatusException(NOT_FOUND, "数据文件不存在，无法运行分析。");
        }
    }

    private DatasetRow datasetRow(long datasetId) {
        try {
            return jdbc.queryForObject(DATASET_SELECT + "WHERE d.id = ?",
                    (result, rowNumber) -> mapDataset(result), datasetId);
        } catch (EmptyResultDataAccessException exception) {
            throw new ResponseStatusException(NOT_FOUND, "数据集不存在。");
        }
    }

    private RunRow runRow(long runId) {
        try {
            return jdbc.queryForObject("SELECT " + RUN_COLUMNS + " FROM analysis_runs WHERE id = ?",
                    (result, rowNumber) -> mapRun(result), runId);
        } catch (EmptyResultDataAccessException exception) {
            throw new ResponseStatusException(NOT_FOUND, "分析记录不存在。");
        }
    }

    private RunRow mapRun(ResultSet result) throws SQLException {
        return new RunRow(
                result.getLong("id"),
                result.getLong("dataset_id"),
                result.getString("analysis_type"),
                result.getString("plan_json"),
                result.getString("status"),
                result.getString("result_json"),
                result.getString("interpretation"),
                result.getString("model_name"),
                result.getString("warnings_json"),
                result.getString("error_code"),
                result.getString("error_message"),
                result.getObject("duration_ms", Integer.class),
                timestamp(result, "created_at"),
                timestamp(result, "finished_at"));
    }

    private DatasetRow mapDataset(ResultSet result) throws SQLException {
        return new DatasetRow(
                result.getLong("id"),
                result.getObject("course_id", Long.class),
                result.getLong("uploader_id"),
                result.getString("title"),
                result.getString("original_filename"),
                result.getString("storage_key"),
                result.getString("mime_type"),
                result.getLong("size_bytes"),
                result.getString("sha256"),
                result.getObject("row_count", Integer.class),
                result.getObject("column_count", Integer.class),
                result.getString("columns_json"),
                result.getString("status"),
                result.getString("error_code"),
                result.getString("error_message"),
                timestamp(result, "created_at"));
    }

    private AnalysisViews.DatasetView view(DatasetRow row) {
        return new AnalysisViews.DatasetView(row.id(), row.title(), row.courseId(), row.uploaderId(),
                row.rowCount(), row.columnCount(), row.sha256(), row.status(), row.errorCode(),
                row.errorMessage(), row.createdAt(), variables(row.columnsJson()));
    }

    private AnalysisViews.RunView runView(RunRow row) {
        return new AnalysisViews.RunView(row.id(), row.datasetId(), row.mode(), row.status(),
                readTree(row.planJson()), readTree(row.resultJson()), row.interpretation(), row.modelName(),
                readTree(row.warningsJson()), row.durationMs() == null ? null : row.durationMs().longValue(),
                row.createdAt(), row.finishedAt(), row.errorCode(), row.errorMessage());
    }

    private JsonNode variables(String columnsJson) {
        JsonNode profile = readTree(columnsJson);
        if (profile == null) {
            return null;
        }
        JsonNode variables = profile.path("variables");
        if (variables.isMissingNode() && profile.path("dataset").path("variables").isArray()) {
            variables = profile.path("dataset").path("variables");
        }
        return variables.isMissingNode() ? null : variables;
    }

    private JsonNode readTree(String value) {
        if (value == null || value.isBlank()) {
            return null;
        }
        try {
            return objectMapper.readTree(value);
        } catch (JsonProcessingException exception) {
            return null;
        }
    }

    private JsonNode extractDocument(Map<?, ?> response) {
        if (response == null) {
            return null;
        }
        Object result = response.get("result");
        Object document = result instanceof Map<?, ?> ? result : response;
        try {
            return objectMapper.valueToTree(document);
        } catch (IllegalArgumentException exception) {
            return null;
        }
    }

    private String json(Object value) {
        if (value == null) {
            return null;
        }
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return null;
        }
    }

    private Map<?, ?> asMap(Object value) {
        return value instanceof Map<?, ?> map ? map : null;
    }

    private Integer intValue(Map<?, ?> dataset, String... keys) {
        if (dataset == null) {
            return null;
        }
        for (String key : keys) {
            Object value = dataset.get(key);
            if (value instanceof Number number) {
                return number.intValue();
            }
            if (value instanceof String text) {
                try {
                    return Integer.parseInt(text.strip());
                } catch (NumberFormatException ignored) {
                    // fall through to the next alias
                }
            }
        }
        return null;
    }

    private String text(JsonNode node) {
        if (node == null || node.isNull() || node.isMissingNode()) {
            return null;
        }
        return node.isTextual() ? node.asText() : node.toString();
    }

    private long durationMillis(long startedAt) {
        return (System.nanoTime() - startedAt) / 1_000_000L;
    }

    private void acquireRun(long userId) {
        AtomicInteger counter = inFlightRuns.computeIfAbsent(userId, key -> new AtomicInteger());
        if (counter.incrementAndGet() > 1) {
            counter.decrementAndGet();
            throw new ResponseStatusException(TOO_MANY_REQUESTS, "已有分析正在运行，请等待完成后再试。");
        }
    }

    private void releaseRun(long userId) {
        inFlightRuns.computeIfPresent(userId, (key, counter) -> counter.decrementAndGet() <= 0 ? null : counter);
    }

    private <T> T inTransaction(Supplier<T> action) {
        TransactionStatus status = transactionManager.getTransaction(new DefaultTransactionDefinition());
        try {
            T result = action.get();
            transactionManager.commit(status);
            return result;
        } catch (RuntimeException exception) {
            transactionManager.rollback(status);
            throw exception;
        }
    }

    private void audit(long actorId, String action, String targetType, long targetId) {
        jdbc.update("INSERT INTO audit_logs(actor_id,action,target_type,target_id,trace_id) VALUES(?,?,?,?,?)",
                actorId, action, targetType, targetId, UUID.randomUUID().toString());
    }

    private long lastInsertId() {
        Long id = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        if (id == null) {
            throw new ResponseStatusException(INTERNAL_SERVER_ERROR, "数据保存失败。");
        }
        return id;
    }

    private String title(String title) {
        if (title == null || title.isBlank()) {
            throw new ResponseStatusException(BAD_REQUEST, "标题必填且不能超过 240 个字符。");
        }
        String value = title.strip();
        if (value.length() > 240) {
            throw new ResponseStatusException(BAD_REQUEST, "标题必填且不能超过 240 个字符。");
        }
        return value;
    }

    private String extension(String filename) {
        if (filename == null) {
            throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE, "仅支持 CSV 与 XLSX 数据文件。");
        }
        int dot = filename.lastIndexOf('.');
        if (dot < 0 || dot == filename.length() - 1) {
            throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE, "仅支持 CSV 与 XLSX 数据文件。");
        }
        return filename.substring(dot + 1).toLowerCase(Locale.ROOT);
    }

    private String filename(String filename, String fallback) {
        String value = filename == null
                ? fallback
                : filename.replace("\"", "").replace("\r", "").replace("\n", "");
        if (value.isBlank()) {
            value = fallback;
        }
        return value.substring(0, Math.min(200, value.length()));
    }

    private void validateContent(byte[] bytes, String extension) {
        if ("csv".equals(extension)) {
            validateCsv(bytes);
        } else {
            validateXlsx(bytes);
        }
    }

    private void validateCsv(byte[] bytes) {
        int start = bytes.length >= 3 && bytes[0] == (byte) 0xEF && bytes[1] == (byte) 0xBB && bytes[2] == (byte) 0xBF
                ? 3 : 0;
        String text;
        try {
            text = StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(bytes, start, bytes.length - start)).toString();
        } catch (CharacterCodingException exception) {
            throw new ResponseStatusException(BAD_REQUEST, "CSV 文件必须是 UTF-8 编码。");
        }
        String header = null;
        int lineStart = 0;
        while (lineStart < text.length()) {
            int lineEnd = text.indexOf('\n', lineStart);
            if (lineEnd < 0) {
                lineEnd = text.length();
            }
            String candidate = text.substring(lineStart, lineEnd).strip();
            if (!candidate.isEmpty()) {
                header = candidate;
                break;
            }
            lineStart = lineEnd + 1;
        }
        if (header == null) {
            throw new ResponseStatusException(BAD_REQUEST, "CSV 文件缺少表头。");
        }
        String[] fields = header.split(",", -1);
        if (fields.length < 2 || fields[0].strip().isEmpty()) {
            throw new ResponseStatusException(BAD_REQUEST, "CSV 表头至少需要两列且首列不能为空。");
        }
    }

    private void validateXlsx(byte[] bytes) {
        boolean contentTypes = false;
        boolean workbook = false;
        try (ZipInputStream zip = new ZipInputStream(new ByteArrayInputStream(bytes))) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                if ("[Content_Types].xml".equals(entry.getName())) {
                    contentTypes = true;
                }
                if ("xl/workbook.xml".equals(entry.getName())) {
                    workbook = true;
                }
            }
        } catch (IOException exception) {
            throw new ResponseStatusException(BAD_REQUEST, "无法读取上传文件。");
        }
        if (!contentTypes || !workbook) {
            throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE, "文件内容与 XLSX 扩展名不匹配。");
        }
    }

    private String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private String timestamp(ResultSet result, String column) throws SQLException {
        var value = result.getTimestamp(column);
        return value == null ? null : value.toInstant().toString();
    }

    private String truncate(String message) {
        return message.length() <= 500 ? message : message.substring(0, 500);
    }

    private String limitMegabytes() {
        return String.valueOf(maxFileBytes / (1024 * 1024));
    }

    public record RunSubmission(String mode, String goal, JsonNode variables, JsonNode typeOverrides,
            JsonNode options) {
    }

    public record DownloadView(byte[] content, String filename, String mimeType) {
    }

    public record ReportView(byte[] content, String filename) {
    }

    record DatasetRow(long id, Long courseId, long uploaderId, String title, String originalFilename,
            String storageKey, String mimeType, long sizeBytes, String sha256, Integer rowCount,
            Integer columnCount, String columnsJson, String status, String errorCode, String errorMessage,
            String createdAt) {
    }

    record RunRow(long id, long datasetId, String mode, String planJson, String status, String resultJson,
            String interpretation, String modelName, String warningsJson, String errorCode,
            String errorMessage, Integer durationMs, String createdAt, String finishedAt) {
    }
}

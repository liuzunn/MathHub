package org.mathhub.analysis;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.ArgumentMatchers.startsWith;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.mathhub.ai.AiInternalClient;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.resources.LocalFileStorage;
import org.mathhub.web.TestPrincipals;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.junit.jupiter.MockitoSettings;
import org.mockito.quality.Strictness;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
@MockitoSettings(strictness = Strictness.LENIENT)
class AnalysisServiceTest {
    private static final MathHubUserPrincipal STUDENT = TestPrincipals.of(7, "student01", "student");
    private static final MathHubUserPrincipal ADMIN = TestPrincipals.of(1, "admin01", "admin");
    private static final String CSV = "性别,分数\n男,3\n女,4\n";

    @Mock
    private JdbcTemplate jdbc;

    @Mock
    private LocalFileStorage storage;

    @Mock
    private AiInternalClient ai;

    @Mock
    private PlatformTransactionManager transactionManager;

    @Mock
    private TransactionStatus transactionStatus;

    private final ObjectMapper objectMapper = new ObjectMapper();

    @TempDir
    Path uploadDirectory;

    private AnalysisService service;

    @BeforeEach
    void setUp() {
        service = new AnalysisService(jdbc, storage, ai, objectMapper, transactionManager, 10485760L, 20000, 60);
        when(transactionManager.getTransaction(any())).thenReturn(transactionStatus);
    }

    @Test
    void uploadProfilesStoredFileAndMarksDatasetReady() throws Exception {
        Path file = writeFile("data.csv", CSV);
        when(storage.store(any(), eq("csv"))).thenReturn("key-1");
        stubStoredFile("key-1", file);
        stubLastInsertId(44L);
        stubDatasetRow(datasetRow(44L, null, 7L, "满意度调查", "ready", "key-1", "{\"variables\":[]}"));
        when(ai.analysisProfile(any(byte[].class), eq("data.csv"), eq("{}")))
                .thenAnswer(invocation -> profileResponse(10, 3));

        AnalysisViews.DatasetView view = service.upload("满意度调查", null, csvUpload(), STUDENT);

        assertEquals("ready", view.status());
        assertEquals(Integer.valueOf(10), view.rowCount());
        assertEquals(Integer.valueOf(3), view.columnCount());
        verify(ai).analysisProfile(any(byte[].class), eq("data.csv"), eq("{}"));
        verify(jdbc).update(startsWith("INSERT INTO analysis_datasets"), isNull(), eq(7L), eq("满意度调查"),
                eq("data.csv"), eq("key-1"), eq("text/csv"), eq((long) CSV.getBytes(StandardCharsets.UTF_8).length),
                eq(sha256(CSV)));
        verify(jdbc).update(startsWith("UPDATE analysis_datasets SET status='ready'"),
                eq(10), eq(3), contains("\"rows\""), eq(44L));
        verify(jdbc).update(contains("INSERT INTO audit_logs"), eq(7L), eq("analysis.dataset.uploaded"),
                eq("analysis_dataset"), eq(44L), anyString());
    }

    @Test
    void uploadRejectsUnsupportedExtension() throws Exception {
        MockMultipartFile upload = new MockMultipartFile("file", "data.txt", "text/plain",
                CSV.getBytes(StandardCharsets.UTF_8));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.upload("满意度调查", null, upload, STUDENT));

        assertEquals(HttpStatus.UNSUPPORTED_MEDIA_TYPE, exception.getStatusCode());
        verify(storage, never()).store(any(), anyString());
    }

    @Test
    void uploadRejectsOversizedFile() throws Exception {
        AnalysisService smallLimit = new AnalysisService(jdbc, storage, ai, objectMapper, transactionManager, 10L, 20000, 60);
        MockMultipartFile upload = csvUpload();

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> smallLimit.upload("满意度调查", null, upload, STUDENT));

        assertEquals(HttpStatus.PAYLOAD_TOO_LARGE, exception.getStatusCode());
        verify(storage, never()).store(any(), anyString());
    }

    @Test
    void uploadRejectsCsvWithoutTwoColumns() throws Exception {
        MockMultipartFile upload = new MockMultipartFile("file", "data.csv", "text/csv",
                "onlyheader\n".getBytes(StandardCharsets.UTF_8));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.upload("满意度调查", null, upload, STUDENT));

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
        verify(storage, never()).store(any(), anyString());
    }

    @Test
    void uploadRejectsNonUtf8Csv() throws Exception {
        MockMultipartFile upload = new MockMultipartFile("file", "data.csv", "text/csv",
                new byte[] {(byte) 0xC3, (byte) 0x28, 0x2C, 0x41});

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.upload("满意度调查", null, upload, STUDENT));

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
        assertEquals("CSV 文件必须是 UTF-8 编码。", exception.getReason());
        verify(storage, never()).store(any(), anyString());
    }

    @Test
    void uploadKeepsFileAndMarksFailedWhenProfileRejectsData() throws Exception {
        Path file = writeFile("data.csv", CSV);
        when(storage.store(any(), eq("csv"))).thenReturn("key-1");
        stubStoredFile("key-1", file);
        stubLastInsertId(44L);
        when(ai.analysisProfile(any(byte[].class), anyString(), anyString()))
                .thenThrow(new HttpClientErrorException(HttpStatus.UNPROCESSABLE_ENTITY));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.upload("满意度调查", null, csvUpload(), STUDENT));

        assertEquals(HttpStatus.UNPROCESSABLE_ENTITY, exception.getStatusCode());
        verify(jdbc).update(startsWith("UPDATE analysis_datasets SET status='failed'"),
                eq("analysis_file_invalid"), anyString(), eq(44L));
        // The file is kept so the user can retry the profile without re-uploading.
        verify(storage, never()).deleteQuietly(anyString());
    }

    @Test
    void uploadMarksFailedWhenAnalysisServiceIsUnavailable() throws Exception {
        Path file = writeFile("data.csv", CSV);
        when(storage.store(any(), eq("csv"))).thenReturn("key-1");
        stubStoredFile("key-1", file);
        stubLastInsertId(44L);
        when(ai.analysisProfile(any(byte[].class), anyString(), anyString()))
                .thenThrow(new ResourceAccessException("connect timed out"));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.upload("满意度调查", null, csvUpload(), STUDENT));

        assertEquals(HttpStatus.BAD_GATEWAY, exception.getStatusCode());
        verify(jdbc).update(startsWith("UPDATE analysis_datasets SET status='failed'"),
                eq("analysis_ai_unavailable"), anyString(), eq(44L));
    }

    @Test
    void uploadMarksFailedWhenProfileExceedsLimits() throws Exception {
        Path file = writeFile("data.csv", CSV);
        when(storage.store(any(), eq("csv"))).thenReturn("key-1");
        stubStoredFile("key-1", file);
        stubLastInsertId(44L);
        when(ai.analysisProfile(any(byte[].class), eq("data.csv"), eq("{}")))
                .thenAnswer(invocation -> profileResponse(30000, 3));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.upload("满意度调查", null, csvUpload(), STUDENT));

        assertEquals(HttpStatus.PAYLOAD_TOO_LARGE, exception.getStatusCode());
        verify(jdbc).update(startsWith("UPDATE analysis_datasets SET status='failed'"),
                eq("analysis_too_large"), anyString(), eq(44L));
    }

    @Test
    void reprofileReusesStoredFile() throws Exception {
        Path file = writeFile("data.csv", CSV);
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "failed", "key-11", null));
        stubStoredFile("key-11", file);
        when(ai.analysisProfile(any(byte[].class), eq("data.csv"), eq("{}")))
                .thenAnswer(invocation -> profileResponse(12, 4));

        service.reprofile(11L, STUDENT);

        verify(ai).analysisProfile(eq(CSV.getBytes(StandardCharsets.UTF_8)), eq("data.csv"), eq("{}"));
        verify(jdbc).update(startsWith("UPDATE analysis_datasets SET status='probing'"), eq(11L));
        verify(jdbc).update(startsWith("UPDATE analysis_datasets SET status='ready'"),
                eq(12), eq(4), anyString(), eq(11L));
    }

    @Test
    void deleteRemovesRunsThenDatasetBeforeDeletingFile() {
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));

        service.delete(11L, STUDENT);

        InOrder order = inOrder(jdbc, transactionManager, storage);
        order.verify(jdbc).update(contains("INSERT INTO audit_logs"), eq(7L), eq("analysis.dataset.deleted"),
                eq("analysis_dataset"), eq(11L), anyString());
        order.verify(jdbc).update(startsWith("DELETE FROM analysis_runs"), eq(11L));
        order.verify(jdbc).update(startsWith("DELETE FROM analysis_datasets"), eq(11L));
        order.verify(transactionManager).commit(transactionStatus);
        order.verify(storage).deleteQuietly("key-11");
    }

    @Test
    void listReturnsEnvelopeWithVisibilityWhereClause() {
        when(jdbc.queryForObject(contains("SELECT COUNT(*)"), eq(Long.class), any(Object[].class))).thenReturn(2L);
        when(jdbc.query(contains("FROM analysis_datasets d"), any(RowMapper.class), any(Object[].class)))
                .thenAnswer(invocation -> List.of(datasetView(11L)));

        PageQuery query = new PageQuery(true, 0, 20);
        PageResponse<AnalysisViews.DatasetView> page = service.list(STUDENT, query, null);

        assertEquals(2, page.total());
        assertEquals(0, page.page());
        assertEquals(20, page.size());
        assertEquals(1, page.items().size());
        ArgumentCaptor<Object[]> arguments = ArgumentCaptor.forClass(Object[].class);
        verify(jdbc).queryForObject(contains("SELECT COUNT(*)"), eq(Long.class), arguments.capture());
        List<Object> values = List.of(arguments.getValue());
        assertTrue(values.contains(7L));
        assertTrue(values.contains(0));
    }

    @Test
    void listForwardsCourseFilter() {
        when(jdbc.queryForObject(contains("SELECT COUNT(*)"), eq(Long.class), any(Object[].class))).thenReturn(0L);
        when(jdbc.query(contains("FROM analysis_datasets d"), any(RowMapper.class), any(Object[].class)))
                .thenAnswer(invocation -> List.of());

        PageResponse<AnalysisViews.DatasetView> page = service.list(ADMIN, new PageQuery(true, 1, 5), 3L);

        assertEquals(0, page.total());
        assertEquals(1, page.page());
        assertEquals(5, page.size());
        ArgumentCaptor<Object[]> arguments = ArgumentCaptor.forClass(Object[].class);
        verify(jdbc).queryForObject(contains("SELECT COUNT(*)"), eq(Long.class), arguments.capture());
        assertTrue(List.of(arguments.getValue()).contains(3L));
        assertTrue(List.of(arguments.getValue()).contains(1));
    }

    @Test
    void listReportsMissingDatasetAsNotFound() {
        when(jdbc.queryForObject(contains("FROM analysis_datasets d WHERE d.id"), any(RowMapper.class), eq(99L)))
                .thenThrow(new EmptyResultDataAccessException(1));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.get(99L));

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void listRunsReturnsEnvelopeForDataset() {
        when(jdbc.queryForObject(contains("COUNT(*) FROM analysis_runs"), eq(Long.class), eq(11L))).thenReturn(1L);
        when(jdbc.query(contains("FROM analysis_runs WHERE dataset_id"), any(RowMapper.class), any(Object[].class)))
                .thenAnswer(invocation -> List.of(new AnalysisViews.RunView(21L, 11L, "auto", "succeeded",
                        null, null, null, null, null, 1200L, "2026-12-01T08:00:00Z",
                        "2026-12-01T08:00:02Z", null, null)));

        PageResponse<AnalysisViews.RunView> page = service.listRuns(11L, new PageQuery(true, 0, 20));

        assertEquals(1, page.total());
        assertEquals(0, page.page());
        assertEquals(20, page.size());
        assertEquals(1, page.items().size());
    }

    @Test
    void runRejectsInvalidModeBeforeCreatingARun() {
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.run(11L, new AnalysisService.RunSubmission("bogus", null, null, null, null), STUDENT));

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
        verify(jdbc, never()).update(contains("INSERT INTO analysis_runs"), any(Object[].class));
    }

    @Test
    void runRejectsDatasetThatIsNotReady() {
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "failed", "key-11", null));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.run(11L, new AnalysisService.RunSubmission("auto", null, null, null, null), STUDENT));

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
        verify(jdbc, never()).update(contains("INSERT INTO analysis_runs"), any(Object[].class));
    }

    @Test
    void runWritesRunningThenSucceededShortTransactions() throws Exception {
        Path file = writeFile("data.csv", CSV);
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        stubStoredFile("key-11", file);
        stubLastInsertId(77L);
        when(ai.analysisRun(any(byte[].class), eq("data.csv"), anyString()))
                .thenAnswer(invocation -> runResponse("不同性别的满意度存在显著差异"));
        stubRunRow(runRow(77L, 11L, "succeeded", "{\"results\":[]}", "不同性别的满意度存在显著差异"));

        AnalysisViews.RunView view = service.run(11L,
                new AnalysisService.RunSubmission("auto", "比较差异",
                        objectMapper.readTree("{\"group\":\"性别\"}"), null, null), STUDENT);

        assertEquals("succeeded", view.status());
        assertEquals("auto", view.mode());
        verify(jdbc).update(contains("INSERT INTO analysis_runs"), eq(11L), eq(7L), eq("auto"));
        verify(ai).analysisRun(eq(CSV.getBytes(StandardCharsets.UTF_8)), eq("data.csv"),
                contains("\"mode\":\"auto\""));
        verify(jdbc).update(startsWith("UPDATE analysis_runs SET status='succeeded'"),
                any(), contains("\"results\""), eq("不同性别的满意度存在显著差异"), eq("qwen2.5"), any(), any(), eq(77L));
        verify(transactionManager, times(2)).commit(transactionStatus);
        verify(jdbc).update(contains("INSERT INTO audit_logs"), eq(7L), eq("analysis.run.created"),
                eq("analysis_run"), eq(77L), anyString());
    }

    @Test
    void runWithoutInterpretationStillSucceeds() throws Exception {
        Path file = writeFile("data.csv", CSV);
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        stubStoredFile("key-11", file);
        stubLastInsertId(78L);
        when(ai.analysisRun(any(byte[].class), anyString(), anyString()))
                .thenAnswer(invocation -> runResponse(null));
        stubRunRow(runRow(78L, 11L, "succeeded", "{\"results\":[]}", null));

        AnalysisViews.RunView view = service.run(11L,
                new AnalysisService.RunSubmission("auto", null, null, null, null), STUDENT);

        assertEquals("succeeded", view.status());
        assertNull(view.interpretation());
        verify(jdbc).update(startsWith("UPDATE analysis_runs SET status='succeeded'"),
                any(), any(), isNull(), any(), any(), any(), eq(78L));
    }

    @Test
    void runMarksFailedAndAnswers502WhenAnalysisServiceFails() throws Exception {
        Path file = writeFile("data.csv", CSV);
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        stubStoredFile("key-11", file);
        stubLastInsertId(79L);
        when(ai.analysisRun(any(byte[].class), anyString(), anyString()))
                .thenThrow(new ResourceAccessException("read timed out"));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.run(11L, new AnalysisService.RunSubmission("auto", null, null, null, null), STUDENT));

        assertEquals(HttpStatus.BAD_GATEWAY, exception.getStatusCode());
        verify(jdbc).update(startsWith("UPDATE analysis_runs SET status='failed'"),
                eq("analysis_ai_unavailable"), anyString(), any(), eq(79L));
        verify(jdbc).update(contains("INSERT INTO audit_logs"), eq(7L), eq("analysis.run.created"),
                eq("analysis_run"), eq(79L), anyString());
    }

    @Test
    void singleFlightRejectsSecondConcurrentRun() throws Exception {
        Path file = writeFile("data.csv", CSV);
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        stubStoredFile("key-11", file);
        stubLastInsertId(80L);
        stubRunRow(runRow(80L, 11L, "succeeded", "{\"results\":[]}", "解读"));
        when(ai.analysisRun(any(byte[].class), anyString(), anyString())).thenAnswer(invocation -> {
            ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                    () -> service.run(11L, new AnalysisService.RunSubmission("auto", null, null, null, null), STUDENT));
            assertEquals(HttpStatus.TOO_MANY_REQUESTS, exception.getStatusCode());
            return runResponse("解读");
        });

        AnalysisViews.RunView view = service.run(11L,
                new AnalysisService.RunSubmission("auto", null, null, null, null), STUDENT);

        assertEquals("succeeded", view.status());
        verify(ai, times(1)).analysisRun(any(byte[].class), anyString(), anyString());
    }

    @Test
    void reportRendersStoredResultDocument() throws Exception {
        byte[] docx = "PK-docx".getBytes(StandardCharsets.US_ASCII);
        stubRunRow(runRow(31L, 11L, "succeeded", "{\"plan\":{},\"results\":[]}", "解读"));
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        when(ai.analysisReport(any(JsonNode.class))).thenReturn(docx);

        AnalysisService.ReportView report = service.report(31L);

        assertArrayEquals(docx, report.content());
        assertTrue(report.filename().contains("满意度调查"));
        assertTrue(report.filename().endsWith(".docx"));
        verify(ai).analysisReport(argThat(document -> document.has("results")));
    }

    @Test
    void reportAttachesStoredInterpretationToDocumentSentToAi() throws Exception {
        String resultJson = "{\"plan\":{},\"results\":[{\"method\":\"independent_t_test\"}]}";
        stubRunRow(runRow(31L, 11L, "succeeded", resultJson, "不同性别的满意度存在显著差异"));
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        when(ai.analysisReport(any(JsonNode.class)))
                .thenReturn("PK-docx".getBytes(StandardCharsets.US_ASCII));

        service.report(31L);

        ArgumentCaptor<JsonNode> captor = ArgumentCaptor.forClass(JsonNode.class);
        verify(ai).analysisReport(captor.capture());
        ObjectNode expected = (ObjectNode) objectMapper.readTree(resultJson);
        expected.put("interpretation", "不同性别的满意度存在显著差异");
        assertEquals(expected, captor.getValue());
        // The report path is read-only: the stored result_json row must never be rewritten.
        verify(jdbc, never()).update(anyString(), any(Object[].class));
    }

    @Test
    void reportSendsDocumentUnchangedWhenInterpretationMissing() throws Exception {
        String resultJson = "{\"plan\":{},\"results\":[]}";
        stubRunRow(runRow(32L, 11L, "succeeded", resultJson, null));
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        when(ai.analysisReport(any(JsonNode.class)))
                .thenReturn("PK-docx".getBytes(StandardCharsets.US_ASCII));

        service.report(32L);

        ArgumentCaptor<JsonNode> captor = ArgumentCaptor.forClass(JsonNode.class);
        verify(ai).analysisReport(captor.capture());
        assertEquals(objectMapper.readTree(resultJson), captor.getValue());
        assertFalse(captor.getValue().has("interpretation"));
    }

    @Test
    void reportIgnoresBlankInterpretation() throws Exception {
        String resultJson = "{\"plan\":{},\"results\":[]}";
        stubRunRow(runRow(33L, 11L, "succeeded", resultJson, "   "));
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        when(ai.analysisReport(any(JsonNode.class)))
                .thenReturn("PK-docx".getBytes(StandardCharsets.US_ASCII));

        service.report(33L);

        ArgumentCaptor<JsonNode> captor = ArgumentCaptor.forClass(JsonNode.class);
        verify(ai).analysisReport(captor.capture());
        assertEquals(objectMapper.readTree(resultJson), captor.getValue());
        assertFalse(captor.getValue().has("interpretation"));
    }

    @Test
    void reportRejectsUnfinishedRun() {
        stubRunRow(runRow(31L, 11L, "running", null, null));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.report(31L));

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
    }

    @Test
    void reportMapsAnalysisServiceFailureTo502() {
        stubRunRow(runRow(31L, 11L, "succeeded", "{\"results\":[]}", "解读"));
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        when(ai.analysisReport(any(JsonNode.class))).thenThrow(new ResourceAccessException("timeout"));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.report(31L));

        assertEquals(HttpStatus.BAD_GATEWAY, exception.getStatusCode());
    }

    @Test
    void downloadReturnsStoredBytesAndMetadata() throws Exception {
        Path file = writeFile("data.csv", CSV);
        stubDatasetRow(datasetRow(11L, null, 7L, "满意度调查", "ready", "key-11", null));
        stubStoredFile("key-11", file);

        AnalysisService.DownloadView download = service.download(11L);

        assertArrayEquals(CSV.getBytes(StandardCharsets.UTF_8), download.content());
        assertEquals("data.csv", download.filename());
        assertEquals("text/csv", download.mimeType());
    }

    private MockMultipartFile csvUpload() {
        return new MockMultipartFile("file", "data.csv", "text/csv", CSV.getBytes(StandardCharsets.UTF_8));
    }

    private Path writeFile(String name, String content) throws Exception {
        Path path = uploadDirectory.resolve(name);
        Files.writeString(path, content, StandardCharsets.UTF_8);
        return path;
    }

    private void stubStoredFile(String storageKey, Path file) throws Exception {
        when(storage.resolve(storageKey)).thenReturn(file);
    }

    private void stubLastInsertId(long id) {
        when(jdbc.queryForObject(contains("LAST_INSERT_ID"), eq(Long.class))).thenReturn(id);
    }

    private void stubDatasetRow(AnalysisService.DatasetRow row) {
        when(jdbc.queryForObject(contains("FROM analysis_datasets d WHERE d.id"), any(RowMapper.class), eq(row.id())))
                .thenReturn(row);
    }

    private void stubRunRow(AnalysisService.RunRow row) {
        when(jdbc.queryForObject(contains("FROM analysis_runs WHERE id"), any(RowMapper.class), eq(row.id())))
                .thenReturn(row);
    }

    private AnalysisService.DatasetRow datasetRow(long id, Long courseId, long uploaderId, String title,
            String status, String storageKey, String columnsJson) {
        return new AnalysisService.DatasetRow(id, courseId, uploaderId, title, "data.csv", storageKey,
                "text/csv", (long) CSV.getBytes(StandardCharsets.UTF_8).length, sha256(CSV), 10, 3, columnsJson,
                status, null, null, "2026-12-01T08:00:00Z");
    }

    private AnalysisService.RunRow runRow(long id, long datasetId, String status, String resultJson,
            String interpretation) {
        return new AnalysisService.RunRow(id, datasetId, "auto", null, status, resultJson, interpretation,
                "qwen2.5", "[]", null, null, 1200, "2026-12-01T08:00:00Z", "2026-12-01T08:00:02Z");
    }

    private AnalysisViews.DatasetView datasetView(long id) {
        return new AnalysisViews.DatasetView(id, "满意度调查", null, 7L, 10, 3, "a".repeat(64), "ready",
                null, null, "2026-12-01T08:00:00Z", null);
    }

    private Map<String, Object> profileResponse(int rows, int columns) {
        Map<String, Object> dataset = new HashMap<>();
        dataset.put("rows", rows);
        dataset.put("columns", columns);
        Map<String, Object> profile = new HashMap<>();
        profile.put("status", "ok");
        profile.put("dataset", dataset);
        profile.put("variables", List.of(Map.of("name", "性别", "type", "nominal")));
        return profile;
    }

    private Map<String, Object> runResponse(String interpretation) {
        Map<String, Object> document = new HashMap<>();
        document.put("plan", Map.of("methods", List.of("ttest.independent")));
        document.put("results", List.of(Map.of("method", "independent_t_test")));
        document.put("interpretation", interpretation);
        document.put("model", "qwen2.5");
        document.put("warnings", List.of());
        Map<String, Object> response = new HashMap<>();
        response.put("status", "ok");
        response.put("result", document);
        return response;
    }

    private String sha256(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception exception) {
            throw new IllegalStateException(exception);
        }
    }
}

package org.mathhub.analysis;

import java.nio.charset.StandardCharsets;
import java.util.List;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/v1/analysis")
public class AnalysisController {
    static final String DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    static final String METHODS_SCHEMA_VERSION = "1.0.0";
    private static final List<MethodView> METHODS = List.of(
            new MethodView("desc.freq", "描述统计", "描述"),
            new MethodView("reliability.cronbach", "克隆巴赫 α 信度", "信效度"),
            new MethodView("validity.kmo_bartlett", "KMO 与 Bartlett 检验", "信效度"),
            new MethodView("ttest.onesample", "单样本 t 检验", "差异"),
            new MethodView("ttest.independent", "独立样本 t 检验", "差异"),
            new MethodView("ttest.paired", "配对样本 t 检验", "差异"),
            new MethodView("anova.oneway", "单因素方差分析", "差异"),
            new MethodView("nparam.mannwhitney", "Mann-Whitney U 检验", "非参数"),
            new MethodView("nparam.kruskal", "Kruskal-Wallis 检验", "非参数"),
            new MethodView("crosstab.chisq", "卡方检验", "相关"),
            new MethodView("corr.pearson", "Pearson 相关", "相关"),
            new MethodView("corr.spearman", "Spearman 相关", "相关"),
            new MethodView("regression.linear", "一元线性回归", "回归"));

    private final AnalysisService service;

    public AnalysisController(AnalysisService service) {
        this.service = service;
    }

    @PostMapping(value = "/datasets", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("(#p2 == null) or @courseAuthorization.canManageCourse(authentication,#p2)")
    public AnalysisViews.DatasetView upload(@RequestPart(value = "file", required = false) MultipartFile file,
            @RequestParam(required = false) String title,
            @RequestParam(required = false) Long courseId,
            Authentication authentication) {
        return service.upload(title, courseId, file, user(authentication));
    }

    @GetMapping("/datasets")
    public PageResponse<AnalysisViews.DatasetView> list(@RequestParam(required = false) String page,
            @RequestParam(required = false) String size,
            @RequestParam(required = false) Long courseId,
            Authentication authentication) {
        PageQuery parsed = PageQuery.parse(page, size);
        PageQuery query = parsed.paged() ? parsed : new PageQuery(true, 0, PageQuery.DEFAULT_SIZE);
        return service.list(user(authentication), query, courseId);
    }

    @GetMapping("/datasets/{id}")
    @PreAuthorize("@analysisAuthorization.canRead(authentication,#p0)")
    public AnalysisViews.DatasetView get(@PathVariable long id) {
        return service.get(id);
    }

    @PostMapping("/datasets/{id}/profile")
    @PreAuthorize("@analysisAuthorization.canRead(authentication,#p0)")
    public AnalysisViews.DatasetView reprofile(@PathVariable long id, Authentication authentication) {
        return service.reprofile(id, user(authentication));
    }

    @DeleteMapping("/datasets/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PreAuthorize("@analysisAuthorization.canManage(authentication,#p0)")
    public void delete(@PathVariable long id, Authentication authentication) {
        service.delete(id, user(authentication));
    }

    @GetMapping("/datasets/{id}/download")
    @PreAuthorize("@analysisAuthorization.canRead(authentication,#p0)")
    public ResponseEntity<byte[]> download(@PathVariable long id) {
        AnalysisService.DownloadView download = service.download(id);
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(download.mimeType()))
                .header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.attachment()
                        .filename(safeFilename(download.filename(), "dataset.csv"), StandardCharsets.UTF_8)
                        .build().toString())
                .body(download.content());
    }

    @GetMapping("/datasets/{id}/runs")
    @PreAuthorize("@analysisAuthorization.canRead(authentication,#p0)")
    public PageResponse<AnalysisViews.RunView> runs(@PathVariable long id,
            @RequestParam(required = false) String page,
            @RequestParam(required = false) String size) {
        PageQuery parsed = PageQuery.parse(page, size);
        PageQuery query = parsed.paged() ? parsed : new PageQuery(true, 0, PageQuery.DEFAULT_SIZE);
        return service.listRuns(id, query);
    }

    @PostMapping("/datasets/{id}/runs")
    @PreAuthorize("@analysisAuthorization.canRead(authentication,#p0)")
    public AnalysisViews.RunView run(@PathVariable long id,
            @RequestBody(required = false) AnalysisService.RunSubmission submission,
            Authentication authentication) {
        return service.run(id, submission, user(authentication));
    }

    @GetMapping("/runs/{runId}")
    @PreAuthorize("@analysisAuthorization.canReadRun(authentication,#p0)")
    public AnalysisViews.RunView runDetail(@PathVariable long runId) {
        return service.getRun(runId);
    }

    @GetMapping("/runs/{runId}/report")
    @PreAuthorize("@analysisAuthorization.canReadRun(authentication,#p0)")
    public ResponseEntity<byte[]> report(@PathVariable long runId,
            @RequestParam(defaultValue = "docx") String format) {
        if (!"docx".equalsIgnoreCase(format == null ? "" : format.strip())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "报告格式仅支持 docx。");
        }
        AnalysisService.ReportView report = service.report(runId);
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(DOCX_MIME))
                .header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.attachment()
                        .filename(safeFilename(report.filename(), "analysis-report.docx"), StandardCharsets.UTF_8)
                        .build().toString())
                .body(report.content());
    }

    @GetMapping("/methods")
    public MethodsView methods() {
        return new MethodsView(METHODS_SCHEMA_VERSION, METHODS);
    }

    private MathHubUserPrincipal user(Authentication authentication) {
        return (MathHubUserPrincipal) authentication.getPrincipal();
    }

    static String safeFilename(String name, String fallback) {
        String value = name == null ? fallback : name.replace("\"", "").replace("\r", "").replace("\n", "");
        if (value.isBlank()) {
            value = fallback;
        }
        return value.length() > 200 ? value.substring(0, 200) : value;
    }

    public record MethodView(String id, String name, String category) {
    }

    public record MethodsView(String schemaVersion, List<MethodView> methods) {
    }
}

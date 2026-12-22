package org.mathhub.resources;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Set;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/v1")
public class ResourceController {
    private static final Logger LOG = LoggerFactory.getLogger(ResourceController.class);
    /** Formats a browser can render inline without a plugin; everything else falls back to download. */
    private static final Set<String> PREVIEWABLE_TYPES =
            Set.of(MediaType.APPLICATION_PDF_VALUE, MediaType.IMAGE_PNG_VALUE, MediaType.IMAGE_JPEG_VALUE, "image/webp");

    private final ResourceService service;
    private final PaginationMetrics paginationMetrics;
    public ResourceController(ResourceService service, PaginationMetrics paginationMetrics){
        this.service=service;
        this.paginationMetrics=paginationMetrics;
    }
    @PostMapping(value="/courses/{courseId}/resources",consumes=MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication,#p0)")
    public ResourceService.ResourceView upload(@PathVariable long courseId,@RequestParam String title,@RequestParam(defaultValue="course") String visibility,@RequestPart("file") MultipartFile file,Authentication auth){
        return service.upload(courseId,title,visibility,file,(MathHubUserPrincipal)auth.getPrincipal());
    }
    @GetMapping("/courses/{courseId}/resources")
    @PreAuthorize("@courseAuthorization.canReadCourse(authentication,#p0)")
    public Object list(@PathVariable long courseId,
                       @RequestParam(required=false) String page,
                       @RequestParam(required=false) String size,
                       @RequestParam(required=false) String q,
                       @RequestParam(required=false) String status,
                       Authentication auth){
        PageQuery query = PageQuery.parse(page, size);
        if (!query.paged()) {
            paginationMetrics.recordLegacy("GET /api/v1/courses/{courseId}/resources");
            LOG.debug("legacy pagination call endpoint=GET /api/v1/courses/{}/resources", courseId);
        }
        PageResponse<ResourceService.ResourceView> response = service.listForCourse(
                courseId, (MathHubUserPrincipal) auth.getPrincipal(), query, q, status);
        return response.unwrap(query);
    }
    @GetMapping("/resources/{resourceId}")
    @PreAuthorize("@resourceAuthorization.canRead(authentication,#p0)")
    public ResourceService.ResourceView get(@PathVariable long resourceId){return service.get(resourceId);}
    @PostMapping("/resources/{resourceId}/publish")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication,@resourceAuthorization.courseId(#p0))")
    public ResourceService.ResourceView publish(@PathVariable long resourceId,Authentication auth){return service.publish(resourceId,(MathHubUserPrincipal)auth.getPrincipal());}
    @PostMapping("/resources/{resourceId}/retry")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication,@resourceAuthorization.courseId(#p0))")
    public ResourceService.ResourceView retry(@PathVariable long resourceId,Authentication auth){return service.retry(resourceId,(MathHubUserPrincipal)auth.getPrincipal());}
    @GetMapping("/resources/{resourceId}/ingestion")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication,@resourceAuthorization.courseId(#p0))")
    public ResourceService.IngestionJobView ingestion(@PathVariable long resourceId){return service.latestIngestion(resourceId);}
    @PostMapping("/resources/{resourceId}/withdraw")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication,@resourceAuthorization.courseId(#p0))")
    public ResourceService.ResourceView withdraw(@PathVariable long resourceId,Authentication auth){return service.withdraw(resourceId,(MathHubUserPrincipal)auth.getPrincipal());}
    @GetMapping("/resources/{resourceId}/download")
    @PreAuthorize("@resourceAuthorization.canRead(authentication,#p0)")
    public ResponseEntity<FileSystemResource> download(@PathVariable long resourceId){
        var metadata=service.get(resourceId);
        try { var file=service.file(resourceId); return ResponseEntity.ok().contentType(MediaType.parseMediaType(metadata.mimeType())).header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.attachment().filename(metadata.title(),java.nio.charset.StandardCharsets.UTF_8).build().toString()).body(new FileSystemResource(file)); }
        catch (RuntimeException e) { throw e; }
    }

    /**
     * Serves a browser-renderable copy of the resource for the in-page preview dialog.
     * Non-renderable formats answer 415 so the caller can point at the download instead.
     */
    @GetMapping("/resources/{resourceId}/text")
    @PreAuthorize("@resourceAuthorization.canRead(authentication,#p0)")
    public ResourceService.TextPreviewView textPreview(@PathVariable long resourceId) {
        return service.previewText(resourceId);
    }

    @GetMapping("/resources/{resourceId}/preview")
    @PreAuthorize("@resourceAuthorization.canRead(authentication,#p0)")
    public ResponseEntity<FileSystemResource> preview(@PathVariable long resourceId) {
        var metadata = service.get(resourceId);
        String mimeType = metadata.mimeType() == null ? "" : metadata.mimeType();
        if (!PREVIEWABLE_TYPES.contains(mimeType)) {
            throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "该格式不支持在线预览，请下载后查看。");
        }
        var file = service.file(resourceId);
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(mimeType))
                .header(HttpHeaders.CONTENT_DISPOSITION,
                        ContentDisposition.inline().filename(metadata.title(), StandardCharsets.UTF_8).build().toString())
                .header(HttpHeaders.CACHE_CONTROL, "private, max-age=60")
                .header("X-Content-Type-Options", "nosniff")
                // Same-origin framing only: the in-page preview dialog embeds this response.
                .header("X-Frame-Options", "SAMEORIGIN")
                .body(new FileSystemResource(file));
    }
}

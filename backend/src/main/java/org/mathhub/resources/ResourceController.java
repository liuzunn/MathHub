package org.mathhub.resources;

import java.io.IOException;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/v1")
public class ResourceController {
    private final ResourceService service;
    public ResourceController(ResourceService service){this.service=service;}
    @PostMapping(value="/courses/{courseId}/resources",consumes=MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication,#p0)")
    public ResourceService.ResourceView upload(@PathVariable long courseId,@RequestParam String title,@RequestParam(defaultValue="course") String visibility,@RequestPart("file") MultipartFile file,Authentication auth){
        return service.upload(courseId,title,visibility,file,(MathHubUserPrincipal)auth.getPrincipal());
    }
    @GetMapping("/courses/{courseId}/resources")
    @PreAuthorize("@courseAuthorization.canReadCourse(authentication,#p0)")
    public java.util.List<ResourceService.ResourceView> list(@PathVariable long courseId,Authentication auth){return service.listForCourse(courseId,(MathHubUserPrincipal)auth.getPrincipal());}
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
}

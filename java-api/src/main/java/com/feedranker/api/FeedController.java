package com.feedranker.api;

import com.feedranker.events.EventProducer;
import com.feedranker.events.EventWeights;
import com.feedranker.events.UserEvent;
import com.feedranker.feed.FeedService;
import com.feedranker.health.HealthChecker;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestClient;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

@RestController
public class FeedController {

    private final FeedService feedService;
    private final EventProducer eventProducer;
    private final HealthChecker healthChecker;
    private final RestClient scorerClient;

    public FeedController(
            FeedService feedService,
            EventProducer eventProducer,
            HealthChecker healthChecker,
            @org.springframework.beans.factory.annotation.Value("${app.python-scorer-url}") String scorerUrl) {
        this.feedService = feedService;
        this.eventProducer = eventProducer;
        this.healthChecker = healthChecker;
        this.scorerClient = RestClient.builder().baseUrl(scorerUrl).build();
    }

    @GetMapping("/health")
    public Map<String, String> health() {
        return healthChecker.check();
    }

    @PostMapping("/events")
    public ResponseEntity<EventResponse> postEvent(@Valid @RequestBody EventRequest request) {
        if (!EventWeights.isValid(request.eventType())) {
            return ResponseEntity.badRequest()
                    .body(new EventResponse(null, "invalid_event_type"));
        }

        String eventId = request.eventId() != null ? request.eventId() : UUID.randomUUID().toString();

        UserEvent event = new UserEvent(
                eventId,
                request.userId(),
                request.contentId(),
                request.eventType(),
                EventWeights.weightFor(request.eventType()),
                Instant.now(),
                "api"
        );

        eventProducer.send(event);
        return ResponseEntity.accepted().body(new EventResponse(eventId, "accepted"));
    }

    @GetMapping("/feed")
    public FeedResponse getFeed(
            @RequestParam long userId,
            @RequestParam(defaultValue = "20") int limit) {
        return feedService.getFeed(userId, Math.min(limit, 100));
    }

    @PostMapping("/admin/retrain")
    public ResponseEntity<Map<String, String>> retrain() {
        try {
            scorerClient.post().uri("/train").retrieve().toBodilessEntity();
            return ResponseEntity.ok(Map.of("status", "training_started",
                    "message", "Model training initiated"));
        } catch (Exception e) {
            return ResponseEntity.internalServerError()
                    .body(Map.of("status", "error", "message", e.getMessage()));
        }
    }
}

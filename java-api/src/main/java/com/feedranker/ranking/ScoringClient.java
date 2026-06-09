package com.feedranker.ranking;

import com.feedranker.api.FeedItem;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;

@Component
public class ScoringClient {
    private static final Logger log = LoggerFactory.getLogger(ScoringClient.class);

    private final RestClient restClient;

    public ScoringClient(
            @Value("${app.python-scorer-url}") String scorerUrl,
            @Value("${app.scorer-timeout-ms:3000}") int timeoutMs) {
        this.restClient = RestClient.builder()
                .baseUrl(scorerUrl)
                .build();
    }

    public record ScoreRequest(long userId, List<CandidateFeatures> candidates) {}
    public record CandidateFeatures(
            long contentId, String topic, double ageHours,
            double popularityScore, long viewCount, long likeCount, long shareCount) {}
    public record ScoreResponse(String modelVersion, List<ScoredItem> scores) {}
    public record ScoredItem(long contentId, double score) {}

    public ScoringResult score(long userId, List<Map<String, Object>> candidates) {
        List<CandidateFeatures> features = candidates.stream()
                .map(c -> new CandidateFeatures(
                        toLong(c.get("content_id")),
                        (String) c.getOrDefault("topic", "general"),
                        computeAgeHours(c.get("created_at")),
                        toDouble(c.getOrDefault("popularity_score", 0)),
                        toLong(c.getOrDefault("view_count", 0)),
                        toLong(c.getOrDefault("like_count", 0)),
                        toLong(c.getOrDefault("share_count", 0))
                ))
                .toList();

        try {
            ScoreResponse response = restClient.post()
                    .uri("/score")
                    .body(new ScoreRequest(userId, features))
                    .retrieve()
                    .body(ScoreResponse.class);

            if (response == null || response.scores() == null) {
                return ScoringResult.fallback(fallbackScore(candidates));
            }

            List<FeedItem> items = response.scores().stream()
                    .map(s -> new FeedItem(s.contentId(), s.score(), "embedding+topic+popularity"))
                    .toList();

            return ScoringResult.success(response.modelVersion(), items);
        } catch (RestClientException e) {
            log.warn("Scorer unavailable: {}. Falling back to popularity+recency.", e.getMessage());
            return ScoringResult.fallback(fallbackScore(candidates));
        }
    }

    private List<FeedItem> fallbackScore(List<Map<String, Object>> candidates) {
        return candidates.stream()
                .map(c -> {
                    double popularity = toDouble(c.getOrDefault("popularity_score", 0));
                    double recency = toDouble(c.getOrDefault("recency_score", 0));
                    double score = 0.6 * normalize(popularity, 10000) + 0.4 * recency;
                    return new FeedItem(toLong(c.get("content_id")), score, "popularity+recency-fallback");
                })
                .sorted((a, b) -> Double.compare(b.score(), a.score()))
                .toList();
    }

    private double computeAgeHours(Object createdAt) {
        if (createdAt instanceof java.sql.Timestamp ts) {
            return ChronoUnit.HOURS.between(ts.toInstant(), Instant.now());
        }
        return 24.0;
    }

    private double normalize(double value, double max) {
        return max > 0 ? Math.min(value / max, 1.0) : 0.0;
    }

    private long toLong(Object val) {
        if (val == null) return 0L;
        if (val instanceof Number n) return n.longValue();
        return Long.parseLong(val.toString());
    }

    private double toDouble(Object val) {
        if (val == null) return 0.0;
        if (val instanceof Number n) return n.doubleValue();
        return Double.parseDouble(val.toString());
    }

    public record ScoringResult(
            boolean scorerAvailable,
            String modelVersion,
            List<FeedItem> items) {

        static ScoringResult success(String version, List<FeedItem> items) {
            return new ScoringResult(true, version, items);
        }

        static ScoringResult fallback(List<FeedItem> items) {
            return new ScoringResult(false, "popularity-recency-fallback", items);
        }
    }
}

package com.feedranker.feed;

import com.feedranker.api.FeedItem;
import com.feedranker.api.FeedResponse;
import com.feedranker.persistence.InteractionRepository;
import com.feedranker.ranking.ScoringClient;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

@Service
public class FeedService {
    private static final Logger log = LoggerFactory.getLogger(FeedService.class);
    private static final TypeReference<List<FeedItem>> FEED_TYPE = new TypeReference<>() {};

    private final InteractionRepository interactionRepo;
    private final ScoringClient scoringClient;
    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final Duration cacheTtl;
    private final int maxCandidates;

    public FeedService(
            InteractionRepository interactionRepo,
            ScoringClient scoringClient,
            StringRedisTemplate redis,
            ObjectMapper objectMapper,
            @Value("${app.feed-cache-ttl-seconds:300}") int cacheTtlSeconds,
            @Value("${app.max-candidates:200}") int maxCandidates) {
        this.interactionRepo = interactionRepo;
        this.scoringClient = scoringClient;
        this.redis = redis;
        this.objectMapper = objectMapper;
        this.cacheTtl = Duration.ofSeconds(cacheTtlSeconds);
        this.maxCandidates = maxCandidates;
    }

    public FeedResponse getFeed(long userId, int limit) {
        // 1. Try Redis cache
        String cacheKey = "feed:" + userId;
        try {
            String cached = redis.opsForValue().get(cacheKey);
            if (cached != null) {
                List<FeedItem> items = objectMapper.readValue(cached, FEED_TYPE);
                List<FeedItem> sliced = items.stream().limit(limit).toList();
                return new FeedResponse(userId, "hybrid-v1", true, false, true, sliced);
            }
        } catch (Exception e) {
            log.warn("Redis read failed for user {}: {}. Falling back to PostgreSQL.", userId, e.getMessage());
            return serveDegraded(userId, limit);
        }

        // 2. Cache miss — generate candidates
        List<Map<String, Object>> candidates = generateCandidates(userId);

        if (candidates.isEmpty()) {
            return new FeedResponse(userId, "no-candidates", false, false, true, List.of());
        }

        // 3. Batch score via Python
        ScoringClient.ScoringResult result = scoringClient.score(userId, candidates);
        List<FeedItem> ranked = result.items().stream()
                .sorted((a, b) -> Double.compare(b.score(), a.score()))
                .limit(limit)
                .toList();

        // 4. Cache the ranked feed
        try {
            redis.opsForValue().set(cacheKey, objectMapper.writeValueAsString(ranked), cacheTtl);
        } catch (Exception e) {
            log.warn("Redis write failed for user {}: {}", userId, e.getMessage());
        }

        return new FeedResponse(userId, result.modelVersion(), false, false, result.scorerAvailable(), ranked);
    }

    private FeedResponse serveDegraded(long userId, int limit) {
        // Redis unavailable — serve from PostgreSQL only
        List<Map<String, Object>> candidates = generateCandidatesFromDb(userId);
        ScoringClient.ScoringResult result = scoringClient.score(userId, candidates);
        List<FeedItem> ranked = result.items().stream()
                .sorted((a, b) -> Double.compare(b.score(), a.score()))
                .limit(limit)
                .toList();
        return new FeedResponse(userId, result.modelVersion(), false, true, result.scorerAvailable(), ranked);
    }

    private List<Map<String, Object>> generateCandidates(long userId) {
        List<Map<String, Object>> candidates = new ArrayList<>();

        // Topic-affinity candidates from Redis trending
        String preferredTopic = null;
        try {
            preferredTopic = redis.opsForValue().get("user_features:" + userId + ":topic");
        } catch (Exception ignored) {}

        if (preferredTopic == null) {
            preferredTopic = interactionRepo.findPreferredTopic(userId);
        }

        // Topic trending from Redis sorted set
        try {
            var topicTrending = redis.opsForZSet()
                    .reverseRange("topic:" + preferredTopic + ":trending", 0, 49);
            if (topicTrending != null && !topicTrending.isEmpty()) {
                // Fetch content details from DB for trending IDs
                List<Long> ids = topicTrending.stream()
                        .map(Long::parseLong).limit(50).toList();
                candidates.addAll(interactionRepo.findCandidatesForUser(userId, preferredTopic, 50));
            }
        } catch (Exception e) {
            log.debug("Redis trending fetch failed: {}", e.getMessage());
        }

        // Supplement with DB-backed candidates
        candidates.addAll(interactionRepo.findCandidatesForUser(userId, preferredTopic, maxCandidates / 2));
        candidates.addAll(interactionRepo.findRecentContent(maxCandidates / 4));

        // Deduplicate by content_id
        return candidates.stream()
                .collect(java.util.stream.Collectors.toMap(
                        c -> toLong(c.get("content_id")),
                        c -> c,
                        (a, b) -> a,
                        java.util.LinkedHashMap::new
                ))
                .values().stream()
                .limit(maxCandidates)
                .toList();
    }

    private List<Map<String, Object>> generateCandidatesFromDb(long userId) {
        String preferredTopic = interactionRepo.findPreferredTopic(userId);
        List<Map<String, Object>> candidates = new ArrayList<>();
        candidates.addAll(interactionRepo.findCandidatesForUser(userId, preferredTopic, maxCandidates / 2));
        candidates.addAll(interactionRepo.findRecentContent(maxCandidates / 2));
        return candidates.stream().limit(maxCandidates).toList();
    }

    private long toLong(Object val) {
        if (val instanceof Number n) return n.longValue();
        return Long.parseLong(val.toString());
    }
}

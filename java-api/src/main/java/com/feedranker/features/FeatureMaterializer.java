package com.feedranker.features;

import com.feedranker.events.UserEvent;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Component;

import java.time.Duration;

@Component
public class FeatureMaterializer {
    private static final Logger log = LoggerFactory.getLogger(FeatureMaterializer.class);
    private static final Duration FEATURE_TTL = Duration.ofHours(1);
    private static final Duration TRENDING_TTL = Duration.ofMinutes(15);

    private final JdbcClient jdbc;
    private final StringRedisTemplate redis;

    public FeatureMaterializer(JdbcClient jdbc, StringRedisTemplate redis) {
        this.jdbc = jdbc;
        this.redis = redis;
    }

    public void apply(UserEvent event) {
        updatePostgresFeatures(event);
        updateRedisFeatures(event);
    }

    private void updatePostgresFeatures(UserEvent event) {
        switch (event.eventType()) {
            case "VIEW" -> {
                jdbc.sql("""
                        INSERT INTO user_features (user_id, total_views, updated_at)
                        VALUES (:uid, 1, NOW())
                        ON CONFLICT (user_id) DO UPDATE
                        SET total_views = user_features.total_views + 1, updated_at = NOW()
                        """).param("uid", event.userId()).update();

                jdbc.sql("""
                        INSERT INTO content_features (content_id, view_count, updated_at)
                        VALUES (:cid, 1, NOW())
                        ON CONFLICT (content_id) DO UPDATE
                        SET view_count = content_features.view_count + 1,
                            popularity_score = content_features.popularity_score + 1,
                            updated_at = NOW()
                        """).param("cid", event.contentId()).update();
            }
            case "LIKE" -> {
                jdbc.sql("""
                        INSERT INTO user_features (user_id, total_likes, updated_at)
                        VALUES (:uid, 1, NOW())
                        ON CONFLICT (user_id) DO UPDATE
                        SET total_likes = user_features.total_likes + 1, updated_at = NOW()
                        """).param("uid", event.userId()).update();

                jdbc.sql("""
                        INSERT INTO content_features (content_id, like_count, updated_at)
                        VALUES (:cid, 1, NOW())
                        ON CONFLICT (content_id) DO UPDATE
                        SET like_count = content_features.like_count + 1,
                            popularity_score = content_features.popularity_score + 3,
                            updated_at = NOW()
                        """).param("cid", event.contentId()).update();
            }
            case "SHARE" -> {
                jdbc.sql("""
                        INSERT INTO user_features (user_id, total_shares, updated_at)
                        VALUES (:uid, 1, NOW())
                        ON CONFLICT (user_id) DO UPDATE
                        SET total_shares = user_features.total_shares + 1, updated_at = NOW()
                        """).param("uid", event.userId()).update();

                jdbc.sql("""
                        INSERT INTO content_features (content_id, share_count, updated_at)
                        VALUES (:cid, 1, NOW())
                        ON CONFLICT (content_id) DO UPDATE
                        SET share_count = content_features.share_count + 1,
                            popularity_score = content_features.popularity_score + 5,
                            updated_at = NOW()
                        """).param("cid", event.contentId()).update();
            }
            case "COMMENT" -> jdbc.sql("""
                    INSERT INTO content_features (content_id, comment_count, updated_at)
                    VALUES (:cid, 1, NOW())
                    ON CONFLICT (content_id) DO UPDATE
                    SET comment_count = content_features.comment_count + 1,
                        popularity_score = content_features.popularity_score + 4,
                        updated_at = NOW()
                    """).param("cid", event.contentId()).update();
            case "HIDE" -> jdbc.sql("""
                    INSERT INTO content_features (content_id, popularity_score, updated_at)
                    VALUES (:cid, -2, NOW())
                    ON CONFLICT (content_id) DO UPDATE
                    SET popularity_score = content_features.popularity_score - 2,
                        updated_at = NOW()
                    """).param("cid", event.contentId()).update();
            default -> log.debug("No feature update for event type {}", event.eventType());
        }
    }

    private void updateRedisFeatures(UserEvent event) {
        try {
            double score = event.eventWeight();
            String globalKey = "trending:global";

            // Update global trending sorted set
            redis.opsForZSet().incrementScore(globalKey, String.valueOf(event.contentId()), score);
            redis.expire(globalKey, TRENDING_TTL);

            // Update per-topic trending (fetch topic from DB)
            String topic = fetchTopic(event.contentId());
            if (topic != null) {
                String topicKey = "topic:" + topic + ":trending";
                redis.opsForZSet().incrementScore(topicKey, String.valueOf(event.contentId()), score);
                redis.expire(topicKey, TRENDING_TTL);
            }
        } catch (Exception e) {
            log.warn("Redis feature update failed for event {}: {}", event.eventId(), e.getMessage());
        }
    }

    private String fetchTopic(long contentId) {
        return jdbc.sql("SELECT topic FROM content WHERE id = :id")
                .param("id", contentId)
                .query(String.class)
                .optional()
                .orElse(null);
    }
}

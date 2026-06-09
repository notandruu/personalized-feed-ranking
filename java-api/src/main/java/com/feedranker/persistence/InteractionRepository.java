package com.feedranker.persistence;

import com.feedranker.events.UserEvent;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Map;

@Repository
public class InteractionRepository {

    private final JdbcClient jdbc;

    public InteractionRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public boolean insertIfNotExists(UserEvent event) {
        try {
            int rows = jdbc.sql("""
                    INSERT INTO interactions (event_id, user_id, content_id, event_type, event_weight, occurred_at)
                    VALUES (:eventId, :userId, :contentId, :eventType, :eventWeight, :occurredAt)
                    ON CONFLICT (event_id) DO NOTHING
                    """)
                    .param("eventId", java.util.UUID.fromString(event.eventId()))
                    .param("userId", event.userId())
                    .param("contentId", event.contentId())
                    .param("eventType", event.eventType())
                    .param("eventWeight", event.eventWeight())
                    .param("occurredAt", java.sql.Timestamp.from(event.occurredAt()))
                    .update();
            return rows > 0;
        } catch (DuplicateKeyException e) {
            return false;
        }
    }

    public List<Map<String, Object>> findCandidatesForUser(long userId, String preferredTopic, int limit) {
        return jdbc.sql("""
                SELECT c.id AS content_id, c.topic, c.created_at,
                       COALESCE(cf.popularity_score, 0) AS popularity_score,
                       COALESCE(cf.recency_score, 0) AS recency_score,
                       COALESCE(cf.view_count, 0) AS view_count,
                       COALESCE(cf.like_count, 0) AS like_count,
                       COALESCE(cf.share_count, 0) AS share_count
                FROM content c
                LEFT JOIN content_features cf ON c.id = cf.content_id
                WHERE c.topic = :topic
                  AND c.id NOT IN (
                      SELECT content_id FROM interactions
                      WHERE user_id = :userId AND event_type IN ('VIEW','LIKE','COMMENT','SHARE')
                      LIMIT 500
                  )
                ORDER BY cf.popularity_score DESC NULLS LAST
                LIMIT :limit
                """)
                .param("topic", preferredTopic)
                .param("userId", userId)
                .param("limit", limit)
                .query()
                .listOfRows();
    }

    public List<Map<String, Object>> findRecentContent(int limit) {
        return jdbc.sql("""
                SELECT c.id AS content_id, c.topic, c.created_at,
                       COALESCE(cf.popularity_score, 0) AS popularity_score,
                       COALESCE(cf.recency_score, 0) AS recency_score,
                       COALESCE(cf.view_count, 0) AS view_count,
                       COALESCE(cf.like_count, 0) AS like_count,
                       COALESCE(cf.share_count, 0) AS share_count
                FROM content c
                LEFT JOIN content_features cf ON c.id = cf.content_id
                ORDER BY c.created_at DESC
                LIMIT :limit
                """)
                .param("limit", limit)
                .query()
                .listOfRows();
    }

    public String findPreferredTopic(long userId) {
        return jdbc.sql("SELECT preferred_topic FROM user_features WHERE user_id = :userId")
                .param("userId", userId)
                .query(String.class)
                .optional()
                .orElse("technology");
    }
}

package com.feedranker.health;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.kafka.core.KafkaAdmin;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.util.LinkedHashMap;
import java.util.Map;

@Component
public class HealthChecker {

    private final JdbcClient jdbc;
    private final StringRedisTemplate redis;
    private final KafkaAdmin kafkaAdmin;
    private final RestClient scorerClient;

    public HealthChecker(
            JdbcClient jdbc,
            StringRedisTemplate redis,
            KafkaAdmin kafkaAdmin,
            @Value("${app.python-scorer-url}") String scorerUrl) {
        this.jdbc = jdbc;
        this.redis = redis;
        this.kafkaAdmin = kafkaAdmin;
        this.scorerClient = RestClient.builder().baseUrl(scorerUrl).build();
    }

    public Map<String, String> check() {
        Map<String, String> result = new LinkedHashMap<>();
        result.put("status", "ok");
        result.put("postgres", checkPostgres());
        result.put("redis", checkRedis());
        result.put("kafka", checkKafka());
        result.put("scorer", checkScorer());

        boolean anyDown = result.values().stream().anyMatch("down"::equals);
        if (anyDown) result.put("status", "degraded");

        return result;
    }

    private String checkPostgres() {
        try {
            jdbc.sql("SELECT 1").query(Integer.class).single();
            return "ok";
        } catch (Exception e) {
            return "down";
        }
    }

    private String checkRedis() {
        try {
            redis.getConnectionFactory().getConnection().ping();
            return "ok";
        } catch (Exception e) {
            return "down";
        }
    }

    private String checkKafka() {
        try {
            var desc = kafkaAdmin.describeTopics("user-events");
            return desc != null ? "ok" : "down";
        } catch (Exception e) {
            return "down";
        }
    }

    private String checkScorer() {
        try {
            scorerClient.get().uri("/health").retrieve().toBodilessEntity();
            return "ok";
        } catch (Exception e) {
            return "down";
        }
    }
}

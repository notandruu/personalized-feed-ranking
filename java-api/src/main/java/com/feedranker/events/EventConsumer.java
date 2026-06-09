package com.feedranker.events;

import com.feedranker.features.FeatureMaterializer;
import com.feedranker.persistence.InteractionRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.support.Acknowledgment;
import org.springframework.messaging.handler.annotation.Payload;
import org.springframework.stereotype.Component;

import java.time.Duration;

@Component
public class EventConsumer {
    private static final Logger log = LoggerFactory.getLogger(EventConsumer.class);
    private static final String DEAD_LETTER_TOPIC = "dead-letter-events";
    private static final String DEDUPE_PREFIX = "dedupe:event:";
    private static final Duration DEDUPE_TTL = Duration.ofHours(24);

    private final StringRedisTemplate redis;
    private final KafkaTemplate<String, UserEvent> deadLetterKafka;
    private final InteractionRepository interactionRepo;
    private final FeatureMaterializer featureMaterializer;

    public EventConsumer(
            StringRedisTemplate redis,
            KafkaTemplate<String, UserEvent> deadLetterKafka,
            InteractionRepository interactionRepo,
            FeatureMaterializer featureMaterializer) {
        this.redis = redis;
        this.deadLetterKafka = deadLetterKafka;
        this.interactionRepo = interactionRepo;
        this.featureMaterializer = featureMaterializer;
    }

    @KafkaListener(topics = "user-events", groupId = "${spring.kafka.consumer.group-id}")
    public void consume(@Payload UserEvent event) {
        try {
            processEvent(event);
        } catch (Exception e) {
            log.error("Failed to process event {}, routing to DLQ: {}", event.eventId(), e.getMessage());
            routeToDeadLetter(event);
        }
    }

    private void processEvent(UserEvent event) {
        if (event == null || event.eventId() == null) {
            log.warn("Received null event, ignoring");
            return;
        }

        // Validate event type
        if (!EventWeights.isValid(event.eventType())) {
            log.warn("Invalid event type '{}' for event {}, routing to DLQ", event.eventType(), event.eventId());
            routeToDeadLetter(event);
            return;
        }

        // Idempotency check via Redis
        String dedupeKey = DEDUPE_PREFIX + event.eventId();
        Boolean isNew = redis.opsForValue().setIfAbsent(dedupeKey, "1", DEDUPE_TTL);
        if (Boolean.FALSE.equals(isNew)) {
            log.debug("Duplicate event {} ignored", event.eventId());
            return;
        }

        // Persist interaction (UNIQUE constraint on event_id provides DB-level guarantee)
        boolean inserted = interactionRepo.insertIfNotExists(event);
        if (!inserted) {
            log.debug("Event {} already in DB, skipping feature update", event.eventId());
            return;
        }

        // Materialize features into PostgreSQL and Redis
        featureMaterializer.apply(event);
        log.debug("Processed event {} (type={}, user={}, content={})",
                event.eventId(), event.eventType(), event.userId(), event.contentId());
    }

    private void routeToDeadLetter(UserEvent event) {
        try {
            deadLetterKafka.send(DEAD_LETTER_TOPIC, event.eventId(), event);
        } catch (Exception e) {
            log.error("Failed to route event {} to DLQ: {}", event.eventId(), e.getMessage());
        }
    }
}

package com.feedranker.events;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

@Component
public class EventProducer {
    private static final Logger log = LoggerFactory.getLogger(EventProducer.class);
    private static final String TOPIC = "user-events";

    private final KafkaTemplate<String, UserEvent> kafka;

    public EventProducer(KafkaTemplate<String, UserEvent> kafka) {
        this.kafka = kafka;
    }

    public void send(UserEvent event) {
        kafka.send(TOPIC, event.eventId(), event)
                .whenComplete((result, ex) -> {
                    if (ex != null) {
                        log.error("Failed to publish event {}: {}", event.eventId(), ex.getMessage());
                    } else {
                        log.debug("Published event {} to partition {}",
                                event.eventId(), result.getRecordMetadata().partition());
                    }
                });
    }
}

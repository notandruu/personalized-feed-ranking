package com.feedranker.events;

import java.time.Instant;

public record UserEvent(
        String eventId,
        long userId,
        long contentId,
        String eventType,
        double eventWeight,
        Instant occurredAt,
        String source
) {}

package com.feedranker.api;

import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

public record EventRequest(
        @NotNull @Positive Long userId,
        @NotNull @Positive Long contentId,
        @NotNull String eventType,
        String eventId
) {}

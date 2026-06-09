package com.feedranker.api;

import java.util.List;

public record FeedResponse(
        long userId,
        String modelVersion,
        boolean cacheHit,
        boolean degraded,
        boolean scorerAvailable,
        List<FeedItem> items
) {}

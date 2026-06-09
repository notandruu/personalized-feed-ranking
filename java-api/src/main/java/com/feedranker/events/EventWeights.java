package com.feedranker.events;

import java.util.Map;
import java.util.Set;

public final class EventWeights {
    private EventWeights() {}

    private static final Map<String, Double> WEIGHTS = Map.of(
            "VIEW", 1.0,
            "LIKE", 3.0,
            "COMMENT", 4.0,
            "SHARE", 5.0,
            "HIDE", -2.0,
            "SKIP", -0.5
    );

    public static final Set<String> VALID_TYPES = WEIGHTS.keySet();

    public static double weightFor(String eventType) {
        Double w = WEIGHTS.get(eventType);
        if (w == null) throw new IllegalArgumentException("Unknown event type: " + eventType);
        return w;
    }

    public static boolean isValid(String eventType) {
        return WEIGHTS.containsKey(eventType);
    }
}

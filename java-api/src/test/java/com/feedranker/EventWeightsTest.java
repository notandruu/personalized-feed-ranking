package com.feedranker;

import com.feedranker.events.EventWeights;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class EventWeightsTest {

    @Test
    void knownEventTypesHaveCorrectWeights() {
        assertEquals(1.0, EventWeights.weightFor("VIEW"));
        assertEquals(3.0, EventWeights.weightFor("LIKE"));
        assertEquals(4.0, EventWeights.weightFor("COMMENT"));
        assertEquals(5.0, EventWeights.weightFor("SHARE"));
        assertEquals(-2.0, EventWeights.weightFor("HIDE"));
        assertEquals(-0.5, EventWeights.weightFor("SKIP"));
    }

    @Test
    void unknownEventTypeThrows() {
        assertThrows(IllegalArgumentException.class, () -> EventWeights.weightFor("EXPLODE"));
    }

    @Test
    void isValidReturnsTrueForKnownTypes() {
        assertTrue(EventWeights.isValid("VIEW"));
        assertTrue(EventWeights.isValid("LIKE"));
        assertTrue(EventWeights.isValid("COMMENT"));
        assertTrue(EventWeights.isValid("SHARE"));
        assertTrue(EventWeights.isValid("HIDE"));
        assertTrue(EventWeights.isValid("SKIP"));
    }

    @Test
    void isValidReturnsFalseForUnknownType() {
        assertFalse(EventWeights.isValid("EXPLODE"));
        assertFalse(EventWeights.isValid(""));
        assertFalse(EventWeights.isValid(null));
    }
}

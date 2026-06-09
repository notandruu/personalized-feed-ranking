package com.feedranker;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.feedranker.api.AdminService;
import com.feedranker.api.FeedController;
import com.feedranker.api.FeedItem;
import com.feedranker.api.FeedResponse;
import com.feedranker.events.EventProducer;
import com.feedranker.feed.FeedService;
import com.feedranker.health.HealthChecker;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.util.List;
import java.util.Map;

import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@WebMvcTest(FeedController.class)
class FeedControllerTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    ObjectMapper objectMapper;

    @MockBean
    FeedService feedService;

    @MockBean
    EventProducer eventProducer;

    @MockBean
    HealthChecker healthChecker;

    @MockBean
    AdminService adminService;

    @Test
    void healthEndpointReturnsOk() throws Exception {
        when(healthChecker.check()).thenReturn(Map.of(
                "status", "ok",
                "postgres", "ok",
                "redis", "ok",
                "kafka", "ok",
                "scorer", "ok"
        ));

        mockMvc.perform(get("/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ok"))
                .andExpect(jsonPath("$.postgres").value("ok"));
    }

    @Test
    void getFeedReturnsFeedResponse() throws Exception {
        FeedResponse mockFeed = new FeedResponse(
                1L, "hybrid-v1", false, false, true,
                List.of(new FeedItem(100L, 0.9, "embedding+topic+popularity"))
        );
        when(feedService.getFeed(1L, 20)).thenReturn(mockFeed);

        mockMvc.perform(get("/feed?user_id=1&limit=20"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.userId").value(1))
                .andExpect(jsonPath("$.cacheHit").value(false))
                .andExpect(jsonPath("$.items").isArray())
                .andExpect(jsonPath("$.items[0].contentId").value(100));
    }

    @Test
    void postEventAcceptsValidPayload() throws Exception {
        String body = """
                {"user_id": 1, "content_id": 42, "event_type": "LIKE"}
                """;

        mockMvc.perform(post("/events")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.status").value("accepted"))
                .andExpect(jsonPath("$.eventId").isNotEmpty());

        verify(eventProducer, times(1)).send(any());
    }

    @Test
    void postEventRejectsInvalidEventType() throws Exception {
        String body = """
                {"user_id": 1, "content_id": 42, "event_type": "EXPLODE"}
                """;

        mockMvc.perform(post("/events")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isBadRequest());

        verify(eventProducer, never()).send(any());
    }

    @Test
    void postEventRejectsMissingUserId() throws Exception {
        String body = """
                {"content_id": 42, "event_type": "LIKE"}
                """;

        mockMvc.perform(post("/events")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    void postEventRejectsNegativeContentId() throws Exception {
        String body = """
                {"user_id": 1, "content_id": -5, "event_type": "VIEW"}
                """;

        mockMvc.perform(post("/events")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    void feedLimitCappedAt100() throws Exception {
        FeedResponse mockFeed = new FeedResponse(1L, "hybrid-v1", false, false, true, List.of());
        when(feedService.getFeed(1L, 100)).thenReturn(mockFeed);

        mockMvc.perform(get("/feed?user_id=1&limit=9999"))
                .andExpect(status().isOk());

        verify(feedService).getFeed(1L, 100);
    }
}

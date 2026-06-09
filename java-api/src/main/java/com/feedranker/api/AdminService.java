package com.feedranker.api;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.Map;

@Service
public class AdminService {

    private final RestClient scorerClient;

    public AdminService(@Value("${app.python-scorer-url}") String scorerUrl) {
        this.scorerClient = RestClient.builder().baseUrl(scorerUrl).build();
    }

    public ResponseEntity<Map<String, String>> triggerRetrain() {
        try {
            scorerClient.post().uri("/train").retrieve().toBodilessEntity();
            return ResponseEntity.ok(Map.of("status", "training_started",
                    "message", "Model training initiated"));
        } catch (Exception e) {
            return ResponseEntity.internalServerError()
                    .body(Map.of("status", "error", "message", e.getMessage()));
        }
    }
}

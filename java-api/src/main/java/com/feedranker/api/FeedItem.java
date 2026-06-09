package com.feedranker.api;

public record FeedItem(long contentId, double score, String reason) {}

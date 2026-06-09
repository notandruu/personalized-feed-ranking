package com.feedranker;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableAsync;

@SpringBootApplication
@EnableAsync
public class FeedRankerApplication {
    public static void main(String[] args) {
        SpringApplication.run(FeedRankerApplication.class, args);
    }
}

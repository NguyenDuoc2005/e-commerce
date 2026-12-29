package com.ecommerce.gateway.config;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.cloud.gateway.route.RouteLocator;
import org.springframework.cloud.gateway.route.builder.RouteLocatorBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
@ConditionalOnProperty(name = "chatbot.enabled", havingValue = "true")
public class ChatbotRouteConfig {
    @Bean
    RouteLocator chatbotRouteLocator(RouteLocatorBuilder builder) {
        return builder.routes()
                .route("chatbot-service", route -> route
                        .path("/api/v1/buyer/chatbot/**")
                        .uri("lb://chatbot-service"))
                .build();
    }
}

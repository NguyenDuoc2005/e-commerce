package com.ecommerce.gateway;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.cloud.gateway.route.RouteLocator;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "eureka.client.enabled=false", "security.gateway-token=fixture-gateway-token",
        "security.internal-service-token=fixture-internal-token"
})
class ChatbotRouteDisabledTest {
    @Autowired RouteLocator routes;

    @Test void noChatbotRouteWithoutOptIn() {
        var registered = routes.getRoutes().collectList().block();
        assertThat(registered).noneSatisfy(route -> assertThat(route.getId()).isEqualTo("chatbot-service"));
        assertThat(registered).hasSize(9);
    }
}

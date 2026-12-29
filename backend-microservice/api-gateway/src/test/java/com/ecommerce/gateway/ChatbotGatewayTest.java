package com.ecommerce.gateway;

import com.sun.net.httpserver.HttpServer;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.SignatureAlgorithm;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.cloud.gateway.route.RouteLocator;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.web.reactive.function.client.WebClient;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.concurrent.atomic.AtomicReference;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "chatbot.enabled=true", "eureka.client.enabled=false",
        "spring.cloud.loadbalancer.cache.enabled=false",
        "jwt.secret=fixture-only-signing-key-with-at-least-32-bytes",
        "security.gateway-token=fixture-gateway-token",
        "security.internal-service-token=fixture-internal-token"
})
class ChatbotGatewayTest {
    private static final String KEY = "fixture-only-signing-key-with-at-least-32-bytes";
    private static final AtomicReference<com.sun.net.httpserver.Headers> HEADERS = new AtomicReference<>();
    private static final HttpServer BACKEND = backend();
    @LocalServerPort int port;
    @Autowired RouteLocator routeLocator;

    private static HttpServer backend() {
        try {
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/", exchange -> {
                HEADERS.set(exchange.getRequestHeaders());
                byte[] body = "{\"data\":{\"items\":[],\"nextCursor\":null}}".getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                try (var output = exchange.getResponseBody()) { output.write(body); }
            });
            server.start();
            return server;
        } catch (Exception error) { throw new IllegalStateException(error); }
    }

    @DynamicPropertySource
    static void backendAddress(DynamicPropertyRegistry registry) {
        registry.add("spring.cloud.discovery.client.simple.instances.chatbot-service[0].uri",
                () -> "http://127.0.0.1:" + BACKEND.getAddress().getPort());
        registry.add("spring.cloud.discovery.client.simple.instances.seller-service[0].uri",
                () -> "http://127.0.0.1:" + BACKEND.getAddress().getPort());
    }

    @AfterAll static void close() { BACKEND.stop(0); }

    private String token(String role, String type, boolean expired, boolean userId) {
        var builder = Jwts.builder().claim("role", role).claim("tokenType", type)
                .setExpiration(Date.from(Instant.now().plusSeconds(expired ? -60 : 300)));
        if (userId) { builder.claim("userId", "buyer-a"); }
        return builder.signWith(Keys.hmacShaKeyFor(KEY.getBytes(StandardCharsets.UTF_8)), SignatureAlgorithm.HS256).compact();
    }

    private int status(String bearer) {
        return WebClient.create("http://127.0.0.1:" + port).get()
                .uri("/api/v1/buyer/chatbot/conversations")
                .headers(headers -> { if (bearer != null) { headers.setBearerAuth(bearer); } })
                .exchangeToMono(response -> response.releaseBody().thenReturn(response.statusCode().value()))
                .block();
    }

    @Test void jwtAndRoleAreRequiredBeforeProxying() {
        HEADERS.set(null);
        assertThat(status(null)).isEqualTo(401);
        assertThat(status("invalid")).isEqualTo(401);
        assertThat(status(token("USERS", "REFRESH", false, true))).isEqualTo(401);
        assertThat(status(token("USERS", "ACCESS", true, true))).isEqualTo(401);
        assertThat(status(token("SELLER", "ACCESS", false, true))).isEqualTo(403);
        assertThat(HEADERS.get()).isNull();
    }

    @Test void buyerGets200AndSpoofedHeadersAreReplaced() {
        String bearer = token("USERS", "ACCESS", false, true);
        int result = WebClient.create("http://127.0.0.1:" + port).get()
                .uri("/api/v1/buyer/chatbot/conversations")
                .headers(headers -> {
                    headers.setBearerAuth(bearer);
                    headers.add("X-User-Id", "buyer-b");
                    headers.add("X-User-Id", "buyer-c");
                    headers.add("X-Gateway-Token", "forged");
                    headers.add("X-Seller-Id", "forged");
                    headers.add("X-Internal-Service-Token", "forged");
                }).exchangeToMono(response -> response.releaseBody().thenReturn(response.statusCode().value())).block();
        assertThat(result).isEqualTo(200);
        assertThat(HEADERS.get().get("X-User-Id")).containsExactly("buyer-a");
        assertThat(HEADERS.get().get("X-Gateway-Token")).containsExactly("fixture-gateway-token");
        assertThat(HEADERS.get().getFirst("X-Internal-Service-Token")).isNull();
        assertThat(HEADERS.get().getFirst("X-Seller-Id")).isNull();
        assertThat(HEADERS.get().getFirst("Authorization")).isEqualTo("Bearer " + bearer);
    }

    @Test void existingSellerChatRouteAndOtherRoutesRemainRegistered() {
        var routes = routeLocator.getRoutes().collectList().block();
        assertThat(routes).anySatisfy(route -> {
            assertThat(route.getId()).isEqualTo("seller-service");
            assertThat(route.getUri().toString()).isEqualTo("lb://seller-service");
        });
        assertThat(routes).anySatisfy(route -> assertThat(route.getId()).isEqualTo("chatbot-service"));
        assertThat(routes).hasSize(10);
        int chatStatus = WebClient.create("http://127.0.0.1:" + port).get()
                .uri("/api/v1/buyer/chat/conversations")
                .headers(headers -> headers.setBearerAuth(token("USERS", "ACCESS", false, true)))
                .exchangeToMono(response -> response.releaseBody().thenReturn(response.statusCode().value())).block();
        assertThat(chatStatus).isEqualTo(200);
        assertThat(status(token("USERS", "ACCESS", false, false))).isEqualTo(200);
        assertThat(HEADERS.get().getFirst("X-User-Id")).isNull();
        // The downstream Python boundary must reject this missing identity (covered in pytest).
    }
}

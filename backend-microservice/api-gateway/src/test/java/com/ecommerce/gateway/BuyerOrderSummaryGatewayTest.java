package com.ecommerce.gateway;

import com.sun.net.httpserver.HttpServer;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.SignatureAlgorithm;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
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
        "chatbot.enabled=false", "eureka.client.enabled=false",
        "spring.cloud.loadbalancer.cache.enabled=false",
        "jwt.secret=u06a-test-signing-key-only-with-at-least-32-bytes",
        "security.gateway-token=u06a-test-gateway", "security.internal-service-token=u06a-test-internal"
})
class BuyerOrderSummaryGatewayTest {
    private static final String KEY = "u06a-test-signing-key-only-with-at-least-32-bytes";
    private static final AtomicReference<com.sun.net.httpserver.Headers> HEADERS = new AtomicReference<>();
    private static final AtomicReference<String> PATH = new AtomicReference<>();
    private static final HttpServer BACKEND = backend();
    @LocalServerPort int port;

    private static HttpServer backend() {
        try {
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/", exchange -> {
                HEADERS.set(exchange.getRequestHeaders());
                PATH.set(exchange.getRequestURI().toString());
                byte[] body = "{\"data\":[]}".getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                try (var out = exchange.getResponseBody()) { out.write(body); }
            });
            server.start();
            return server;
        } catch (Exception ex) { throw new IllegalStateException(ex); }
    }

    @DynamicPropertySource static void address(DynamicPropertyRegistry registry) {
        registry.add("spring.cloud.discovery.client.simple.instances.order-service[0].uri",
                () -> "http://127.0.0.1:" + BACKEND.getAddress().getPort());
    }
    @AfterAll static void close() { BACKEND.stop(0); }

    private String token(String role, String type, boolean expired) {
        return Jwts.builder().claim("userId", "buyer-a").claim("role", role).claim("tokenType", type)
                .setExpiration(Date.from(Instant.now().plusSeconds(expired ? -60 : 300)))
                .signWith(Keys.hmacShaKeyFor(KEY.getBytes(StandardCharsets.UTF_8)), SignatureAlgorithm.HS256).compact();
    }

    private int status(String path, String bearer) {
        return WebClient.create("http://127.0.0.1:" + port).get().uri(path)
                .headers(headers -> {
                    if (bearer != null) headers.setBearerAuth(bearer);
                    headers.add("X-User-Id", "buyer-b");
                    headers.add("X-Gateway-Token", "forged");
                    headers.add("X-Internal-Service-Token", "forged");
                }).exchangeToMono(response -> response.releaseBody().thenReturn(response.statusCode().value())).block();
    }

    @Test void bothSummaryRoutesKeepAuthenticationAndReplaceSpoofedIdentity() {
        String bearer = token("USERS", "ACCESS", false);
        for (String path : new String[]{"/api/v1/buyer/orders/summaries/recent?limit=5",
                "/api/v1/buyer/orders/summaries/by-code/HD1001"}) {
            assertThat(status(path, bearer)).isEqualTo(200);
            assertThat(PATH.get()).isEqualTo(path);
            assertThat(HEADERS.get().get("X-User-Id")).containsExactly("buyer-a");
            assertThat(HEADERS.get().get("X-Gateway-Token")).containsExactly("u06a-test-gateway");
            assertThat(HEADERS.get().getFirst("X-Internal-Service-Token")).isNull();
        }
    }

    @Test void missingInvalidExpiredRefreshAndWrongRoleNeverReachOrderBackend() {
        HEADERS.set(null);
        String path = "/api/v1/buyer/orders/summaries/recent";
        assertThat(status(path, null)).isEqualTo(401);
        assertThat(status(path, "not-a-token")).isEqualTo(401);
        assertThat(status(path, token("USERS", "REFRESH", false))).isEqualTo(401);
        assertThat(status(path, token("USERS", "ACCESS", true))).isEqualTo(401);
        assertThat(status(path, token("SELLER", "ACCESS", false))).isEqualTo(403);
        assertThat(HEADERS.get()).isNull();
    }
}

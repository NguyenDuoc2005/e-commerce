package com.ecommerce.order.controller;

import com.ecommerce.order.service.BuyerOrderSummaryService;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.Collections;
import java.util.Map;
import java.util.Set;

@RestController
@RequestMapping("/api/v1/buyer/orders/summaries")
public class BuyerOrderSummaryController {
    private final BuyerOrderSummaryService service;

    public BuyerOrderSummaryController(BuyerOrderSummaryService service) {
        this.service = service;
    }

    @GetMapping("/by-code/{code}")
    public ResponseEntity<?> byCode(@PathVariable String code,
            @RequestParam MultiValueMap<String, String> query, HttpServletRequest request) {
        String owner = owner(request);
        validate(query, Set.of());
        return ResponseEntity.ok().cacheControl(org.springframework.http.CacheControl.noStore())
                .body(Map.of("data", service.byCode(owner, code)));
    }

    @GetMapping("/recent")
    public ResponseEntity<?> recent(@RequestParam MultiValueMap<String, String> query,
                                    HttpServletRequest request) {
        String owner = owner(request);
        validate(query, Set.of("limit"));
        String raw = query.getFirst("limit");
        if (raw != null && !raw.matches("[1-5]")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "INVALID_QUERY");
        }
        return ResponseEntity.ok().cacheControl(org.springframework.http.CacheControl.noStore())
                .body(Map.of("data", service.recent(owner, raw == null ? 5 : Integer.parseInt(raw))));
    }

    private static String owner(HttpServletRequest request) {
        var owners = Collections.list(request.getHeaders("X-User-Id"));
        var tokens = Collections.list(request.getHeaders("X-Gateway-Token"));
        // TrustedRequestFilter checks the credential; reject ambiguous header lists here.
        if (owners.size() != 1 || tokens.size() != 1) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "UNTRUSTED_REQUEST");
        }
        BuyerOrderSummaryService.requireOwner(owners.get(0));
        if (request.getContentLengthLong() > 0 || request.getHeader("Transfer-Encoding") != null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "INVALID_QUERY");
        }
        return owners.get(0);
    }

    private static void validate(MultiValueMap<String, String> query, Set<String> allowed) {
        if (!allowed.containsAll(query.keySet()) || query.values().stream().anyMatch(values -> values.size() != 1)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "INVALID_QUERY");
        }
    }

    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<?> error(ResponseStatusException error) {
        // Reasons originate only from fixed codes in this controller/service.
        String code = switch (error.getStatusCode().value()) {
            case 400 -> "INVALID_QUERY";
            case 401 -> "UNTRUSTED_REQUEST";
            case 404 -> "ORDER_NOT_FOUND";
            case 409 -> "ORDER_CODE_AMBIGUOUS";
            default -> "ORDER_SUMMARY_UNAVAILABLE";
        };
        return ResponseEntity.status(error.getStatusCode()).cacheControl(org.springframework.http.CacheControl.noStore())
                .body(Map.of("error", Map.of("code", code, "message", "Request could not be completed")));
    }

    @ExceptionHandler(DataAccessException.class)
    ResponseEntity<?> unavailable(DataAccessException error) {
        return error(new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "ORDER_SUMMARY_UNAVAILABLE"));
    }
}

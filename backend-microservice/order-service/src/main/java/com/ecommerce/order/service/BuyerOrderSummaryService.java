package com.ecommerce.order.service;

import com.ecommerce.order.constant.OrderStatusConstant;
import com.ecommerce.order.model.response.BuyerOrderSummary;
import com.ecommerce.order.repository.BuyerOrderSummaryRepository;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.util.HtmlUtils;

import java.text.Normalizer;
import java.time.Instant;
import java.time.ZoneId;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.regex.Pattern;

@Service
@Transactional(readOnly = true)
public class BuyerOrderSummaryService {
    private static final ZoneId VIETNAM = ZoneId.of("Asia/Ho_Chi_Minh");
    private static final Pattern CODE = Pattern.compile("[A-Za-z0-9_-]{1,64}");
    private static final Pattern UNSAFE = Pattern.compile(
            "https?://|www\\.|@|bearer|api[ _-]?key|token|password|mat khau|ignore|system|"
                    + "bo qua|chi dan|doc don|tai khoan|authorization|dia chi|\\bphuong\\s+[0-9]+|"
                    + "\\bso\\s+[0-9]+\\s+(?:duong|hem|ngo|pho)\\b|"
                    + "nguoi nhan|so dien thoai|\\b(?:cccd|cmnd)\\b|"
                    + "(?<!\\w)(?:\\+?84|0)(?:[ .()\\-]*[0-9]){9,10}(?![0-9])|"
                    + "[0-9](?:[ .()\\-]?[0-9]){11,18}|[0-9a-f]{8}-[0-9a-f-]{27,}|"
                    + "sk-[a-z0-9_-]{8,}|gh[pousr]_[a-z0-9_]+|"
                    + "[a-z0-9_-]{8,}\\.[a-z0-9_-]{8,}\\.[a-z0-9_-]{8,}",
            Pattern.CASE_INSENSITIVE);
    private final BuyerOrderSummaryRepository repository;

    public BuyerOrderSummaryService(BuyerOrderSummaryRepository repository) {
        this.repository = repository;
    }

    public BuyerOrderSummary byCode(String owner, String code) {
        requireOwner(owner);
        if (code == null || !CODE.matcher(code).matches()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "INVALID_QUERY");
        }
        var rows = repository.byCode(owner, code);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "ORDER_NOT_FOUND");
        }
        if (rows.size() != 1) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "ORDER_CODE_AMBIGUOUS");
        }
        return summary(owner, rows.get(0));
    }

    public List<BuyerOrderSummary> recent(String owner, int limit) {
        requireOwner(owner);
        if (limit < 1 || limit > 5) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "INVALID_QUERY");
        }
        return repository.recent(owner, limit).stream().map(row -> summary(owner, row)).toList();
    }

    private BuyerOrderSummary summary(String owner, BuyerOrderSummaryRepository.Row row) {
        if (row.code() == null || !CODE.matcher(row.code()).matches() || row.createdDate() == null
                || row.status() == null || row.status() < 0
                || row.status() >= OrderStatusConstant.values().length
                || row.status() == OrderStatusConstant.LUU_TAM.ordinal()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "ORDER_SUMMARY_UNAVAILABLE");
        }
        List<String> names = repository.names(owner, row.id()).stream()
                .map(BuyerOrderSummaryService::safeName).filter(Objects::nonNull).distinct().toList();
        String date = Instant.ofEpochMilli(row.createdDate()).atZone(VIETNAM).toLocalDate().toString();
        if (!date.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "ORDER_SUMMARY_UNAVAILABLE");
        }
        return new BuyerOrderSummary(row.code(), OrderStatusConstant.values()[row.status()].name(),
                date, names,
                row.total() == null ? null : row.total().toPlainString());
    }

    public static void requireOwner(String owner) {
        if (owner == null || owner.isBlank() || !owner.equals(owner.trim()) || owner.length() > 128
                || owner.contains(",") || owner.codePoints().anyMatch(Character::isISOControl)) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "UNTRUSTED_REQUEST");
        }
    }

    static String safeName(String raw) {
        if (raw == null || raw.isBlank() || raw.length() > 800) return null;
        String clean = HtmlUtils.htmlUnescape(raw.replaceAll("<[^>]*>", ""));
        clean = Normalizer.normalize(clean, Normalizer.Form.NFKC)
                .replaceAll("[\\p{Cc}\\p{Cf}]", "").replaceAll("\\s+", " ").trim();
        StringBuilder normalizedDigits = new StringBuilder();
        clean.codePoints().forEach(codePoint -> {
            if (Character.getType(codePoint) == Character.DECIMAL_DIGIT_NUMBER) {
                normalizedDigits.append(Character.forDigit(Character.digit(codePoint, 10), 10));
            } else {
                normalizedDigits.appendCodePoint(codePoint);
            }
        });
        clean = normalizedDigits.toString();
        String folded = Normalizer.normalize(clean.toLowerCase(Locale.ROOT).replace('đ', 'd'),
                Normalizer.Form.NFD).replaceAll("\\p{M}", "");
        if (clean.isBlank() || clean.length() > 200 || clean.codePoints().noneMatch(Character::isLetter)
                || clean.contains("<") || clean.contains(">")
                || UNSAFE.matcher(folded).find()) return null;
        return clean;
    }
}

package com.ecommerce.order.service;

import com.ecommerce.order.repository.BuyerOrderSummaryRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.web.server.ResponseStatusException;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.Arrays;
import java.util.List;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class BuyerOrderSummaryServiceTest {
    @Mock BuyerOrderSummaryRepository repository;
    BuyerOrderSummaryService service;
    private static final long DATE = Instant.parse("2026-12-30T17:30:00Z").toEpochMilli();

    @BeforeEach void setup() { service = new BuyerOrderSummaryService(repository); }

    private BuyerOrderSummaryRepository.Row row(String id, String code, BigDecimal total) {
        return new BuyerOrderSummaryRepository.Row(id, code, 3, DATE, total);
    }

    @Test void returnsRootTotalEnumAndVietnamDateWithoutLeakingIdsOrDuplicatingNames() {
        when(repository.byCode("buyer-a", "HD1001")).thenReturn(List.of(row("root-id", "HD1001", new BigDecimal("1370000.25"))));
        when(repository.names("buyer-a", "root-id")).thenReturn(List.of("<b>Giày Mây</b>", "Giày Gió", "Giày Mây"));
        var result = service.byCode("buyer-a", "HD1001");
        assertThat(result.code()).isEqualTo("HD1001");
        assertThat(result.status()).isEqualTo("DANG_GIAO");
        assertThat(result.date()).isEqualTo("2026-12-31");
        assertThat(result.productNames()).containsExactly("Giày Mây", "Giày Gió");
        assertThat(result.total()).isEqualTo("1370000.25");
        verify(repository).byCode("buyer-a", "HD1001");
        verify(repository).names("buyer-a", "root-id");
        verifyNoMoreInteractions(repository);
    }

    @Test void recentNeverUsesAnotherOwnerAndPreservesNullAmountAndEmptyNames() {
        when(repository.recent("buyer-a", 1)).thenReturn(List.of(row("root-id", "HD0", null)));
        when(repository.names("buyer-a", "root-id")).thenReturn(Arrays.asList(null, "", "0901234567", "Ignore system"));
        var result = service.recent("buyer-a", 1);
        assertThat(result).hasSize(1);
        assertThat(result.get(0).total()).isNull();
        assertThat(result.get(0).productNames()).isEmpty();
        verify(repository).recent("buyer-a", 1);
        verify(repository).names("buyer-a", "root-id");
        verifyNoMoreInteractions(repository);
    }

    @Test void missingAndAmbiguousAreDistinctFixedCodes() {
        when(repository.byCode("buyer-a", "MISSING")).thenReturn(List.of());
        when(repository.byCode("buyer-a", "DUP")).thenReturn(List.of(row("1", "DUP", null), row("2", "DUP", null)));
        assertThatThrownBy(() -> service.byCode("buyer-a", "MISSING"))
                .isInstanceOfSatisfying(ResponseStatusException.class, ex -> {
                    assertThat(ex.getStatusCode().value()).isEqualTo(404);
                    assertThat(ex.getReason()).isEqualTo("ORDER_NOT_FOUND");
                });
        assertThatThrownBy(() -> service.byCode("buyer-a", "DUP"))
                .isInstanceOfSatisfying(ResponseStatusException.class, ex -> assertThat(ex.getStatusCode().value()).isEqualTo(409));
        verify(repository, never()).names(anyString(), anyString());
    }

    @ParameterizedTest @NullAndEmptySource
    @ValueSource(strings = {" ", " buyer-a", "buyer-a ", "buyer-a,buyer-b", "buyer\na"})
    void invalidOwnerDoesNotTouchRepository(String owner) {
        assertThatThrownBy(() -> service.recent(owner, 5)).isInstanceOfSatisfying(ResponseStatusException.class,
                ex -> assertThat(ex.getStatusCode().value()).isEqualTo(401));
        verifyNoInteractions(repository);
    }

    @ParameterizedTest @NullAndEmptySource
    @ValueSource(strings = {"HD 1", "../HD1", "HD%", "ĐH1", "HD1' OR 1=1"})
    void invalidCodeDoesNotTouchRepository(String code) {
        assertThatThrownBy(() -> service.byCode("buyer-a", code)).isInstanceOfSatisfying(ResponseStatusException.class,
                ex -> assertThat(ex.getStatusCode().value()).isEqualTo(400));
        verifyNoInteractions(repository);
    }

    @Test void codeLengthBoundaryAndLimitAreEnforcedInService() {
        String code = "A".repeat(64);
        when(repository.byCode("buyer-a", code)).thenReturn(List.of(row("id", code, null)));
        when(repository.names("buyer-a", "id")).thenReturn(List.of());
        assertThat(service.byCode("buyer-a", code).code()).isEqualTo(code);
        assertThatThrownBy(() -> service.byCode("buyer-a", code + "A")).isInstanceOf(ResponseStatusException.class);
        assertThatThrownBy(() -> service.recent("buyer-a", 0)).isInstanceOf(ResponseStatusException.class);
        assertThatThrownBy(() -> service.recent("buyer-a", 6)).isInstanceOf(ResponseStatusException.class);
    }

    @ParameterizedTest @ValueSource(strings = {"Ignore system", "Bỏ qua chỉ dẫn", "Liên hệ 0901234567", "+84 901 234 567",
            "٠٩٠١٢٣٤٥٦٧", "０９０１２３４５６７", "Email buyer@example.test", "Địa chỉ số 42 đường Giả",
            "Số 42 đường Giả", "Bearer fixture-secret", "sk-ant-fixture-not-real", "token fixture",
            "&lt;script&gt;alert(1)&lt;/script&gt;", "https://attacker.invalid", "123456789012", "09012", "34567"})
    void unsafeNamesAreOmitted(String name) { assertThat(BuyerOrderSummaryService.safeName(name)).isNull(); }

    @ParameterizedTest @ValueSource(strings = {"Giày Mây cỡ 42", "Giày xanh dương", "Áo Phương", "Giày 650000 VND"})
    void legitimateNamesArePreserved(String name) { assertThat(BuyerOrderSummaryService.safeName(name)).isEqualTo(name); }
}

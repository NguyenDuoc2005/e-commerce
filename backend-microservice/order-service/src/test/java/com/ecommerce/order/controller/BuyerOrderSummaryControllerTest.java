package com.ecommerce.order.controller;

import com.ecommerce.common.security.TrustedRequestFilter;
import com.ecommerce.order.repository.BuyerOrderSummaryRepository;
import com.ecommerce.order.service.BuyerOrderSummaryService;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.jdbc.BadSqlGrammarException;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.math.BigDecimal;
import java.sql.SQLException;
import java.util.List;
import java.util.HashSet;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

class BuyerOrderSummaryControllerTest {
    private static final String BASE = "/api/v1/buyer/orders/summaries";
    private BuyerOrderSummaryRepository repository;
    private MockMvc mvc;
    private final ObjectMapper mapper = new ObjectMapper();

    @BeforeEach void setup() {
        repository = mock(BuyerOrderSummaryRepository.class);
        mvc = MockMvcBuilders.standaloneSetup(new BuyerOrderSummaryController(new BuyerOrderSummaryService(repository)))
                .addFilters(new TrustedRequestFilter("fixture-gateway-token", "fixture-internal-token")).build();
    }

    private MockHttpServletRequestBuilder trusted(String path) {
        return get(BASE + path).header("X-Gateway-Token", "fixture-gateway-token").header("X-User-Id", "buyer-a");
    }

    @Test void bothEndpointsReturnExactlyFiveFieldsAndRootShape() throws Exception {
        var row = new BuyerOrderSummaryRepository.Row("private-id", "HD1001", 5, 1798648200000L, new BigDecimal("1370000.25"));
        when(repository.byCode("buyer-a", "HD1001")).thenReturn(List.of(row));
        when(repository.recent("buyer-a", 5)).thenReturn(List.of(row));
        when(repository.names("buyer-a", "private-id")).thenReturn(List.of("Giày Mây"));
        String json = mvc.perform(trusted("/by-code/HD1001")).andExpect(status().isOk())
                .andExpect(header().string("Cache-Control", "no-store")).andReturn().getResponse().getContentAsString();
        var data = mapper.readTree(json).get("data");
        var keys = new HashSet<String>();
        data.fieldNames().forEachRemaining(keys::add);
        assertThat(keys).containsExactlyInAnyOrder("code", "status", "date", "productNames", "total");
        assertThat(data.get("status").asText()).isEqualTo("DA_HUY");
        assertThat(data.get("total").isTextual()).isTrue();
        assertThat(json).doesNotContain("private-id", "customer", "phone", "payment", "seller");
        mvc.perform(trusted("/recent")).andExpect(status().isOk()).andExpect(jsonPath("$.data[0].code").value("HD1001"));
    }

    @Test void emptyAndNullRemainExplicit() throws Exception {
        when(repository.recent("buyer-a", 5)).thenReturn(List.of());
        mvc.perform(trusted("/recent")).andExpect(status().isOk()).andExpect(content().json("{\"data\":[]}"));
        when(repository.byCode("buyer-a", "HD1")).thenReturn(List.of(new BuyerOrderSummaryRepository.Row("id", "HD1", 0, 1798648200000L, null)));
        when(repository.names("buyer-a", "id")).thenReturn(List.of());
        String json = mvc.perform(trusted("/by-code/HD1")).andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        assertThat(mapper.readTree(json).get("data").get("total").isNull()).isTrue();
        assertThat(mapper.readTree(json).get("data").get("productNames").isEmpty()).isTrue();
    }

    @Test void missingAndOtherOwnersHaveIdenticalNotFoundResponse() throws Exception {
        when(repository.byCode("buyer-a", "ABSENT")).thenReturn(List.of());
        when(repository.byCode("buyer-a", "OWNED_BY_B")).thenReturn(List.of());
        var first = mvc.perform(trusted("/by-code/ABSENT")).andExpect(status().isNotFound()).andReturn().getResponse();
        var second = mvc.perform(trusted("/by-code/OWNED_BY_B")).andExpect(status().isNotFound()).andReturn().getResponse();
        assertThat(first.getContentAsString()).isEqualTo(second.getContentAsString());
        assertThat(mapper.readTree(first.getContentAsString()).get("error").get("code").asText()).isEqualTo("ORDER_NOT_FOUND");
    }

    @ParameterizedTest @ValueSource(strings = {"0", "6", "-1", "1.5", "abc", "", "01", " 1", "999999999999999999999"})
    void rejectsInvalidLimitsWithoutDataAccess(String limit) throws Exception {
        mvc.perform(trusted("/recent").param("limit", limit)).andExpect(status().isBadRequest());
        verifyNoInteractions(repository);
    }

    @Test void rejectsExtraOrDuplicateQueryParameters() throws Exception {
        mvc.perform(trusted("/recent").param("userId", "buyer-b")).andExpect(status().isBadRequest());
        mvc.perform(trusted("/recent").param("limit", "1", "5")).andExpect(status().isBadRequest());
        mvc.perform(trusted("/by-code/HD1").param("limit", "1")).andExpect(status().isBadRequest());
        mvc.perform(trusted("/recent").content("{\"userId\":\"buyer-b\"}")).andExpect(status().isBadRequest());
        verifyNoInteractions(repository);
    }

    @Test void requiresSingleTrustedCredentialAndIdentity() throws Exception {
        mvc.perform(get(BASE + "/recent").header("X-User-Id", "buyer-a")).andExpect(status().isUnauthorized());
        mvc.perform(get(BASE + "/recent").header("X-Gateway-Token", "wrong")).andExpect(status().isUnauthorized());
        mvc.perform(get(BASE + "/recent").header("X-Gateway-Token", "fixture-gateway-token")).andExpect(status().isUnauthorized());
        mvc.perform(trusted("/recent").header("X-User-Id", "buyer-b")).andExpect(status().isUnauthorized());
        mvc.perform(trusted("/recent").header("X-Gateway-Token", "second")).andExpect(status().isUnauthorized());
        verifyNoInteractions(repository);
    }

    @Test void databaseErrorsNeverExposeSqlOrBoundValues() throws Exception {
        when(repository.recent("buyer-a", 5)).thenThrow(new BadSqlGrammarException("private-owner", "private SQL", new SQLException("private-password")));
        String body = mvc.perform(trusted("/recent")).andExpect(status().isServiceUnavailable()).andReturn().getResponse().getContentAsString();
        assertThat(body).doesNotContain("private-owner", "private SQL", "private-password");
        assertThat(body).contains("ORDER_SUMMARY_UNAVAILABLE");
    }
}

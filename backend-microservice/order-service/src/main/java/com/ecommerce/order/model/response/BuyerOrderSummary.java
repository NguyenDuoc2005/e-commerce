package com.ecommerce.order.model.response;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.util.List;

/** Public projection only. Internal ids and fulfillment/payment data never enter this DTO. */
@JsonInclude(JsonInclude.Include.ALWAYS)
public record BuyerOrderSummary(String code, String status, String date,
                                List<String> productNames, String total) {
    public BuyerOrderSummary {
        productNames = List.copyOf(productNames);
    }
}

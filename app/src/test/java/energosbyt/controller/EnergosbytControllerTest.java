package energosbyt.controller;

import energosbyt.config.JacksonConfiguration;
import energosbyt.service.EnergosbytService;
import energosbyt.repository.EnergosbytRepository;

import java.math.BigInteger;
import java.util.List;
import java.util.Optional;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.http.converter.json.JacksonJsonHttpMessageConverter;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import energosbyt.dto.Owner;
import energosbyt.dto.Payment;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class EnergosbytControllerTest {
    private EnergosbytRepository store;
    private MockMvc http;

    @BeforeEach
    void setUp() {
        store = mock(EnergosbytRepository.class);
        http = MockMvcBuilders.standaloneSetup(new EnergosbytController(new EnergosbytService(store)))
                .setControllerAdvice(new ApiExceptionHandler())
                .setMessageConverters(new JacksonJsonHttpMessageConverter(new JacksonConfiguration().jsonMapper()))
                .build();
    }

    @Test
    void unsupportedAcceptReturnsJsonMessage() throws Exception {
        when(store.owner(BigInteger.ONE)).thenReturn(Optional.of(new Owner(BigInteger.ONE, "Name", "phone", "")));
        http.perform(get("/users/1").accept(MediaType.APPLICATION_XML))
                .andExpect(status().isNotAcceptable())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(content().json("{\"message\":\"Not acceptable\"}"));
    }

    @Test
    void validationErrorRemainsJsonWithUnsupportedAccept() throws Exception {
        http.perform(get("/users/invalid").accept(MediaType.APPLICATION_XML))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.message").value("invalid \"id\" parameter"));
    }

    @Test
    void wrongMethodPreservesAllowHeaderAndJsonError() throws Exception {
        http.perform(put("/users/1").accept(MediaType.APPLICATION_XML))
                .andExpect(status().isMethodNotAllowed())
                .andExpect(header().exists("Allow"))
                .andExpect(content().json("{\"message\":\"Method not allowed\"}"));
    }

    @Test
    void reversedReadingPeriodReportsStartDate() throws Exception {
        http.perform(get("/realty/1/readings").param("date_from", "2026-10-02").param("date_to", "2026-10-01"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("invalid \"date_from\" parameter"));
        verifyNoInteractions(store);
    }

    @Test
    void maximumOffsetReturnsEmptyPageWithTotalCount() throws Exception {
        when(store.realtyExists(BigInteger.ONE)).thenReturn(true);
        when(store.invoiceCount(BigInteger.ONE)).thenReturn(36L);
        http.perform(get("/realty/1/invoices").param("offset", "18446744073709551615"))
                .andExpect(status().isOk())
                .andExpect(content().json("{\"invoices\":[],\"count\":36}"));
    }

    @Test
    void paymentsReturnPageAndTotalCount() throws Exception {
        when(store.realtyExists(BigInteger.ONE)).thenReturn(true);
        when(store.paymentCount(BigInteger.ONE)).thenReturn(3L);
        when(store.payments(BigInteger.ONE, 1, 1)).thenReturn(List.of(
                new Payment(BigInteger.TEN, "2026-11-10", "2026-11-05 12:00:00")));

        http.perform(get("/realty/1/payments").param("limit", "1").param("offset", "1"))
                .andExpect(status().isOk())
                .andExpect(content().json("""
                        {"payments":[{"price":10,"invoice_deadline":"2026-11-10",
                        "created_at":"2026-11-05 12:00:00"}],"count":3}
                        """));
    }
}

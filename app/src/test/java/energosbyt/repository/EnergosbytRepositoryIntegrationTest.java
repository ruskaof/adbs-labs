package energosbyt.repository;

import java.math.BigInteger;
import java.time.LocalDate;
import java.util.Map;

import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import energosbyt.config.ClickHouseConfig;
import energosbyt.config.ClickHouseConfiguration;
import energosbyt.config.JacksonConfiguration;

import static org.assertj.core.api.Assertions.assertThat;

@Tag("integration")
class EnergosbytRepositoryIntegrationTest {
    @Test
    void readsLoadedFixturesAcrossThreeShards() throws Exception {
        var env = System.getenv();
        var config = new ClickHouseConfig(env.get("CLICKHOUSE_HOST"), Integer.parseInt(env.get("CLICKHOUSE_HTTP_PORT")),
                env.get("CLICKHOUSE_DATABASE"), env.get("CLICKHOUSE_USER"), env.get("CLICKHOUSE_PASSWORD"));
        try (var client = new ClickHouseConfiguration().clickHouseClient(config)) {
            var queries = new ClickHouseQueries(client, new JacksonConfiguration().jsonMapper());
            var repository = new EnergosbytRepository(queries);
            for (int id = 1; id <= 3; id++) {
                var realty = BigInteger.valueOf(id);
                assertThat(repository.realty(realty)).isPresent();
                assertThat(repository.owner(realty)).isPresent();
                assertThat(repository.invoiceCount(realty)).isEqualTo(36);
                assertThat(repository.invoices(realty, 1, 0)).hasSize(1);
            }
            assertThat(repository.tariff(LocalDate.of(2025, 10, 31)).orElseThrow().priceDayKwph()).isEqualTo(540);
            assertThat(repository.tariff(LocalDate.of(2025, 11, 1)).orElseThrow().priceDayKwph()).isEqualTo(620);
            var maximum = new BigInteger("18446744073709551615");
            assertThat(queries.execute("SELECT {id:UInt64}", Map.of("id", maximum))).isEqualTo(maximum.toString());
        }
    }
}

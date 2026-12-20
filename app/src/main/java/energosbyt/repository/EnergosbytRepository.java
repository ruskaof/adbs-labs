package energosbyt.repository;

import java.math.BigInteger;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import org.springframework.stereotype.Repository;

import energosbyt.dto.Invoice;
import energosbyt.dto.Owner;
import energosbyt.dto.Payment;
import energosbyt.dto.Reading;
import energosbyt.dto.Realty;
import energosbyt.dto.Tariff;

@Repository
public class EnergosbytRepository {
    private final ClickHouseQueries database;

    public EnergosbytRepository(ClickHouseQueries database) {
        this.database = database;
    }

    public Optional<Owner> owner(BigInteger id) {
        return database.rows("""
                SELECT id, fio, phone, phone_prev
                FROM dim_users_dist FINAL WHERE id = {id:UInt64}
                """, Map.of("id", id), Owner.class).stream().findFirst();
    }

    public Optional<Realty> realty(BigInteger id) {
        return database.rows("""
                SELECT id, address, square, type, number, rooms, floor, porch
                FROM dim_realty_dist WHERE id = {id:UInt64}
                """, Map.of("id", id), Realty.class).stream().findFirst();
    }

    public boolean realtyExists(BigInteger id) {
        return exists("SELECT 1 FROM dim_realty_dist WHERE id = {id:UInt64} LIMIT 1", id);
    }

    private boolean exists(String sql, BigInteger id) {
        return database.execute(sql, Map.of("id", id)).equals("1");
    }

    public Optional<Tariff> tariff(LocalDate date) {
        long midnight = date.atStartOfDay().toEpochSecond(ZoneOffset.UTC);
        return database.rows("""
                SELECT id, name, price_day_kwph, price_night_kwph,
                       toString(valid_from) AS valid_from, toString(valid_to) AS valid_to
                FROM dim_tariffs_dist FINAL
                WHERE toInt64(toUnixTimestamp(dim_tariffs_dist.valid_from)) <= {midnight:Int64}
                  AND {midnight:Int64} < toInt64(toUnixTimestamp(dim_tariffs_dist.valid_to))
                ORDER BY dim_tariffs_dist.valid_from DESC, id LIMIT 1
                """, Map.of("midnight", midnight), Tariff.class).stream().findFirst();
    }

    public List<Reading> readings(BigInteger realty, LocalDate from, LocalDate to) {
        return database.rows("""
                SELECT toString(reading_date) AS reading_date, user_id, tariff_id, gauge_id, day_kw, night_kw
                FROM fact_meter_readings_dist FINAL
                WHERE realty_id = {realty:UInt64}
                  AND fact_meter_readings_dist.reading_date BETWEEN {from:Date} AND {to:Date}
                ORDER BY fact_meter_readings_dist.reading_date
                """, Map.of("realty", realty, "from", from, "to", to), Reading.class);
    }

    public long invoiceCount(BigInteger realty) {
        return Long.parseLong(database.execute("""
                SELECT count() FROM fact_invoice_dist WHERE realty_id = {realty:UInt64}
                """, Map.of("realty", realty)));
    }

    public List<Invoice> invoices(BigInteger realty, long limit, long offset) {
        return database.rows("""
                SELECT tariff_id, gauge_id, day_kw, night_kw, price,
                       toString(deadline) AS deadline, toString(created_at) AS created_at
                FROM fact_invoice_dist WHERE realty_id = {realty:UInt64}
                ORDER BY fact_invoice_dist.created_at DESC, gauge_id, tariff_id, day_kw, night_kw, price, deadline
                LIMIT {limit:UInt64} OFFSET {offset:UInt64}
                """, Map.of("realty", realty, "limit", limit, "offset", offset), Invoice.class);
    }

    public long paymentCount(BigInteger realty) {
        return Long.parseLong(database.execute("""
                SELECT count() FROM fact_payments_dist WHERE realty_id = {realty:UInt64}
                """, Map.of("realty", realty)));
    }

    public List<Payment> payments(BigInteger realty, long limit, long offset) {
        return database.rows("""
                SELECT price, toString(invoice_deadline) AS invoice_deadline, toString(created_at) AS created_at
                FROM fact_payments_dist WHERE realty_id = {realty:UInt64}
                ORDER BY fact_payments_dist.created_at DESC, invoice_deadline, price
                LIMIT {limit:UInt64} OFFSET {offset:UInt64}
                """, Map.of("realty", realty, "limit", limit, "offset", offset), Payment.class);
    }
}

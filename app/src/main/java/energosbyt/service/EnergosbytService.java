package energosbyt.service;

import java.math.BigInteger;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.Optional;

import org.springframework.stereotype.Service;

import energosbyt.dto.Invoices;
import energosbyt.dto.Owner;
import energosbyt.dto.Payments;
import energosbyt.dto.Reading;
import energosbyt.dto.Readings;
import energosbyt.dto.Realty;
import energosbyt.dto.Tariff;
import energosbyt.exception.DomainException;
import energosbyt.repository.EnergosbytRepository;

@Service
public class EnergosbytService {
    private static final LocalDate MIN_DATE = LocalDate.of(1970, 1, 1);
    private static final LocalDate MAX_DATE = MIN_DATE.plusDays(0xffff);

    private final EnergosbytRepository repository;

    public EnergosbytService(EnergosbytRepository repository) {
        this.repository = repository;
    }

    public Owner owner(String id) {
        return found(repository.owner(pathId(id)));
    }

    public Realty realty(String id) {
        return found(repository.realty(pathId(id)));
    }

    public Readings readings(String id, String dateFrom, String dateTo) {
        BigInteger realty = pathId(id);
        LocalDate from = dateParameter(dateFrom, "date_from");
        LocalDate to = dateParameter(dateTo, "date_to");
        if (from.isAfter(to)) {
            throw DomainException.parameter("date_from");
        }
        requireFound(repository.realtyExists(realty));

        LocalDate first = from.isBefore(MIN_DATE) ? MIN_DATE : from;
        LocalDate last = to.isAfter(MAX_DATE) ? MAX_DATE : to;
        List<Reading> readings = first.isAfter(last) ? List.of() : repository.readings(realty, first, last);
        return new Readings(readings, readings.size());
    }

    private record Page(BigInteger realty, BigInteger size, BigInteger skip) {
        long limit(long total) {
            return size.min(BigInteger.valueOf(total).subtract(skip).max(BigInteger.ZERO)).longValueExact();
        }
    }

    private Page page(String id, String limit, String offset) {
        BigInteger realty = pathId(id);
        BigInteger pageSize = limit == null ? BigInteger.TEN : unsigned(limit, "limit");
        BigInteger skip = offset == null ? BigInteger.ZERO : unsigned(offset, "offset");
        requireFound(repository.realtyExists(realty));
        return new Page(realty, pageSize, skip);
    }

    public Invoices invoices(String id, String limit, String offset) {
        Page page = page(id, limit, offset);
        long total = repository.invoiceCount(page.realty());
        long size = page.limit(total);
        return new Invoices(size == 0 ? List.of() : repository.invoices(page.realty(), size, page.skip().longValueExact()), total);
    }

    public Payments payments(String id, String limit, String offset) {
        Page page = page(id, limit, offset);
        long total = repository.paymentCount(page.realty());
        long size = page.limit(total);
        return new Payments(size == 0 ? List.of() : repository.payments(page.realty(), size, page.skip().longValueExact()), total);
    }

    public Tariff tariff(String date) {
        return found(repository.tariff(dateParameter(date, "date")));
    }

    private static BigInteger pathId(String value) {
        BigInteger id = unsigned(value, "id");
        if (id.signum() == 0) {
            throw DomainException.parameter("id");
        }
        return id;
    }

    private static BigInteger unsigned(String value, String parameter) {
        if (value.isEmpty() || !value.chars().allMatch(character -> character >= '0' && character <= '9')) {
            throw DomainException.parameter(parameter);
        }
        var number = new BigInteger(value);
        if (number.bitLength() > 64) {
            throw DomainException.parameter(parameter);
        }
        return number;
    }

    private static Optional<LocalDate> parseDate(String value) {
        if (value == null || value.length() != 10) {
            return Optional.empty();
        }
        try {
            var date = LocalDate.parse(value);
            return date.toString().equals(value) ? Optional.of(date) : Optional.empty();
        } catch (DateTimeParseException error) {
            return Optional.empty();
        }
    }

    private static LocalDate dateParameter(String value, String name) {
        return parseDate(value).orElseThrow(() -> DomainException.parameter(name));
    }

    private static <T> T found(Optional<T> value) {
        return value.orElseThrow(DomainException::notFound);
    }

    private static void requireFound(boolean exists) {
        if (!exists) {
            throw DomainException.notFound();
        }
    }
}

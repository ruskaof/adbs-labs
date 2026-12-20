package energosbyt.dto;

import java.math.BigInteger;

public record Payment(BigInteger price, String invoiceDeadline, String createdAt) {}

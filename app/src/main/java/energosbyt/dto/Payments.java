package energosbyt.dto;

import java.util.List;

public record Payments(List<Payment> payments, long count) {}

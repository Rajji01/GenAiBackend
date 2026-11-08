package com.ticketing.inventory.service;

import com.ticketing.inventory.dto.SeatResponse;
import com.ticketing.inventory.repository.SeatRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
@RequiredArgsConstructor
public class SeatService {

    private final SeatRepository repo;
    private final AvailabilityCache cache;

    // No such-show validation here on purpose: inventory-service doesn't
    // own the concept of a "show" (catalog-service does, Phase 2) — an
    // unknown showId just has zero seats, which is an honest empty list,
    // not an error.
    //
    // §3-14 walk 21: the read now goes cache-aside (3s TTL + single-flight
    // fill + delete-on-write from every seat-state mutation). The mapping
    // to SeatResponse moved here from the controller because the DTO is
    // what gets cached — caching entities would drag JPA internals (and
    // the deliberately-hidden @Version) into Redis.
    public List<SeatResponse> getAvailability(Long showId) {
        return cache.getOrLoad(showId, () -> repo.findByShowId(showId).stream()
                .map(SeatResponse::from)
                .toList());
    }
}

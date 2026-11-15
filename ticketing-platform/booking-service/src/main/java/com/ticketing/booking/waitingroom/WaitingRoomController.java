package com.ticketing.booking.waitingroom;

import com.ticketing.booking.service.WaitingRoomService;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

// §3-14 walk 43 — the queue's public door. POST because enter has a side
// effect (first call assigns your queue number); it is still IDEMPOTENT —
// polling it re-judges the SAME number (the Lua script guarantees one
// number per client), so the retry guidance is simply "call enter again
// after retry_after_seconds".
//
// Client identity: same cooperative X-Client-Id / remote-addr scheme as
// RateLimitFilter — in prod the gateway-authenticated principal lands here.
@RestController
@RequestMapping("/waiting-room")
public class WaitingRoomController {

    private final WaitingRoomService waitingRoom;

    public WaitingRoomController(WaitingRoomService waitingRoom) {
        this.waitingRoom = waitingRoom;
    }

    @PostMapping("/enter")
    public ResponseEntity<Map<String, Object>> enter(HttpServletRequest request) {
        if (!waitingRoom.enabled()) {
            // Honest no-op outside a sale window: you're "admitted" because
            // there IS no queue — clients can call this unconditionally.
            return ResponseEntity.ok(Map.of("admitted", true, "waiting_room_active", false));
        }
        String clientKey = clientKey(request);
        WaitingRoomService.EnterResult result = waitingRoom.enter(clientKey);
        if (result.admitted()) {
            return ResponseEntity.ok(Map.of(
                    "admitted", true,
                    "waiting_room_active", true));
        }
        return ResponseEntity.ok()
                .header("Retry-After", String.valueOf(result.retryAfterSeconds()))
                .body(Map.of(
                        "admitted", false,
                        "waiting_room_active", true,
                        "ahead_of_you", result.aheadOfMe(),
                        "retry_after_seconds", result.retryAfterSeconds()));
    }

    private String clientKey(HttpServletRequest request) {
        String header = request.getHeader("X-Client-Id");
        if (header != null && !header.isBlank()) {
            return header.trim();
        }
        return request.getRemoteAddr();
    }
}

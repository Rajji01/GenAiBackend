package com.ticketing.booking.waitingroom;

import com.ticketing.booking.service.WaitingRoomService;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

// §3-14 walk 43 — the controlled-release heartbeat. All the logic (lease,
// head-never-passes-tail, fail-open logging) lives in the service; this
// class exists only so the schedule is visible in one line. PUBLIC method
// on another bean = no self-invocation, the proxy actually runs (the
// walk-15/18 lesson, applied at birth instead of patched later).
@Component
public class WaitingRoomReleaser {

    private final WaitingRoomService waitingRoom;

    public WaitingRoomReleaser(WaitingRoomService waitingRoom) {
        this.waitingRoom = waitingRoom;
    }

    @Scheduled(fixedDelayString = "${booking.waitingroom.tick-ms:1000}")
    public void tick() {
        waitingRoom.releaseTick();
    }
}

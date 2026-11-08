package design;

import java.util.ArrayDeque;
import java.util.Deque;

/**
 * LC 362 — Design Hit Counter: count hits in the last 300 seconds.
 * (DSA solved-log #3; the pattern behind EVERY sliding-window limiter.)
 *
 * Repo bridge: this is narration's rate_limiter.py as a whiteboard
 * problem — "how many events in the trailing window" IS the sliding
 * window rate limiter's accounting half; add "refuse if count >= N" and
 * you have shipped code. The two variants below are exactly the two
 * designs an interviewer wants compared:
 *
 * Variant A — deque of timestamps (exact, like rate_limiter.py):
 *   hit    O(1) amortized   getHits O(k) evictions, k = expired entries
 *   memory O(hits-in-window)  ← unbounded under attack: 1M hits = 1M longs.
 *
 * Variant B — circular buckets (the scale answer):
 *   two fixed arrays of size W=300: times[i] + counts[i], index = sec % W.
 *   A bucket whose stored second != the current second is STALE (lapped)
 *   and reads as 0 / gets reset on write.
 *   hit O(1), getHits O(W) (constant, W fixed), memory O(W) — INDEPENDENT
 *   of traffic. Trade: second-granularity (hits inside one second pool),
 *   which is also why Redis fixed-window INCR+EXPIRE limiters work.
 *
 * The senior beat: A is exact but memory scales with the attacker;
 * B is bounded but granular — a limiter guarding YOUR capacity takes B,
 * an accountant mirroring an exact external quota takes A (same
 * window-vs-bucket "the algorithm follows the abuse shape" argument as
 * LLD.md Card 2). Concurrency note for the follow-up: production wraps
 * hit/getHits in a lock or makes buckets AtomicLongArray; and use a
 * monotonic clock, never wall-clock (NTP steps backwards).
 */
public class HitCounter {

    private static final int WINDOW = 300;

    // ---- Variant A: exact timestamps ----
    static class DequeCounter {
        private final Deque<Integer> hits = new ArrayDeque<>();

        void hit(int timestamp) {
            hits.addLast(timestamp);
        }

        int getHits(int timestamp) {
            // Evict everything older than the trailing window. Each entry
            // is evicted at most once over its lifetime → O(1) amortized.
            while (!hits.isEmpty() && hits.peekFirst() <= timestamp - WINDOW) {
                hits.pollFirst();
            }
            return hits.size();
        }
    }

    // ---- Variant B: circular buckets, O(300) memory forever ----
    static class BucketCounter {
        private final int[] times = new int[WINDOW];
        private final int[] counts = new int[WINDOW];

        void hit(int timestamp) {
            int idx = timestamp % WINDOW;
            if (times[idx] != timestamp) {
                // Lapped bucket from a previous revolution — reclaim it.
                times[idx] = timestamp;
                counts[idx] = 1;
            } else {
                counts[idx]++;
            }
        }

        int getHits(int timestamp) {
            int total = 0;
            for (int i = 0; i < WINDOW; i++) {
                // Count only buckets written within the trailing window;
                // stale (lapped-but-unwritten) buckets fail this check.
                if (timestamp - times[i] < WINDOW && times[i] <= timestamp) {
                    total += counts[i];
                }
            }
            return total;
        }
    }

    public static void main(String[] args) {
        // Same script run against both variants — behavior must agree.
        DequeCounter a = new DequeCounter();
        BucketCounter b = new BucketCounter();

        // LC's canonical sequence.
        for (int t : new int[]{1, 2, 3}) { a.hit(t); b.hit(t); }
        assertEq(a.getHits(4), 3, "A: 3 hits visible at t=4");
        assertEq(b.getHits(4), 3, "B: 3 hits visible at t=4");

        a.hit(300); b.hit(300);
        assertEq(a.getHits(300), 4, "A: t=1,2,3,300 all within (0,300]");
        assertEq(b.getHits(300), 4, "B: t=1,2,3,300 all within (0,300]");

        // At t=301 the window is (1,301] → the t=1 hit expires.
        assertEq(a.getHits(301), 3, "A: t=1 expired at t=301");
        assertEq(b.getHits(301), 3, "B: t=1 expired at t=301");

        // Burst inside ONE second — bucket pooling must still be exact.
        // Window at t=400 is (100, 400] → t=1,2,3 are all expired; only
        // the t=300 hit + the 5-hit burst remain.
        for (int i = 0; i < 5; i++) { a.hit(400); b.hit(400); }
        assertEq(a.getHits(400), 6, "A: 300 + 5x400 (t=1,2,3 expired)");
        assertEq(b.getHits(400), 6, "B: same");

        // The LAP trap (the bug interviewers fish for): a hit at t=700
        // lands in bucket 700%300=100, the SAME bucket as t=400. A naive
        // count-only array would add 700's hits to 400's ghost count.
        a.hit(700); b.hit(700);
        assertEq(a.getHits(700), 1, "A: everything before 401 expired");
        assertEq(b.getHits(700), 1, "B: lapped bucket reset, no ghost 400s");

        // Far-future read: everything expired, incl. stale buckets.
        assertEq(a.getHits(10_000), 0, "A: empty window");
        assertEq(b.getHits(10_000), 0, "B: stale buckets read as zero");

        System.out.println("ALL HITCOUNTER ASSERTIONS PASSED");
    }

    private static void assertEq(int actual, int expected, String what) {
        if (actual != expected) {
            throw new AssertionError(what + " — expected " + expected + " got " + actual);
        }
    }
}

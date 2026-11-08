// Bloom filter — hand-rolled, run-verified (§3-14 walk 23; the last big
// Shrayansh/C&C algorithm gap).
//
// THE CONTRACT (say it exactly): "definitely NOT present" is guaranteed;
// "present" means PROBABLY (false positives happen, false negatives NEVER).
// That asymmetry is the whole design: use it where a wrong "maybe yes" costs
// one cheap double-check, and a wrong "no" would be a correctness bug.
//
// MECHANICS: m-bit array + k hash functions. add(x) sets k bits; contains(x)
// is true iff ALL k bits are set. Bits are never cleared — which is also why
// DELETE IS IMPOSSIBLE (clearing a bit could erase someone else's membership;
// the fix is a COUNTING bloom filter: bytes, inc/dec, ~8x memory).
//
// TUNING (the formulas interviewers expect):
//   optimal m = -n·ln(p) / (ln2)^2      bits for n items at FP rate p
//   optimal k = (m/n)·ln2               hash functions
//   e.g. n=1M, p=1% -> m ≈ 9.6M bits ≈ 1.2 MB, k = 7. A HashSet of 1M
//   36-char UUIDs is ~100+ MB. That ratio is the sales pitch.
//
// K HASHES WITHOUT K FUNCTIONS: Kirsch–Mitzenmacher double hashing —
// g_i(x) = h1(x) + i·h2(x) (mod m) preserves the FP bound; two real hashes
// (FNV-1a with two seeds here) fan out into k.
//
// REPO BRIDGE: notification's dedup-by-event_id does a DB SELECT per event
// (fast path). At real scale: bloom filter in front — "definitely new" skips
// the SELECT entirely (the overwhelmingly common case); "maybe seen" pays
// the SELECT it would have paid anyway. False positive = one wasted SELECT,
// false negative = impossible = no duplicate ever sneaks past. Same shape:
// "username taken?", "URL crawled?", Cassandra/LevelDB SSTable pre-checks.
//
// Self-asserting main: (1) ZERO false negatives over 50k inserts,
// (2) measured FP rate within ~2x of the designed 1%, (3) the sizing
// formulas round-trip, (4) "definitely not" honesty on a disjoint keyspace.

import java.util.BitSet;

public class BloomFilter {

    private final BitSet bits;
    private final int m; // bit count
    private final int k; // hash count

    public BloomFilter(int expectedItems, double fpRate) {
        this.m = optimalM(expectedItems, fpRate);
        this.k = optimalK(m, expectedItems);
        this.bits = new BitSet(m);
    }

    static int optimalM(int n, double p) {
        return (int) Math.ceil(-n * Math.log(p) / (Math.log(2) * Math.log(2)));
    }

    static int optimalK(int m, int n) {
        return Math.max(1, (int) Math.round((double) m / n * Math.log(2)));
    }

    public void add(String key) {
        long h1 = fnv(key, 0x811c9dc5);
        long h2 = fnv(key, 0x01234567) | 1; // odd, so it cycles the whole ring
        for (int i = 0; i < k; i++) {
            bits.set(index(h1, h2, i));
        }
    }

    /** true = PROBABLY present; false = DEFINITELY not. */
    public boolean mightContain(String key) {
        long h1 = fnv(key, 0x811c9dc5);
        long h2 = fnv(key, 0x01234567) | 1;
        for (int i = 0; i < k; i++) {
            if (!bits.get(index(h1, h2, i))) {
                return false; // one unset bit is PROOF of absence
            }
        }
        return true;
    }

    private int index(long h1, long h2, int i) {
        long combined = (h1 + i * h2) % m;
        return (int) (combined < 0 ? combined + m : combined);
    }

    /** FNV-1a 32-bit with a seed, widened to non-negative long. */
    static long fnv(String s, int seed) {
        int h = seed;
        for (int c = 0; c < s.length(); c++) {
            h ^= s.charAt(c);
            h *= 0x01000193;
        }
        return h & 0xffffffffL;
    }

    // ---------------- self-asserting drill ----------------

    public static void main(String[] args) {
        int N = 50_000;
        double P = 0.01;
        BloomFilter bf = new BloomFilter(N, P);
        System.out.printf("sized: m=%d bits (%.1f KB), k=%d for n=%d, p=%.2f%%%n",
                bf.m, bf.m / 8192.0, bf.k, N, P * 100);

        // 1. insert N event-ids; NOT ONE may read absent (the contract's
        //    guaranteed half — a single false negative = a duplicate charge
        //    sneaking past dedup).
        for (int i = 0; i < N; i++) bf.add("event-" + i);
        for (int i = 0; i < N; i++) {
            assertTrue(bf.mightContain("event-" + i), "FALSE NEGATIVE at event-" + i);
        }

        // 2. probe N keys never inserted; measured FP rate ≈ designed p.
        int fp = 0;
        for (int i = 0; i < N; i++) {
            if (bf.mightContain("never-" + i)) fp++;
        }
        double rate = (double) fp / N;
        System.out.printf("false positives: %d/%d = %.3f%% (designed 1%%)%n", fp, N, rate * 100);
        assertTrue(rate < 2 * P, "FP rate blew the design bound: " + rate);
        assertTrue(fp > 0, "0 FPs at this load would mean the measurement is broken, not the filter perfect");

        // 3. sizing formulas round-trip sanity (n=1M, p=1% ≈ 9.59M bits, k=7).
        int m1M = optimalM(1_000_000, 0.01);
        int k1M = optimalK(m1M, 1_000_000);
        assertTrue(m1M > 9_000_000 && m1M < 10_500_000, "m sizing off: " + m1M);
        assertTrue(k1M == 7, "k sizing off: " + k1M);

        // 4. honesty of "definitely not": the N misses above that returned
        //    false are PROOF those keys were never added — no double-check
        //    needed for them. (That's the DB SELECTs the repo bridge skips.)
        System.out.printf("skipped double-checks (definitely-new): %d/%d = %.1f%%%n",
                N - fp, N, 100.0 * (N - fp) / N);

        System.out.println("ALL ASSERTS GREEN - bloom filter behaves");
    }

    private static void assertTrue(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }
}

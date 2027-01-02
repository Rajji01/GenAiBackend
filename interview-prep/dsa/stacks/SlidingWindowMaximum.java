/**
 * DSA #28 — Monotonic DEQUE (§3-14 walk 207, 2027-01-02). Pattern #4's deque half
 * + pattern #1's windowed shape, in one classic.
 *
 * LC239 Sliding Window Maximum: every k-window's max, in O(n). Naive =
 * O(n·k) (re-scan each window). The heap "improvement" is O(n log n) AND
 * subtly wrong-by-default: a heap can't EVICT the element that just left
 * the window without lazy-deletion bookkeeping. The right tool:
 *
 *   "windowed max/min with both ENQUEUE (right) and EXPIRE (left)" ⇒
 *   a DECREASING deque of INDICES.
 *
 * Mechanics to recite: the deque holds indices whose values are strictly
 * decreasing — the CANDIDATES. An element entering at j kills every
 * smaller tail candidate (they can never be a max again while j is
 * alive: j is bigger AND newer = dies later). The front is the window's
 * max; it leaves only when its INDEX expires out of the window — which
 * is why the deque must hold indices, values can't expire.
 *
 * THE TRAPS (each pinned by an assert below):
 *  1. Evict-from-front by INDEX (dq.peekFirst() <= i - k), never by
 *     value — duplicates make value-eviction remove the wrong one.
 *  2. Tail-kill is STRICT (<): equal values must BOTH stay — the older
 *     equal may still be the answer after the newer one... no wait —
 *     actually with equals, the older dies no later than the newer and
 *     is never a STRICTLY better answer, so >= eviction also works;
 *     but < keeps the proof one-line ("bigger AND newer kills") and
 *     both variants are asserted to AGREE — know why, don't memorize.
 *  3. Record an answer only once the first window is complete
 *     (i >= k-1) — off-by-one #1 in interviews.
 *  4. The amortized sentence: every index enters the deque once and
 *     leaves once (front-expiry or tail-kill) ⇒ O(n), despite the
 *     nested-looking while.
 *
 * Why not the heap, said fully: heap gives log n per step AND stale
 * maxima linger — you need (value, index) pairs + a discard loop at the
 * top. Workable, slower, and the discard loop is exactly the deque's
 * front-expiry done worse. Monotonic deque = heap where eviction is
 * free because candidates are kept sorted by construction.
 *
 * Repo bridge: rate_limiter.py's sliding window IS this shape —
 * expire-left by timestamp, append-right — it just needs count, not
 * max; the deque version is "what if the limiter needed the window's
 * peak". The drift monitor's rolling windows (w123/133) are the same
 * enqueue/expire skeleton with different aggregation. Transferable
 * sentence: "a monotonic deque maintains a windowed extremum in O(1)
 * amortized because it never stores a candidate that's both older and
 * weaker."
 *
 * Run: javac SlidingWindowMaximum.java && java -ea SlidingWindowMaximum
 */
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.Deque;

public final class SlidingWindowMaximum {

    /** The canonical O(n): decreasing deque of indices. */
    static int[] maxSlidingWindow(int[] a, int k) {
        int n = a.length;
        int[] ans = new int[n - k + 1];
        Deque<Integer> dq = new ArrayDeque<>();     // indices; values strictly decreasing
        for (int i = 0; i < n; i++) {
            // 1. expire the front if its INDEX left the window (trap 1)
            if (!dq.isEmpty() && dq.peekFirst() <= i - k) dq.pollFirst();
            // 2. kill weaker-and-older tail candidates (trap 2; amortized O(1))
            while (!dq.isEmpty() && a[dq.peekLast()] < a[i]) dq.pollLast();
            dq.addLast(i);
            // 3. answer only once the window is full (trap 3)
            if (i >= k - 1) ans[i - k + 1] = a[dq.peekFirst()];
        }
        return ans;
    }

    /** Variant with >= tail-kill — asserted to agree (know WHY both are correct). */
    static int[] maxSlidingWindowGreedyKill(int[] a, int k) {
        int n = a.length;
        int[] ans = new int[n - k + 1];
        Deque<Integer> dq = new ArrayDeque<>();
        for (int i = 0; i < n; i++) {
            if (!dq.isEmpty() && dq.peekFirst() <= i - k) dq.pollFirst();
            while (!dq.isEmpty() && a[dq.peekLast()] <= a[i]) dq.pollLast(); // kills equals too
            dq.addLast(i);
            if (i >= k - 1) ans[i - k + 1] = a[dq.peekFirst()];
        }
        return ans;
    }

    /** The honest baseline for cross-checking. */
    static int[] brute(int[] a, int k) {
        int[] ans = new int[a.length - k + 1];
        for (int s = 0; s + k <= a.length; s++) {
            int m = Integer.MIN_VALUE;
            for (int j = s; j < s + k; j++) m = Math.max(m, a[j]);
            ans[s] = m;
        }
        return ans;
    }

    public static void main(String[] args) {
        // The LC example, hand-checked.
        assert Arrays.equals(maxSlidingWindow(new int[]{1, 3, -1, -3, 5, 3, 6, 7}, 3),
                new int[]{3, 3, 5, 5, 6, 7});

        // Trap 1 — duplicates: value-eviction would remove the WRONG copy; index-expiry doesn't.
        assert Arrays.equals(maxSlidingWindow(new int[]{4, 4, 2, 1}, 2), new int[]{4, 4, 2});

        // Trap 3 — k == n (one window) and k == 1 (identity).
        assert Arrays.equals(maxSlidingWindow(new int[]{2, 9, 1}, 3), new int[]{9});
        assert Arrays.equals(maxSlidingWindow(new int[]{5, 1, 4}, 1), new int[]{5, 1, 4});

        // Strictly decreasing input: every window's max = its first element;
        // the deque grows to k (nothing gets tail-killed) — expiry does all the work.
        assert Arrays.equals(maxSlidingWindow(new int[]{9, 7, 5, 3, 1}, 2), new int[]{9, 7, 5, 3});

        // Both tail-kill variants agree on randomized input vs brute force (trap 2's "know why").
        java.util.Random r = new java.util.Random(42);
        for (int t = 0; t < 200; t++) {
            int n = 1 + r.nextInt(40), k = 1 + r.nextInt(n);
            int[] a = new int[n];
            for (int i = 0; i < n; i++) a[i] = r.nextInt(10) - 5;   // narrow range ⇒ many duplicates
            int[] expect = brute(a, k);
            assert Arrays.equals(maxSlidingWindow(a, k), expect) : "strict-kill diverged: " + Arrays.toString(a) + " k=" + k;
            assert Arrays.equals(maxSlidingWindowGreedyKill(a, k), expect) : ">=-kill diverged: " + Arrays.toString(a) + " k=" + k;
        }

        // Scale + the amortized claim: 200k elements, k=1000, instant (O(n·k) would be 2e8 scans).
        int n = 200_000;
        int[] big = new int[n];
        java.util.Random r2 = new java.util.Random(7);
        for (int i = 0; i < n; i++) big[i] = r2.nextInt();
        long t0 = System.nanoTime();
        int[] out = maxSlidingWindow(big, 1000);
        long ms = (System.nanoTime() - t0) / 1_000_000;
        assert out.length == n - 1000 + 1;
        assert ms < 2000 : "not O(n)? took " + ms + "ms";

        System.out.println("ALL GREEN — LC239 monotonic deque, both kill-variants brute-checked (200 randomized), 200k in " + ms + "ms");
    }
}

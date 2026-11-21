/**
 * DSA #11 — Heap essentials (§3-14 walk 57, 2026-11-21). Pattern #8 opened.
 *
 * A) Kth Largest in an Array (LC215) — the MIN-heap-of-size-k move (the
 *    Top-K Frequent lesson, re-derived on raw values): keep the k best;
 *    the ROOT is the weakest of them = the answer. O(n log k), streaming-
 *    friendly, bounded memory. Say the alternative unprompted: QUICKSELECT
 *    is O(n) average / O(n²) worst, in-place, NOT streaming — heap wins
 *    when data streams or k << n; quickselect wins one-shot in-memory.
 *
 * B) Kth Largest in a STREAM (LC703) — the same heap turned into a live
 *    object: add() pushes, trims to k, returns the root. THE insight: the
 *    heap IS the answer-state; no recomputation per query.
 *
 * THE TRAPS (pinned below):
 *  1. MIN-heap for LARGEST (and vice versa) — the root must be the
 *     eviction candidate, not the answer-so-far's best.
 *  2. Trim AFTER offer (size > k), never before — pre-trim drops a
 *     potential winner (the Top-K late-heavy-hitter trap, value edition).
 *  3. Duplicates count separately — kth largest is positional, not
 *     distinct ("what's the 2nd largest of [5,5,4]?" = 5, not 4).
 *
 * Repo bridge: the stream variant is the shape of "alert when a value
 * enters the top-k" (p99-ish tracking without sorting the world); and
 * min-heap-of-size-k is what a bounded leaderboard/worst-offenders panel
 * (H14's slowest-endpoints) runs on.
 *
 * Run: javac KthLargest.java && java -ea KthLargest
 */
import java.util.PriorityQueue;

public final class KthLargest {

    /** A) LC215 — kth largest via min-heap of size k. */
    static int kthLargest(int[] nums, int k) {
        PriorityQueue<Integer> heap = new PriorityQueue<>();   // MIN-heap
        for (int n : nums) {
            heap.offer(n);
            if (heap.size() > k) {
                heap.poll();                                   // trim AFTER offer
            }
        }
        return heap.peek();                                     // root = weakest of the best k
    }

    /** B) LC703 — the live version: the heap IS the answer-state. */
    static final class StreamKth {
        private final PriorityQueue<Integer> heap = new PriorityQueue<>();
        private final int k;

        StreamKth(int k, int[] seed) {
            this.k = k;
            for (int n : seed) add(n);
        }

        int add(int value) {
            heap.offer(value);
            if (heap.size() > k) heap.poll();
            return heap.peek();
        }
    }

    public static void main(String[] args) {
        // --- A) one-shot ----------------------------------------------------
        assert kthLargest(new int[]{3, 2, 1, 5, 6, 4}, 2) == 5;
        assert kthLargest(new int[]{3, 2, 3, 1, 2, 4, 5, 5, 6}, 4) == 4;
        // Trap 3: duplicates are positional, not distinct.
        assert kthLargest(new int[]{5, 5, 4}, 2) == 5;
        // k == n: the root is the global minimum.
        assert kthLargest(new int[]{7, 1, 9}, 3) == 1;
        // Trap 2's shape: the LAST element is the winner — a pre-trim
        // implementation would have evicted the slot it needs.
        assert kthLargest(new int[]{1, 2, 3, 100}, 1) == 100;

        // --- B) stream ------------------------------------------------------
        StreamKth s = new StreamKth(3, new int[]{4, 5, 8, 2});
        assert s.add(3) == 4;    // top-3 = {4,5,8}
        assert s.add(5) == 5;    // top-3 = {5,5,8}
        assert s.add(10) == 5;   // top-3 = {5,8,10}
        assert s.add(9) == 8;    // top-3 = {8,9,10}
        assert s.add(4) == 8;    // below the root: no change

        System.out.println("ALL ASSERTS GREEN — min-heap-of-k (one-shot + stream)");
    }
}

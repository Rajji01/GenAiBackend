import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;

/**
 * DSA deposit #2 — Top-K Frequent Elements (LeetCode 347 shape).
 *
 * THE REPO BRIDGE: this is literally what the narration platform's insights
 * do — "top merchants by occurrence count" (walk 5's recurring view, /stats'
 * category breakdown). There SQL does the counting (GROUP BY merchant); here
 * the interviewer wants the in-memory version and, crucially, WHY a heap.
 *
 * The seniority beat — three ways, know when each wins:
 *  1. Sort all buckets:        O(n log n). Fine, lazy, often "not optimal".
 *  2. MIN-heap of size k:      O(n log k). THE answer when k << n or the
 *     data STREAMS: keep the k best seen so far; evict the smallest. You
 *     never hold more than k candidates — this is how "top-k merchants over
 *     a firehose" actually ships (and why the heap is a MIN-heap: the root
 *     is the weakest member, the one a newcomer must beat).
 *  3. Bucket sort by count:    O(n). Counts are bounded by n, so index an
 *     array by frequency. Wins asymptotically; loses when counts are huge
 *     and sparse or memory is tight. Name it, then say why you'd still
 *     often ship the heap (streaming, bounded memory, simpler invariant).
 *
 * Classic traps pinned by the asserts below:
 *  - MIN-heap, not max-heap (max-heap of ALL elements is O(n log n) — the
 *    complexity the interviewer asked you to beat).
 *  - Evict AFTER offering only when size exceeds k (or compare-then-offer);
 *    off-by-one here silently drops a winner.
 *  - Ties: any of the tied elements is acceptable for LC347; SAY that out
 *    loud — determinism needs a secondary tie-break key (walk 9's
 *    display_name does exactly that with (count, alphabetical)).
 */
public final class TopKFrequent {

    static int[] topKFrequent(int[] nums, int k) {
        Map<Integer, Integer> counts = new HashMap<>();
        for (int n : nums) counts.merge(n, 1, Integer::sum);

        // MIN-heap on frequency: the root is always the current weakest of
        // the "best k so far" — the only element a newcomer must beat.
        PriorityQueue<int[]> heap =
                new PriorityQueue<>((a, b) -> Integer.compare(a[1], b[1]));
        for (Map.Entry<Integer, Integer> e : counts.entrySet()) {
            heap.offer(new int[]{e.getKey(), e.getValue()});
            if (heap.size() > k) heap.poll();        // evict the weakest
        }

        int[] out = new int[heap.size()];
        for (int i = out.length - 1; i >= 0; i--) out[i] = heap.poll()[0];
        return out;                                   // most frequent first
    }

    /** O(n) bucket variant — counts are bounded by n, so index by count. */
    static int[] topKFrequentBuckets(int[] nums, int k) {
        Map<Integer, Integer> counts = new HashMap<>();
        for (int n : nums) counts.merge(n, 1, Integer::sum);
        List<List<Integer>> buckets = new ArrayList<>();
        for (int i = 0; i <= nums.length; i++) buckets.add(new ArrayList<>());
        counts.forEach((val, c) -> buckets.get(c).add(val));

        int[] out = new int[k];
        int filled = 0;
        for (int c = buckets.size() - 1; c >= 0 && filled < k; c--)
            for (int val : buckets.get(c)) {
                if (filled == k) break;
                out[filled++] = val;
            }
        return out;
    }

    public static void main(String[] args) {
        // LC347 classic
        assertEq(topKFrequent(new int[]{1, 1, 1, 2, 2, 3}, 2), new int[]{1, 2});
        // k == distinct count — everything comes back
        assertEq(topKFrequent(new int[]{7}, 1), new int[]{7});
        // the eviction trap: a late-arriving heavy hitter must displace
        // an early light one (5 appears last but 4 times)
        assertEq(topKFrequent(new int[]{1, 2, 2, 3, 3, 3, 5, 5, 5, 5}, 2),
                 new int[]{5, 3});
        // bucket variant agrees on the same inputs
        assertEq(topKFrequentBuckets(new int[]{1, 1, 1, 2, 2, 3}, 2), new int[]{1, 2});
        assertEq(topKFrequentBuckets(new int[]{1, 2, 2, 3, 3, 3, 5, 5, 5, 5}, 2),
                 new int[]{5, 3});
        // ordering inside the result: most frequent first (both variants)
        assertEq(topKFrequent(new int[]{9, 9, 9, 8, 8, 7}, 3), new int[]{9, 8, 7});
        System.out.println("TopKFrequent: ALL ASSERTIONS PASSED");
    }

    private static void assertEq(int[] got, int[] want) {
        if (!Arrays.equals(got, want))
            throw new AssertionError("got " + Arrays.toString(got) + " want " + Arrays.toString(want));
    }
}

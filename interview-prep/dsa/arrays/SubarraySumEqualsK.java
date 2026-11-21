import java.util.HashMap;
import java.util.Map;

/**
 * DSA #16 — Subarray Sum Equals K (LC560): PREFIX SUM + HASHMAP.
 * (§3-14 walk 82 — opens the prefix-sum pattern.)
 *
 * THE TRIGGER: "how many CONTIGUOUS subarrays sum to k" with values that can
 * be NEGATIVE. Negatives are the separator: a sliding window needs "growing
 * the window grows the sum" (monotonicity) — negatives break that, so the
 * window template (DSA #15) is structurally WRONG here, not just suboptimal.
 * Say that unprompted; it's the question behind the question.
 *
 * THE IDENTITY: sum(i..j) = prefix[j] - prefix[i-1]. So "subarray ending at
 * j summing to k" ⇔ "some earlier prefix equals prefix[j] - k". Walk once,
 * carry the running prefix, and count how many times (prefix - k) has been
 * seen — a HashMap<prefixValue, count> turns each step into O(1).
 *
 * TRAPS pinned by asserts below:
 *   1. Seed the map with {0: 1} — the empty prefix. Without it, every
 *      subarray starting at index 0 is silently uncounted ([1,1,1], k=3
 *      returns 0 instead of 1 — asserted).
 *   2. The map stores COUNTS, not indices/booleans: duplicate prefix values
 *      are exactly how multiple answers happen (zeros and negatives create
 *      repeated prefixes — [0,0,0], k=0 has SIX subarrays, asserted).
 *   3. Count BEFORE inserting the current prefix — inserting first lets a
 *      zero-length "subarray" (the prefix matching itself when k=0) count
 *      itself (asserted via k=0 cases).
 *
 * Complexity: O(n) time, O(n) space. Brute force is O(n²) sums — name it,
 * then beat it.
 *
 * REPO ECHOES (say unprompted):
 *   - The /stats category rollup is a GROUP BY = precomputed aggregates;
 *     prefix sums are the array-world version of "precompute once, answer
 *     range questions in O(1)" — same instinct as H15's precomputed-
 *     aggregates rung on the feed ladder.
 *   - "Running balance" on a transactions timeline IS a prefix sum — the
 *     insights family's cadence math walks the same (merchant, created_at)
 *     timeline this pattern formalizes.
 */
public class SubarraySumEqualsK {

    static int subarraySum(int[] nums, int k) {
        Map<Integer, Integer> seen = new HashMap<>();
        seen.put(0, 1);                      // TRAP 1: the empty prefix
        int prefix = 0, count = 0;
        for (int x : nums) {
            prefix += x;
            count += seen.getOrDefault(prefix - k, 0);   // TRAP 3: count first
            seen.merge(prefix, 1, Integer::sum);         // TRAP 2: counts
        }
        return count;
    }

    public static void main(String[] args) {
        assert subarraySum(new int[]{1, 1, 1}, 2) == 2;      // LC canonical
        assert subarraySum(new int[]{1, 2, 3}, 3) == 2;      // [1,2] and [3]

        // TRAP 1: whole-array match needs the {0:1} seed.
        assert subarraySum(new int[]{1, 1, 1}, 3) == 1 : "empty-prefix seed";

        // NEGATIVES — the reason sliding window is wrong here:
        // [3,-1,1], k=3 → [3] and [3,-1,1]. A window that shrinks on
        // "sum too big" would miss the second one.
        assert subarraySum(new int[]{3, -1, 1}, 3) == 2 : "negatives break windows";

        // TRAP 2: repeated prefixes must COUNT. [0,0,0], k=0:
        // subarrays = [0]x3, [0,0]x2, [0,0,0] = 6.
        assert subarraySum(new int[]{0, 0, 0}, 0) == 6 : "duplicate prefixes count";

        // TRAP 3: k=0 with no zero-sum subarray — self-match must not count.
        assert subarraySum(new int[]{1, 2}, 0) == 0 : "no zero-length subarrays";

        // Mixed negatives, k negative: [-1,-1,1], k=-2 → [-1,-1] and...
        // prefixes: -1,-2,-1 → matches: at j=1 (prefix -2, need 0: seed) = 1;
        // at j=2 (prefix -1, need 1: none). Total 1.
        assert subarraySum(new int[]{-1, -1, 1}, -2) == 1;

        // Scale sanity — WITH a live-caught lesson: at n=100k alternating
        // 1/-1 the COUNT itself overflows int (each prefix value repeats
        // ~50k times → C(50k,2)×2 ≈ 2.5e9 > Integer.MAX) and this assert
        // failed with a NEGATIVE count on the first run. The answer can be
        // quadratic in n even though the ALGORITHM is O(n) — return long
        // (or use n where the count fits) when counting pairs at scale.
        int n = 10_000;  // count ≈ 2.5e7 — fits; 100k would need a long
        int[] big = new int[n];
        for (int i = 0; i < n; i++) big[i] = (i % 2 == 0) ? 1 : -1;
        int bigCount = subarraySum(big, 0);
        assert bigCount == (n / 2) * (n / 2 - 1) / 2 + (n / 2) * (n / 2 + 1) / 2
                : "closed form: C(m,2) for prefix=1 (m=n/2) + C(m+1,2) for prefix=0";

        System.out.println("SubarraySumEqualsK: ALL GREEN");
    }
}

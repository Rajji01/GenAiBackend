/**
 * DSA #7 — Binary search pattern (§3-14 walk 37, 2026-11-14).
 *
 * Two shapes that cover ~80% of binary-search interview questions:
 *
 * A) Search in Rotated Sorted Array (LC33) — the "one half is always
 *    sorted" insight. At any mid, EITHER [lo..mid] or [mid..hi] is a
 *    normal sorted run (the rotation point is only in one of them).
 *    Decide which half is sorted, check whether target lies INSIDE
 *    that sorted half's range, and keep/discard accordingly. O(log n),
 *    no finding-the-pivot-first second pass needed.
 *
 *    THE TRAP: comparing nums[mid] with nums[hi] vs nums[lo] — with
 *    nums[lo] <= nums[mid] you must treat equality as "left half
 *    sorted" (a 2-element array [3,1]: lo==mid, left half is the
 *    single element — sorted by definition).
 *
 * B) The boundary template (LC278 first-bad-version shape) — binary
 *    search over a MONOTONIC PREDICATE, not over values. The array of
 *    answers looks like [F,F,F,T,T,T]; find the first T. This shape
 *    solves "first bad version", "minimum capacity to ship in D days",
 *    "Koko eating speed", sqrt — anything where feasibility is
 *    monotonic in the answer.
 *
 *    THE TRAP: `mid = lo + (hi - lo) / 2` (overflow-safe) and the
 *    loop `while (lo < hi)` with `hi = mid` (keep the candidate T) /
 *    `lo = mid + 1` (discard a confirmed F). Off-by-one here is THE
 *    classic binary-search bug; this template never needs a +-1
 *    special case at the end — lo IS the answer.
 *
 * Repo bridge: the boundary template is exactly how you'd tune
 * SEMANTIC_CACHE's cosine threshold or a load-shed cap against an SLO:
 * feasibility ("p99 under 2s at cap C") is monotonic in C — binary
 * search the cap, measure per probe. Values change; the F→T boundary
 * structure is the interview skill.
 *
 * Run: javac RotatedSearch.java && java -ea RotatedSearch
 */
public final class RotatedSearch {

    /** A) LC33 — search target in a rotated ascending array, O(log n). */
    static int searchRotated(int[] nums, int target) {
        int lo = 0, hi = nums.length - 1;
        while (lo <= hi) {
            int mid = lo + (hi - lo) / 2;
            if (nums[mid] == target) return mid;
            if (nums[lo] <= nums[mid]) {            // left half [lo..mid] is sorted
                if (nums[lo] <= target && target < nums[mid]) hi = mid - 1;
                else lo = mid + 1;
            } else {                                 // right half [mid..hi] is sorted
                if (nums[mid] < target && target <= nums[hi]) lo = mid + 1;
                else hi = mid - 1;
            }
        }
        return -1;
    }

    /**
     * B) The boundary template: smallest x in [lo, hi] with pred(x)
     * true, where pred is monotonic F..F,T..T. Returns hi+1 if no x
     * satisfies (caller decides what "not found" means).
     */
    interface IntPred { boolean test(int x); }

    static int firstTrue(int lo, int hi, IntPred pred) {
        int from = lo, to = hi + 1;                  // 'to' = the not-found sentinel
        while (from < to) {
            int mid = from + (to - from) / 2;
            if (pred.test(mid)) to = mid;            // mid works — keep it as candidate
            else from = mid + 1;                     // mid fails — answer is right of it
        }
        return from;                                  // from == to == the boundary
    }

    public static void main(String[] args) {
        // --- A) rotated search -------------------------------------------
        int[] r = {4, 5, 6, 7, 0, 1, 2};
        assert searchRotated(r, 0) == 4;
        assert searchRotated(r, 4) == 0;             // first element
        assert searchRotated(r, 2) == 6;             // last element
        assert searchRotated(r, 3) == -1;            // absent, inside the gap
        assert searchRotated(new int[]{3, 1}, 1) == 1;   // THE equality trap case
        assert searchRotated(new int[]{1}, 1) == 0;      // no rotation, size 1
        assert searchRotated(new int[]{1, 2, 3}, 2) == 1; // rotation of 0 positions

        // --- B) boundary template ----------------------------------------
        // first bad version: versions 1..10, bad from 7
        assert firstTrue(1, 10, v -> v >= 7) == 7;
        assert firstTrue(1, 10, v -> v >= 1) == 1;   // all bad
        assert firstTrue(1, 10, v -> false) == 11;   // none bad -> sentinel hi+1
        // integer sqrt via the template: first x with x*x > n, minus 1
        int n = 48;
        int sqrt = firstTrue(0, n, x -> (long) x * x > n) - 1;
        assert sqrt == 6;
        // Koko-shape (LC875 canonical): piles within h=8 hours -> k=4.
        // (Self-caught while writing: first tried h=6 expecting 4 — at
        // k=4 the hours are 1+2+2+3 = 8, not 6. Do the arithmetic
        // BEFORE trusting a remembered answer.)
        int[] piles = {3, 6, 7, 11};
        IntPred canFinish = k -> {
            long hours = 0;
            for (int p : piles) hours += (p + k - 1) / k;  // ceil div
            return hours <= 8;
        };
        assert firstTrue(1, 11, canFinish) == 4;

        System.out.println("ALL ASSERTS GREEN — rotated search + boundary template");
    }
}

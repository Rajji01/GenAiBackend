package dp;

/**
 * #22 — House Robber (LC198) + House Robber II, circular (LC213) — pattern #10, second entry.
 *
 * TRIGGER: "maximize a sum where picking an item FORBIDS its neighbor(s)."
 * Non-adjacency constraints over a line ⇒ the 2-state DP: at each house either
 * (a) rob it (add to best-ending-two-back) or (b) skip it (carry best-so-far).
 *
 * THE STATE DESIGN LESSON (why this is the second DP rep):
 * #18's state was "amount reached"; here the state is positional — and the
 * whole table collapses to TWO rolling variables because dp[i] only ever looks
 * back 2. Say it as the general rule: **the table's width = how far the
 * recurrence reaches back** — O(n) space is a failure to read your own
 * recurrence. (rob, skip) rolling pair:
 *     newRob  = skip + nums[i]     // rob i ⇒ i-1 was skipped
 *     newSkip = max(rob, skip)     // skip i ⇒ best of either at i-1
 *
 * LC213 (circular street) — THE interview trick: house 0 and house n-1 are now
 * neighbors. Don't invent circular DP; DECOMPOSE on a case split that covers
 * everything: any valid plan either skips house 0 or skips house n-1, so
 *     answer = max(rob(nums[0..n-2]), rob(nums[1..n-1]))
 * — two LINEAR runs on slices. The move to narrate: "break the cycle by casing
 * on one element, then reuse the linear solver" (exactly how #10's Floyd
 * phase-2 reduced a cycle question to algebra, and how the repo breaks dual
 * writes: don't solve the cycle, remove it — outbox style).
 *
 * TRAPS (each pinned by an assert):
 *  1) adjacent-but-not-consecutive values: [2,7,9,3,1] = 12 (2+9+1), the
 *     greedy "take the biggest, skip around it" gives 2+7? no — greedy picks
 *     7+3=10 or 9+2+1=12 only by luck; the asserted kill-case [2,1,1,2] = 4
 *     (both ends) defeats every take-the-max greedy. Greedy has NO exchange
 *     argument here (taking a big house changes BOTH neighbors' availability
 *     — non-monotone, the #21 test applied and FAILED, which is the point).
 *  2) LC213 edge: single house — the two slices would both be empty; special-
 *     case n==1 (return nums[0]). Two houses: max of them.
 *  3) all-equal circular [1,1,1,1]: linear would take alternating = 2, circular
 *     must also be 2 (can't take both ends) — asserted.
 *
 * COMPLEXITY: O(n) time, O(1) space, both variants.
 *
 * REPO ECHOES: "picking this forbids its neighbor" = seat-adjacency / exclusive
 * resource shapes; the case-split-to-reuse-the-linear-solver move = the
 * "remove the cycle, don't solve it" instinct (outbox vs dual write; named
 * transitions avoiding cycle detection in P6).
 *
 * Self-verify: javac dp/HouseRobber.java && java -ea dp.HouseRobber
 */
public class HouseRobber {

    /** LC198 — linear street, O(1) space rolling pair. */
    static int rob(int[] nums) {
        return robRange(nums, 0, nums.length - 1);
    }

    private static int robRange(int[] nums, int lo, int hi) {
        int robbed = 0, skipped = 0;                 // best ending at i with/without robbing i
        for (int i = lo; i <= hi; i++) {
            int newRobbed = skipped + nums[i];
            skipped = Math.max(robbed, skipped);
            robbed = newRobbed;
        }
        return Math.max(robbed, skipped);
    }

    /** LC213 — circular street: case-split on house 0 vs house n-1. */
    static int robCircular(int[] nums) {
        int n = nums.length;
        if (n == 1) return nums[0];                  // both slices empty otherwise (trap 2)
        return Math.max(robRange(nums, 0, n - 2), robRange(nums, 1, n - 1));
    }

    /** Greedy counter-example impl: repeatedly take the max, delete neighbors. Kept to assert it fails. */
    static int greedyTakeMax(int[] nums) {
        boolean[] dead = new boolean[nums.length];
        int total = 0;
        while (true) {
            int best = -1;
            for (int i = 0; i < nums.length; i++)
                if (!dead[i] && (best == -1 || nums[i] > nums[best])) best = i;
            if (best == -1) break;
            total += nums[best];
            dead[best] = true;
            if (best > 0) dead[best - 1] = true;
            if (best < nums.length - 1) dead[best + 1] = true;
        }
        return total;
    }

    public static void main(String[] args) {
        // 1) classics
        assert rob(new int[]{1, 2, 3, 1}) == 4;          // 1+3
        assert rob(new int[]{2, 7, 9, 3, 1}) == 12;      // 2+9+1

        // 2) THE greedy kill-case: [4,5,4] — take-the-max grabs the 5 and kills
        //    BOTH 4s (total 5); DP skips the tempting middle and takes 8. Greedy
        //    sometimes gets lucky (asserted on the alternating run below), which
        //    is exactly why "it passed my examples" proves nothing without an
        //    exchange argument (#21's rule — and here the argument FAILS: taking
        //    a house changes both neighbors' availability, non-monotone).
        assert greedyTakeMax(new int[]{4, 5, 4}) == 5;
        assert rob(new int[]{4, 5, 4}) == 8 : "take both ends, skip the tempting middle";
        assert rob(new int[]{3, 5, 3, 5, 3}) == 10;      // indexes 1+3, non-adjacent
        assert greedyTakeMax(new int[]{5, 10, 5, 10, 5, 10, 5}) == 30
                : "greedy gets lucky here — luck is not an argument";

        // 3) circular: ends are neighbors now
        assert robCircular(new int[]{2, 3, 2}) == 3;     // can't take both 2s
        assert robCircular(new int[]{1, 2, 3, 1}) == 4;
        assert robCircular(new int[]{1, 1, 1, 1}) == 2;  // trap 3
        assert robCircular(new int[]{5}) == 5;           // trap 2: single house
        assert robCircular(new int[]{3, 7}) == 7;        // two houses: max

        // 4) linear-vs-circular divergence made visible: [2,1,1,2]
        assert rob(new int[]{2, 1, 1, 2}) == 4;          // both ends on a line
        assert robCircular(new int[]{2, 1, 1, 2}) == 3;  // ends adjacent -> 2+1

        // 5) scale: 1M alternating 1/100 — O(n)/O(1), exact closed form.
        int n = 1_000_000;
        int[] big = new int[n];
        for (int i = 0; i < n; i++) big[i] = (i % 2 == 0) ? 1 : 100;
        // optimal: take every odd index (all the 100s), n/2 of them
        assert rob(big) == (n / 2) * 100;

        System.out.println("HouseRobber: ALL GREEN");
    }
}

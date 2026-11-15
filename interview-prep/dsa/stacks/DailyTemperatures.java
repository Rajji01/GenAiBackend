/**
 * DSA #8 — Monotonic stack (§3-14 walk 42, 2026-11-15). Pattern #4 opened.
 *
 * LC739 Daily Temperatures: for each day, how many days until a warmer
 * one? The naive answer is O(n²) (scan right for each i). The pattern:
 *
 *   "NEXT GREATER (or smaller) ELEMENT to the right/left" ⇒
 *   ONE pass + a stack that stays MONOTONIC.
 *
 * Mechanics to recite: the stack holds INDICES of a strictly
 * DECREASING run of temperatures — days still waiting for their
 * answer. Each new day j POPS every waiting index i with temp[i] <
 * temp[j] (j IS their answer: ans[i] = j - i), then pushes j to wait
 * for its own. Every index is pushed once and popped at most once ⇒
 * O(n) total, despite the nested-looking while.
 *
 * THE TRAPS (each pinned by an assert below):
 *  1. Store INDICES, not values — the answer needs a distance.
 *  2. Strict vs non-strict: "warmer" = strictly greater, so EQUAL
 *     temps do NOT pop (they wait on the stack together) — [80,80,85]
 *     must give [2,1,0], not [1,1,0].
 *  3. Leftovers on the stack at the end = "no warmer day" = 0, by
 *     initialization, not by a cleanup loop.
 *  4. The amortized argument IS the complexity answer — say
 *     "pushed once, popped once" or the interviewer hears O(n²).
 *
 * Repo bridge: "next event that clears me" is the shape of ladder
 * questions over time series — e.g. for each stopped-charge payee,
 * the next sighting that un-flags it; and the histogram variant
 * (LC84, largest rectangle) is capacity-planning math over a load
 * timeline. The transferable skill: a monotonic structure turns
 * "for each element, scan for its answer" into "each element waits
 * exactly once".
 *
 * Run: javac DailyTemperatures.java && java -ea DailyTemperatures
 */
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.Deque;

public final class DailyTemperatures {

    static int[] dailyTemperatures(int[] temps) {
        int n = temps.length;
        int[] ans = new int[n];                    // default 0 = "never" (trap 3)
        Deque<Integer> waiting = new ArrayDeque<>(); // indices, temps strictly decreasing
        for (int j = 0; j < n; j++) {
            while (!waiting.isEmpty() && temps[waiting.peek()] < temps[j]) {
                int i = waiting.pop();
                ans[i] = j - i;
            }
            waiting.push(j);
        }
        return ans;
    }

    public static void main(String[] args) {
        // LC739 canonical
        assert Arrays.equals(
            dailyTemperatures(new int[]{73, 74, 75, 71, 69, 72, 76, 73}),
            new int[]{1, 1, 4, 2, 1, 1, 0, 0});
        // Trap 2 — equal temps don't pop (strictly warmer only)
        assert Arrays.equals(
            dailyTemperatures(new int[]{80, 80, 85}),
            new int[]{2, 1, 0});
        // Monotonic decreasing input — everything waits forever
        assert Arrays.equals(
            dailyTemperatures(new int[]{90, 80, 70}),
            new int[]{0, 0, 0});
        // Monotonic increasing — everyone answered by the very next day
        assert Arrays.equals(
            dailyTemperatures(new int[]{60, 70, 80}),
            new int[]{1, 1, 0});
        // Single element + the O(n) amortized shape on a V (big pop burst)
        assert Arrays.equals(dailyTemperatures(new int[]{50}), new int[]{0});
        assert Arrays.equals(
            dailyTemperatures(new int[]{5, 4, 3, 2, 1, 9}),
            new int[]{5, 4, 3, 2, 1, 0});

        System.out.println("ALL ASSERTS GREEN — monotonic stack (next greater element)");
    }
}

package backtracking;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * #20 — Combination Sum (LC39) — pattern #9 (backtracking) OPENED.
 *
 * TRIGGER: "return ALL the ways" (the list itself, not the count/min). This is
 * #18 Coin Change's twin with the question flipped — same choices, and that flip
 * CHANGES THE TOOL: counting/optimizing collapses states into a DP table; but
 * ENUMERATION's output can be exponential, so no table saves you — you walk the
 * decision tree and prune. Say that contrast unprompted; it's the whole card:
 *   "how many ways" -> DP.  "show me the ways" -> backtracking.
 *
 * THE TEMPLATE (choose -> recurse -> UNCHOOSE):
 *   dfs(start, remaining, path):
 *     remaining == 0  -> record COPY of path
 *     for i in start..n-1:
 *       prune: candidates[i] > remaining (sorted input -> break, not continue)
 *       path.add(c[i]); dfs(i, remaining - c[i], path); path.removeLast()
 *
 * THE THREE TRAPS (each pinned by an assert):
 *  1) ALIASING — record `new ArrayList<>(path)`, never `path` itself: the path
 *     is MUTATED after recording, so every "result" silently becomes the same
 *     (empty) list. The buggy variant is kept below and asserted to produce
 *     garbage — the counter-example style of #17/#18.
 *  2) DUPLICATE COMBINATIONS — recursing with `i` (reuse allowed) but looping
 *     from `start` means combos are generated in NON-DECREASING order, so
 *     [2,3,2] can never appear next to [2,2,3]. Loop from 0 instead and you
 *     enumerate permutations of every combo (asserted: the from-0 variant finds
 *     3! orderings). start-index IS the dedup — no Set hacks.
 *  3) FORGOTTEN UNCHOOSE — remove after the recursive call or the path leaks
 *     into sibling branches. (The remove IS the "transaction rollback" of the
 *     tree walk.)
 *
 * COMPLEXITY HONESTY: output-sensitive — worst case exponential in target/min(c)
 * (candidates {1}, target n => depth n). Sorting + break-prune doesn't change
 * the bound; it kills dead subtrees early. Never quote "O(n)" here.
 *
 * REPO ECHO: enumerate-vs-count is the /insights split — digest COUNTS cheaply
 * in SQL, but "show me the actual duplicate pairs" materializes rows (bounded
 * by caps, Card 13) exactly because enumeration output, not the algorithm, is
 * the cost. And choose/recurse/unchoose = the saga's do/compensate discipline:
 * every path out of a branch restores the state you entered with.
 *
 * Self-verify: javac backtracking/CombinationSum.java && java -ea backtracking.CombinationSum
 */
public class CombinationSum {

    static List<List<Integer>> combinationSum(int[] candidates, int target) {
        int[] c = candidates.clone();
        Arrays.sort(c);                                    // enables break-prune
        List<List<Integer>> out = new ArrayList<>();
        dfs(c, 0, target, new ArrayList<>(), out);
        return out;
    }

    private static void dfs(int[] c, int start, int remaining, List<Integer> path, List<List<Integer>> out) {
        if (remaining == 0) { out.add(new ArrayList<>(path)); return; }   // COPY (trap 1)
        for (int i = start; i < c.length; i++) {
            if (c[i] > remaining) break;                   // sorted -> everything right is bigger
            path.add(c[i]);
            dfs(c, i, remaining - c[i], path, out);        // i, not i+1: reuse allowed
            path.remove(path.size() - 1);                  // UNCHOOSE (trap 3)
        }
    }

    /** Trap-1 counter-example: records the live path (no copy). Kept to assert the bug. */
    static List<List<Integer>> buggyNoCopy(int[] c, int target) {
        List<List<Integer>> out = new ArrayList<>();
        buggyDfs(c, 0, target, new ArrayList<>(), out);
        return out;
    }
    private static void buggyDfs(int[] c, int start, int remaining, List<Integer> path, List<List<Integer>> out) {
        if (remaining == 0) { out.add(path); return; }     // BUG: alias, mutated later
        for (int i = start; i < c.length; i++) {
            if (c[i] > remaining) continue;
            path.add(c[i]);
            buggyDfs(c, i, remaining - c[i], path, out);
            path.remove(path.size() - 1);
        }
    }

    /** Trap-2 counter-example: loops from 0 -> permutations, not combinations. */
    static List<List<Integer>> fromZero(int[] c, int target) {
        List<List<Integer>> out = new ArrayList<>();
        zeroDfs(c, target, new ArrayList<>(), out);
        return out;
    }
    private static void zeroDfs(int[] c, int remaining, List<Integer> path, List<List<Integer>> out) {
        if (remaining == 0) { out.add(new ArrayList<>(path)); return; }
        for (int i = 0; i < c.length; i++) {               // BUG: no start index
            if (c[i] > remaining) continue;
            path.add(c[i]);
            zeroDfs(c, remaining - c[i], path, out);
            path.remove(path.size() - 1);
        }
    }

    public static void main(String[] args) {
        // 1) the LC39 classic: {2,3,6,7} target 7 -> [2,2,3] and [7]
        List<List<Integer>> r = combinationSum(new int[]{2, 3, 6, 7}, 7);
        assert r.size() == 2 : r;
        assert r.contains(Arrays.asList(2, 2, 3)) && r.contains(Arrays.asList(7));

        // 2) agreement with #18's counting DP on a shared case: {1,2,5} target 5 -> 4 ways
        assert combinationSum(new int[]{1, 2, 5}, 5).size() == 4;

        // 3) no solution -> empty list, not null
        assert combinationSum(new int[]{3, 5}, 2).isEmpty();

        // 4) TRAP 1 asserted: the no-copy variant returns the right COUNT of slots,
        //    but every recorded list has been mutated back to empty.
        List<List<Integer>> bug = buggyNoCopy(new int[]{2, 3, 6, 7}, 7);
        assert bug.size() == 2;
        assert bug.get(0).isEmpty() && bug.get(1).isEmpty() : "aliased paths drained by unchoose";

        // 5) TRAP 2 asserted: from-0 enumerates orderings — {2,3} target 5 gives
        //    [2,3] and [3,2]; the start-index version gives exactly one.
        assert fromZero(new int[]{2, 3}, 5).size() == 2;
        assert combinationSum(new int[]{2, 3}, 5).size() == 1;
        //    and 1+2+2 vs 2+1+2 vs 2+2+1: 3 permutations of one combination
        assert fromZero(new int[]{1, 2}, 5).size() == 8 : "permutation explosion";
        assert combinationSum(new int[]{1, 2}, 5).size() == 3; // 11111, 1112, 122

        // 6) output-sensitivity sanity: candidates {1}, target 30 -> exactly one combo,
        //    depth 30 (the exponential bound is about OUTPUT, not depth here).
        assert combinationSum(new int[]{1}, 30).size() == 1;

        System.out.println("CombinationSum: ALL GREEN");
    }
}

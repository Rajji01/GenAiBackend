package dp;

import java.util.Arrays;

/**
 * #18 — Coin Change (LC322) + Coin Change II (LC518 count-ways) — pattern #10 (DP) OPENED.
 *
 * TRIGGER: "minimum/maximum/number-of-ways to reach a target by combining choices,
 * where choices can be REUSED and greedy has no exchange argument." The giveaway
 * that it's DP and not greedy: a locally-best coin can strand you (asserted below:
 * coins {1,15,25}, amount 30 — greedy takes 25 then five 1s = 6 coins; optimal is
 * 15+15 = 2). US-denomination intuition is a TRAP — greedy works there only because
 * that coin system happens to be "canonical".
 *
 * THE TEMPLATE (unbounded knapsack shape):
 *   dp[a] = min coins to make amount a.
 *   dp[0] = 0; everything else starts at a SENTINEL meaning "unreachable".
 *   dp[a] = 1 + min over coins c<=a of dp[a-c]   (only from REACHABLE states!)
 *
 * SENTINEL TRAP (pinned): Integer.MAX_VALUE overflows to negative on +1, silently
 * winning every min(). Use amount+1 (an impossible count — you can't need more
 * coins than `amount` of value>=1) and translate to -1 once at the end. The repo's
 * "-1, not 0, not a gap" degrade-semantics rule (walk 55) wearing DSA clothes:
 * unreachable must stay DISTINCT from cheap.
 *
 * LC518 (count WAYS) — same table, two differences that interviews probe:
 *   (1) dp[0]=1 (one way to make 0: take nothing — the {0:1} seed of #16 again);
 *   (2) LOOP ORDER IS THE SEMANTICS: coins outer = combinations (each coin decided
 *       once, no reordering); amount outer = permutations (sequences counted
 *       separately). Asserted: {1,2,5}/5 has 4 combinations but 9 permutations.
 *   (3) ways counts explode — long, not int (#16's overflow lesson, pre-applied).
 *
 * COMPLEXITY: O(amount × coins) time, O(amount) space. Say the state-space view
 * unprompted: this is BFS on the "amounts" graph where coins are edges — DP is
 * the memoized form; levels of that BFS = coin count (ties #14's BFS-as-clock).
 *
 * REPO ECHOES: retry budgets are a min-cost-to-terminal shape (attempts = coins);
 * the semantic-cache threshold sweep = evaluating a 1-D table of states. And the
 * sentinel discipline is exactly /stats returning null-not-fake-0.0 on empty.
 *
 * Self-verify: javac dp/CoinChange.java && java -ea dp.CoinChange
 */
public class CoinChange {

    /** LC322: fewest coins to make `amount`, -1 if impossible. */
    static int coinChange(int[] coins, int amount) {
        int SENTINEL = amount + 1;                    // impossible count, overflow-safe
        int[] dp = new int[amount + 1];
        Arrays.fill(dp, SENTINEL);
        dp[0] = 0;
        for (int a = 1; a <= amount; a++) {
            for (int c : coins) {
                if (c <= a && dp[a - c] != SENTINEL) { // only extend REACHABLE states
                    dp[a] = Math.min(dp[a], dp[a - c] + 1);
                }
            }
        }
        return dp[amount] == SENTINEL ? -1 : dp[amount];
    }

    /** LC518: number of COMBINATIONS summing to amount (coins outer!). */
    static long countCombinations(int[] coins, int amount) {
        long[] dp = new long[amount + 1];
        dp[0] = 1;                                    // one way to make zero: take nothing
        for (int c : coins) {                         // coin decided once -> no reordering
            for (int a = c; a <= amount; a++) dp[a] += dp[a - c];
        }
        return dp[amount];
    }

    /** The permutations variant (amount outer) — kept to assert the loop-order beat. */
    static long countPermutations(int[] coins, int amount) {
        long[] dp = new long[amount + 1];
        dp[0] = 1;
        for (int a = 1; a <= amount; a++) {
            for (int c : coins) if (c <= a) dp[a] += dp[a - c];
        }
        return dp[amount];
    }

    /** Greedy (largest coin first) — kept as the counter-example, NOT a solution. */
    static int greedy(int[] coins, int amount) {
        int[] sorted = coins.clone();
        Arrays.sort(sorted);
        int count = 0;
        for (int i = sorted.length - 1; i >= 0 && amount > 0; i--) {
            count += amount / sorted[i];
            amount %= sorted[i];
        }
        return amount == 0 ? count : -1;
    }

    public static void main(String[] args) {
        // 1) basics
        assert coinChange(new int[]{1, 2, 5}, 11) == 3;   // 5+5+1
        assert coinChange(new int[]{2}, 3) == -1;          // unreachable -> -1, not junk
        assert coinChange(new int[]{1}, 0) == 0;           // zero needs zero coins

        // 2) THE greedy-fails case: locally-best 25 strands you.
        int[] c = {1, 15, 25};
        assert greedy(c, 30) == 6 : "greedy must take 25 + five 1s (that's the trap)";
        assert coinChange(c, 30) == 2 : "DP finds 15+15";

        // 3) classic non-canonical system: {1,3,4} amount 6 -> 3+3, greedy gives 4+1+1.
        assert coinChange(new int[]{1, 3, 4}, 6) == 2;
        assert greedy(new int[]{1, 3, 4}, 6) == 3;

        // 4) LC518 loop-order semantics: {1,2,5} amount 5
        //    combinations: {5},{2,2,1},{2,1,1,1},{1x5} = 4; permutations = 9.
        assert countCombinations(new int[]{1, 2, 5}, 5) == 4;
        assert countPermutations(new int[]{1, 2, 5}, 5) == 9;

        // 5) ways explode -> long: {1,2} at 500 is huge but exact in long (Fib-like).
        long ways = countPermutations(new int[]{1, 2}, 80);
        assert ways == 37889062373143906L : "fib(81) — int would have overflowed long ago";

        // 6) scale: amount 100k, awkward coins — O(amount*coins), sentinel never leaks.
        assert coinChange(new int[]{7, 11, 13}, 100_000) > 0;
        assert coinChange(new int[]{7, 14, 21}, 100_001) == -1; // all multiples of 7; 100001 % 7 != 0

        System.out.println("CoinChange: ALL GREEN");
    }
}

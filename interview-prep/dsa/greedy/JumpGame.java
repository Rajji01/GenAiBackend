package greedy;

/**
 * #21 — Jump Game (LC55) + Jump Game II (LC45) — pattern #12 (greedy) OPENED.
 * With this, ALL 12 patterns on the roadmap have at least one run-verified entry.
 *
 * TRIGGER: "can you reach / minimum steps to reach, where each position buys you
 * a RANGE of next positions." Ranges are the tell: when a choice's benefit is an
 * INTERVAL (not a value you must hit exactly), the best interval swallows the
 * others and greedy gets an exchange argument.
 *
 * THE CONTRAST THAT MAKES THIS A CARD (say it with #18 on the table):
 * Coin Change {1,15,25}/30 broke greedy because taking 25 can STRAND you — a
 * big coin changes what's reachable later in a non-monotone way. Here, jumping
 * from a position with more fuel NEVER hurts: any square reachable after a
 * shorter jump is also reachable after extending reach (reachability is
 * monotone in `farthest`). That monotonicity IS the exchange argument — always
 * demand one before trusting greedy; "it passed the sample" is not an argument.
 *
 * LC55 (can reach): one pass, track `farthest = max(farthest, i + nums[i])`;
 * if i > farthest before the end, a zero-wall stranded you -> false.
 *
 * LC45 (min jumps): implicit BFS — `curEnd` closes the current level (all
 * positions reachable in j jumps), `farthest` builds the next; crossing curEnd
 * = one more jump. This is #14's BFS-as-clock WITHOUT the queue: levels are
 * contiguous index ranges, so two integers replace the whole frontier.
 *
 * TRAPS (each pinned by an assert):
 *  1) single element = already there: true / 0 jumps (the i < n-1 loop bound in
 *     LC45 — counting a jump "off the end" is the classic +1 bug).
 *  2) a ZERO you must land past vs a zero you can clear: [3,2,1,0,4] false,
 *     [2,0,0] true — the check is i > farthest, not nums[i] == 0.
 *  3) LC45 greedy picks the farthest-REACHING next window, not the largest
 *     nums[i]: [2,3,1,1,4] -> 2 jumps via index1(3), though index0's value 2
 *     tempts a 0->2 step whose reach (3) is worse than 1's (4). Asserted.
 *  4) do NOT update the level boundary mid-scan (curEnd = farthest only AT
 *     curEnd) — updating early merges two BFS levels and undercounts jumps.
 *
 * COMPLEXITY: both O(n)/O(1). The DP you're beating: LC45 as O(n^2) min-table
 * (or Dijkstra on a DAG) — name it, then explain why the structure lets you
 * drop it (contiguous reachability ranges).
 *
 * REPO ECHOES: retry-with-backoff budgeting is greedy-with-an-exchange-argument
 * (spending an attempt earlier never shrinks later options — the whitelist
 * guarantees failures are stateless); the walk-16 lease's "greedy claim, crash
 * frees by TTL" works for the same monotone-reachability reason. And "demand
 * the exchange argument" = the §3-7 instinct applied to algorithms: justify the
 * cheap tool before reaching for the heavy one.
 *
 * Self-verify: javac greedy/JumpGame.java && java -ea greedy.JumpGame
 */
public class JumpGame {

    /** LC55 — can index 0 reach the last index? */
    static boolean canJump(int[] nums) {
        int farthest = 0;
        for (int i = 0; i < nums.length; i++) {
            if (i > farthest) return false;        // stranded before a zero-wall
            farthest = Math.max(farthest, i + nums[i]);
            if (farthest >= nums.length - 1) return true; // early exit
        }
        return true;                               // n == 1 falls through here too
    }

    /** LC45 — minimum jumps (input guaranteed reachable). Implicit BFS levels. */
    static int minJumps(int[] nums) {
        int jumps = 0, curEnd = 0, farthest = 0;
        for (int i = 0; i < nums.length - 1; i++) { // never "jump off the end"
            farthest = Math.max(farthest, i + nums[i]);
            if (i == curEnd) {                     // level closes HERE, not mid-scan
                jumps++;
                curEnd = farthest;
            }
        }
        return jumps;
    }

    public static void main(String[] args) {
        // 1) classics
        assert canJump(new int[]{2, 3, 1, 1, 4});
        assert !canJump(new int[]{3, 2, 1, 0, 4}) : "every path lands ON the 0";

        // 2) single element: already there (trap 1)
        assert canJump(new int[]{0});
        assert minJumps(new int[]{0}) == 0;

        // 3) zeros you can CLEAR vs zeros that strand (trap 2)
        assert canJump(new int[]{2, 0, 0});
        assert canJump(new int[]{1, 1, 0, 1}) == false : "must LAND on the 0 at i=2";

        // 4) LC45: farthest-REACH beats biggest-value (trap 3)
        assert minJumps(new int[]{2, 3, 1, 1, 4}) == 2;   // 0 -> 1 -> 4
        //    and a case where index0's bigger value IS still only worth one level:
        assert minJumps(new int[]{3, 1, 1, 1, 1}) == 2;   // 0 -> (1|2|3) -> 4

        // 5) all-ones chain: each jump advances one = n-1 jumps (level per index)
        int n = 100_000;
        int[] ones = new int[n];
        java.util.Arrays.fill(ones, 1);
        assert minJumps(ones) == n - 1;
        assert canJump(ones);

        // 6) one giant first hop: 1 jump regardless of what follows
        int[] giant = new int[n];
        giant[0] = n;                               // zeros after it don't matter
        assert canJump(giant) && minJumps(giant) == 1;

        // 7) the level-boundary bug (trap 4) would report 1 here; correct is 2:
        assert minJumps(new int[]{1, 2, 2}) == 2;   // 0 -> 1 -> 2/3... level math

        System.out.println("JumpGame: ALL GREEN");
    }
}

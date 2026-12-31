import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.Map;
import java.util.PriorityQueue;

/**
 * LC621 Task Scheduler — n-cooldown between same tasks, minimize total ticks.
 *
 * TWO solutions that must agree (the discipline from #25: luck is not an argument,
 * cross-check the clever formula against the honest simulation):
 *
 * 1) The FORMULA (O(n)): the answer is bottlenecked by the most frequent task.
 *    Lay out maxFreq "frames" of width (n+1): A _ _ | A _ _ | A
 *    → (maxFreq - 1) * (n + 1) + (#tasks tied at maxFreq)
 *    BUT: if there are enough distinct tasks to fill every idle slot, the answer
 *    is just tasks.length — hence max(formula, tasks.length). Forgetting the max
 *    is THE classic wrong answer (dense inputs need no idles at all).
 *
 * 2) The SIMULATION (O(T log 26)): max-heap by remaining count + a cooldown queue
 *    of (task, readyAt). Each tick: re-arm anything whose cooldown expired, run
 *    the highest-count task (greedy: the future is constrained by the heaviest
 *    hitter — spend it while you can), park it until tick + n + 1.
 *
 * Repo bridge: the cooldown queue IS a rate limiter per task type — "readyAt"
 * is the token-bucket refill instant (narration token_bucket.py / Redis Lua
 * bucket); the greedy "heaviest first" is the same exchange argument as the
 * min-heap eviction in #11.
 */
public class TaskScheduler {

    static int byFormula(char[] tasks, int n) {
        int[] freq = new int[26];
        for (char t : tasks) freq[t - 'A']++;
        int maxFreq = 0, tiedAtMax = 0;
        for (int f : freq) {
            if (f > maxFreq) { maxFreq = f; tiedAtMax = 1; }
            else if (f == maxFreq && f > 0) tiedAtMax++;
        }
        int framed = (maxFreq - 1) * (n + 1) + tiedAtMax;
        return Math.max(framed, tasks.length); // dense case: no idle ever needed
    }

    /** cooldown entry: [taskCountRemaining, readyAtTick] */
    static int bySimulation(char[] tasks, int n) {
        int[] freq = new int[26];
        for (char t : tasks) freq[t - 'A']++;
        PriorityQueue<Integer> ready = new PriorityQueue<>((a, b) -> b - a);
        for (int f : freq) if (f > 0) ready.add(f);
        Deque<int[]> cooling = new ArrayDeque<>(); // FIFO: parked in tick order
        int tick = 0;
        while (!ready.isEmpty() || !cooling.isEmpty()) {
            tick++;
            if (!cooling.isEmpty() && cooling.peekFirst()[1] <= tick) {
                ready.add(cooling.pollFirst()[0]); // cooldown over → re-armed
            }
            if (ready.isEmpty()) continue; // forced idle tick
            int count = ready.poll();
            if (count > 1) cooling.addLast(new int[]{count - 1, tick + n + 1});
        }
        return tick;
    }

    public static void main(String[] args) {
        // canonical: A A A B B B, n=2 → A B _ A B _ A B = 8
        char[] t1 = "AAABBB".toCharArray();
        assert byFormula(t1, 2) == 8 : "formula canonical";
        assert bySimulation(t1, 2) == 8 : "sim canonical";

        // THE trap: dense input — formula without max() would say 6, answer is 12
        char[] t2 = "AAABBBCCCDDDEEEFFFGGGHHH".toCharArray(); // 8 tasks × 3, n=2
        assert byFormula(t2, 2) == 24 : "dense: no idles, answer = length";
        assert bySimulation(t2, 2) == 24 : "sim dense";

        // ties at maxFreq occupy the last frame together: AAABBB n=0 → 6
        assert byFormula("AAABBB".toCharArray(), 0) == 6;
        assert bySimulation("AAABBB".toCharArray(), 0) == 6;

        // single task type: A×4, n=3 → A _ _ _ A _ _ _ A _ _ _ A = 13
        assert byFormula("AAAA".toCharArray(), 3) == 13;
        assert bySimulation("AAAA".toCharArray(), 3) == 13;

        // cross-check on a messy mix (formula vs honest simulation must agree)
        char[] t3 = "AAABBCCCCDDEFG".toCharArray();
        assert byFormula(t3, 2) == bySimulation(t3, 2) : "formula==sim on messy input";

        // n=0 is always just length (no constraint)
        assert byFormula(t3, 0) == t3.length && bySimulation(t3, 0) == t3.length;

        // scale: 10k tasks, heavy skew — closed form: maxFreq=5000, n=4
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 5000; i++) sb.append('A');
        for (int i = 0; i < 5000; i++) sb.append((char) ('B' + (i % 20)));
        char[] big = sb.toString().toCharArray();
        // (5000-1)*(4+1)+1 = 24996 vs length 10000 → 24996 (A dominates even here)
        assert byFormula(big, 4) == 24996;
        assert bySimulation(big, 4) == 24996 : "sim agrees at scale";

        System.out.println("TaskScheduler: ALL GREEN");
    }
}

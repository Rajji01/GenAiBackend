// #25 — Non-overlapping Intervals (LC435) + the activity-selection core (DSA walk 135)
//
// THE QUESTION BEHIND THE QUESTION: "remove the minimum number of
// intervals so the rest don't overlap" is the same problem as "keep the
// MAXIMUM number of mutually compatible intervals" (answer = n − kept).
// That flipped form is classic ACTIVITY SELECTION — the one greedy
// problem where the exchange argument is textbook-clean, which is why
// interviewers use it to check whether you DEMAND the argument (#21's
// discipline) or just sort by something and hope.
//
// THE GREEDY + ITS EXCHANGE ARGUMENT (say this unprompted):
//   Sort by END time. Always keep the interval that ends earliest among
//   the compatible ones. WHY it's safe: suppose an optimal solution
//   keeps interval X instead of the earliest-ending E. Since E ends
//   no later than X, swapping X → E can never block a later interval
//   that X's solution admitted (anything starting ≥ end(X) also starts
//   ≥ end(E)). So the swap keeps the solution feasible and the same
//   size — greedy's choice is never worse. That's the exchange
//   argument: any optimal answer can be rewritten, one swap at a time,
//   into greedy's answer.
//
// THE TRAP (kept + asserted below): sorting by START and keeping
// greedily is WRONG — one giant early-starting interval ([1,100])
// blocks everything after it. Sort-by-start needs the extra "drop the
// one that ends later on conflict" repair to become correct; sort-by-
// end needs no repair, the order IS the strategy.
//
// TOUCHING ≠ OVERLAPPING: [1,2] and [2,3] are compatible (LC435's
// contract). The comparison is start < lastEnd, strictly.
//
// REPO ECHO: seat-hold windows (ticketing) are intervals over time;
// the booking question "how many holds can coexist on one seat" is
// Meeting Rooms (#6's pair), and "which holds must be rejected to keep
// the calendar conflict-free" is THIS problem. The scheduler-lease
// design (walk 16) dodges the whole class by construction: one lease
// per name means overlaps are refused at insert time, so no one ever
// has to compute a minimal eviction set at 3am.
//
// Run: javac NonOverlappingIntervals.java && java -ea NonOverlappingIntervals

import java.util.Arrays;
import java.util.Comparator;

public class NonOverlappingIntervals {

    /** LC435 — minimum removals so no two intervals overlap. O(n log n). */
    static int eraseOverlapIntervals(int[][] intervals) {
        if (intervals.length == 0) return 0;
        // Sort by END — the whole strategy lives in this comparator.
        Arrays.sort(intervals, Comparator.comparingInt(iv -> iv[1]));
        int kept = 1;
        int lastEnd = intervals[0][1];
        for (int i = 1; i < intervals.length; i++) {
            if (intervals[i][0] >= lastEnd) {   // touching is fine: >= not >
                kept++;
                lastEnd = intervals[i][1];
            }
            // else: overlap — this interval is "removed". We never update
            // lastEnd to a LATER end: keeping the earliest end open is
            // exactly what the exchange argument licenses.
        }
        return intervals.length - kept;
    }

    /** The WRONG greedy, kept as the counter-example (#18/#21 house rule:
     *  assert that the tempting strategy FAILS, don't just claim it). */
    static int eraseSortByStart(int[][] intervals) {
        if (intervals.length == 0) return 0;
        int[][] a = Arrays.copyOf(intervals, intervals.length);
        Arrays.sort(a, Comparator.comparingInt(iv -> iv[0]));
        int kept = 1, lastEnd = a[0][1];
        for (int i = 1; i < a.length; i++) {
            if (a[i][0] >= lastEnd) { kept++; lastEnd = a[i][1]; }
        }
        return a.length - kept;
    }

    public static void main(String[] args) {
        // LC examples.
        assert eraseOverlapIntervals(new int[][]{{1,2},{2,3},{3,4},{1,3}}) == 1;
        assert eraseOverlapIntervals(new int[][]{{1,2},{1,2},{1,2}}) == 2;
        assert eraseOverlapIntervals(new int[][]{{1,2},{2,3}}) == 0; // touching ≠ overlap

        // THE KILL CASE for sort-by-start: [1,100] starts first, blocks
        // three compatible intervals. Correct answer: remove 1 (the giant).
        int[][] giant = {{1,100},{2,3},{4,5},{6,7}};
        assert eraseOverlapIntervals(giant) == 1;
        assert eraseSortByStart(giant) == 3;   // keeps the giant, evicts the rest
        // Luck is not an argument (#21): sort-by-start AGREES on the easy
        // case above — a strategy being right somewhere proves nothing.
        assert eraseSortByStart(new int[][]{{1,2},{2,3}}) == 0;

        // Nested intervals: the shorter one wins (earliest end kept).
        assert eraseOverlapIntervals(new int[][]{{1,10},{2,3},{4,5},{6,7},{8,9}}) == 1;

        // All mutually overlapping ⇒ keep exactly one.
        assert eraseOverlapIntervals(new int[][]{{1,5},{2,6},{3,7},{4,8}}) == 3;

        // Scale: 200k alternating compatible intervals — O(n log n) or bust,
        // and the closed form is known: evens [0,2],[2,4],... never overlap.
        int n = 200_000;
        int[][] big = new int[n][2];
        for (int i = 0; i < n; i++) big[i] = new int[]{2 * i, 2 * i + 2};
        assert eraseOverlapIntervals(big) == 0;
        // Now duplicate every interval once: each pair collides ⇒ n removals.
        int[][] doubled = new int[2 * n][2];
        for (int i = 0; i < n; i++) {
            doubled[2 * i] = new int[]{2 * i, 2 * i + 2};
            doubled[2 * i + 1] = new int[]{2 * i, 2 * i + 2};
        }
        assert eraseOverlapIntervals(doubled) == n;

        System.out.println("NonOverlappingIntervals: ALL GREEN");
    }
}

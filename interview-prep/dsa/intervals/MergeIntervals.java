/**
 * #6 — Merge Intervals (LC56) + Meeting Rooms II (LC253) — pattern #11 (intervals) opened.
 *
 * TRIGGER: "overlapping ranges" / "how many simultaneous" / "free slots" ⇒ SORT BY START,
 * then one linear walk. Almost every intervals problem is: sort, then either MERGE as you
 * walk (union of ranges) or COUNT concurrent opens (sweep over start/end events).
 *
 * The two shapes in this file:
 *   merge()    — union of ranges:   sort by start; overlap iff next.start <= curEnd;
 *                extend curEnd with MAX (contained-interval trap), else emit + restart.
 *   minRooms() — peak concurrency:  sort starts[] and ends[] separately; two pointers;
 *                a meeting starting AT an end time reuses the room (end <= start → free first).
 *
 * Complexity: both O(n log n) sort-dominated, O(n) extra.
 *
 * GOTCHAS the asserts pin:
 *   1. Input is NOT sorted — forgetting the sort passes the sample, fails hidden cases.
 *   2. Touching intervals [1,4],[4,5] DO merge (<=, not <) — ask the interviewer, default inclusive.
 *   3. Contained interval [1,10],[2,3] — curEnd = max(curEnd, e), never just e (classic wrong answer 3→10 shrink).
 *   4. Rooms tie-break: meeting ending at t frees its room BEFORE one starting at t needs it
 *      (ends[j] <= starts[i] → j++), else [5,10],[10,15] wrongly needs 2 rooms.
 *
 * REPO ECHOES: inventory seat-hold windows — "do two holds on this seat overlap?" is merge()'s
 * overlap predicate; Meeting Rooms II IS "peak concurrent in-flight" — the number the load-shed
 * cap (H4's 8, booking's 16) is sized against; sweep expiry batching groups adjacent windows.
 */
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class MergeIntervals {

    static int[][] merge(int[][] intervals) {
        if (intervals.length <= 1) return intervals;
        Arrays.sort(intervals, (a, b) -> Integer.compare(a[0], b[0])); // gotcha 1
        List<int[]> out = new ArrayList<>();
        int curStart = intervals[0][0], curEnd = intervals[0][1];
        for (int i = 1; i < intervals.length; i++) {
            int s = intervals[i][0], e = intervals[i][1];
            if (s <= curEnd) {                     // gotcha 2: touching merges
                curEnd = Math.max(curEnd, e);      // gotcha 3: contained interval
            } else {
                out.add(new int[]{curStart, curEnd});
                curStart = s; curEnd = e;
            }
        }
        out.add(new int[]{curStart, curEnd});
        return out.toArray(new int[0][]);
    }

    static int minRooms(int[][] meetings) {
        int n = meetings.length;
        int[] starts = new int[n], ends = new int[n];
        for (int i = 0; i < n; i++) { starts[i] = meetings[i][0]; ends[i] = meetings[i][1]; }
        Arrays.sort(starts); Arrays.sort(ends);
        int rooms = 0, peak = 0, j = 0;
        for (int i = 0; i < n; i++) {
            while (j < n && ends[j] <= starts[i]) { rooms--; j++; } // gotcha 4: free first on tie
            rooms++;
            peak = Math.max(peak, rooms);
        }
        return peak;
    }

    private static String show(int[][] a) {
        StringBuilder sb = new StringBuilder();
        for (int[] x : a) sb.append(Arrays.toString(x));
        return sb.toString();
    }

    public static void main(String[] args) {
        // merge: LC56 classic, deliberately UNSORTED input (gotcha 1)
        assert show(merge(new int[][]{{8, 10}, {1, 3}, {15, 18}, {2, 6}}))
                .equals("[1, 6][8, 10][15, 18]") : "classic merge failed";
        // touching intervals merge (gotcha 2)
        assert show(merge(new int[][]{{1, 4}, {4, 5}})).equals("[1, 5]") : "touching must merge";
        // contained interval must not shrink the end (gotcha 3)
        assert show(merge(new int[][]{{1, 10}, {2, 3}, {4, 5}})).equals("[1, 10]") : "contained shrank the end";
        // no overlap at all
        assert show(merge(new int[][]{{1, 2}, {3, 4}})).equals("[1, 2][3, 4]") : "disjoint must stay split";

        // rooms: LC253 classic
        assert minRooms(new int[][]{{0, 30}, {5, 10}, {15, 20}}) == 2 : "classic rooms failed";
        // back-to-back reuses the room (gotcha 4)
        assert minRooms(new int[][]{{5, 10}, {10, 15}}) == 1 : "end==start must reuse";
        // all overlapping at one instant
        assert minRooms(new int[][]{{1, 9}, {2, 8}, {3, 7}, {4, 6}}) == 4 : "full overlap peak";
        // peak passes then falls — answer is the PEAK, not the final count
        assert minRooms(new int[][]{{0, 5}, {1, 2}, {1, 2}, {6, 7}}) == 3 : "peak, not final";

        System.out.println("MergeIntervals + MeetingRoomsII: ALL ASSERTS GREEN");
    }
}

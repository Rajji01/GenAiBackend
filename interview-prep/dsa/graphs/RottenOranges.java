import java.util.ArrayDeque;

/**
 * DSA #14 — Rotting Oranges (LC994): MULTI-SOURCE BFS + level counting.
 * (§3-14 walk 73 — pattern #7 graphs, third entry: BFS as a CLOCK.)
 *
 * THE TRIGGER: "spreads simultaneously from MANY starting points, how many
 * steps until done?" — infection, fire, signal propagation, nearest-facility
 * (01-Matrix LC542 is this same template with distances instead of minutes).
 * The move: seed the queue with ALL sources at minute 0, then BFS — the
 * frontier IS the clock tick. Running one BFS per source and taking mins is
 * O(sources × V); multi-source is one O(V) pass.
 *
 * TRAPS pinned by asserts below:
 *   1. The answer is LEVELS, not "times a node was dequeued". Track minutes
 *      by processing the queue level-by-level (size snapshot), or by storing
 *      the minute with each cell. Off-by-one: the last level may rot nothing
 *      new — count a minute only when something ROTS.
 *   2. The isolated-fresh case: a fresh orange no rotten can reach => -1.
 *      Detect by counting fresh up front and checking the remainder, never
 *      by re-scanning the grid per minute (O(V) per tick = O(V^2)).
 *   3. Zero fresh oranges at start => 0 minutes, even with zero rotten too.
 *      (The "nothing to do" edge beats any traversal logic.)
 *   4. Mark (rot) ON ENQUEUE — same as Number of Islands: dequeue-time
 *      marking lets a cell be enqueued by two neighbors in the same level.
 *
 * Complexity: O(V) time, O(V) queue worst case. In-place rot marking is fine
 * here ONLY because the mutation is the answer's own semantics (the grid IS
 * the infection state) — contrast with Islands, where eating the caller's
 * grid was the trap. Know WHY the same move flips between trap and tool:
 * ownership of the mutation's meaning.
 *
 * REPO ECHOES (say unprompted):
 *   - The sweep cascade is a one-source version (stale rows "infect" their
 *     next state per tick); multi-source = N replicas' sweeps racing — which
 *     is why the lease makes it ONE source per tick.
 *   - "Minutes until fully rotten" = the queue-depth drill's drain question
 *     in graph clothing: frontier size × tick = throughput.
 */
public class RottenOranges {

    static int orangesRotting(int[][] grid) {
        int rows = grid.length, cols = grid[0].length;
        ArrayDeque<int[]> queue = new ArrayDeque<>();
        int fresh = 0;
        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                if (grid[r][c] == 2) queue.add(new int[]{r, c});      // all sources, minute 0
                else if (grid[r][c] == 1) fresh++;
            }
        }
        if (fresh == 0) return 0;  // TRAP 3: nothing to rot — 0 even if no rotten exist

        int[][] dirs = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
        int minutes = 0;
        while (!queue.isEmpty() && fresh > 0) {
            int levelSize = queue.size();      // TRAP 1: snapshot = one clock tick
            boolean rottedSomething = false;
            for (int i = 0; i < levelSize; i++) {
                int[] cell = queue.poll();
                for (int[] d : dirs) {
                    int nr = cell[0] + d[0], nc = cell[1] + d[1];
                    if (nr < 0 || nr >= rows || nc < 0 || nc >= cols) continue;
                    if (grid[nr][nc] != 1) continue;
                    grid[nr][nc] = 2;          // TRAP 4: rot ON enqueue
                    fresh--;
                    rottedSomething = true;
                    queue.add(new int[]{nr, nc});
                }
            }
            if (rottedSomething) minutes++;
        }
        return fresh == 0 ? minutes : -1;      // TRAP 2: unreachable fresh => -1
    }

    public static void main(String[] args) {
        // LC994 canonical: 4 minutes.
        assert orangesRotting(new int[][]{{2, 1, 1}, {1, 1, 0}, {0, 1, 1}}) == 4;

        // TRAP 2: fresh orange walled off by 0s => -1.
        assert orangesRotting(new int[][]{{2, 1, 1}, {0, 1, 1}, {1, 0, 1}}) == -1;

        // TRAP 3: no fresh at all => 0 (even this all-empty grid).
        assert orangesRotting(new int[][]{{0, 2}}) == 0;
        assert orangesRotting(new int[][]{{0, 0}}) == 0;

        // MULTI-SOURCE is the point: two rotten at opposite corners of a
        // 1×5 row of fresh — single-source thinking says 4, simultaneous
        // spread says 2 (they meet in the middle).
        assert orangesRotting(new int[][]{{2, 1, 1, 1, 2}}) == 2 : "sources spread SIMULTANEOUSLY";

        // TRAP 1 off-by-one: a lone rotten orange, nothing fresh adjacent
        // ever... single fresh next to rotten = exactly 1 minute, not 2
        // (the last level rots nothing new and must not count).
        assert orangesRotting(new int[][]{{2, 1}}) == 1;

        // Scale + worst case: 200×200 all fresh, one rotten corner —
        // spreads fine, minutes = (199+199) = Manhattan distance of the
        // far corner (BFS level = Manhattan distance on an open grid).
        int n = 200;
        int[][] big = new int[n][n];
        for (int[] row : big) java.util.Arrays.fill(row, 1);
        big[0][0] = 2;
        assert orangesRotting(big) == 2 * (n - 1) : "levels = Manhattan distance on open grid";

        System.out.println("RottenOranges: ALL GREEN");
    }
}

/**
 * DSA #12 — Graph flood-fill (§3-14 walk 62, 2026-11-21). Pattern #7 opened.
 *
 * LC200 Number of Islands — THE entry point to grid-graphs:
 *
 *   "count connected components in a grid" ⇒ scan every cell; when you
 *   hit an unvisited '1', that's a NEW component — flood-fill it (BFS or
 *   DFS) so its cells never start another count.
 *
 * Both traversals, the trade to recite:
 *  A) DFS (recursive) — 5 lines, but recursion depth = island size:
 *     a 300x300 all-land grid is ~90k frames → StackOverflow in real
 *     JVMs. Say it unprompted; interviewers plant the giant-island case.
 *  B) BFS (queue) — iterative, bounded memory by the FRONTIER, and the
 *     base of every shortest-path variant (rotten oranges, word ladder).
 *
 * THE TRAPS (asserted below):
 *  1. MARK WHEN ENQUEUED, not when dequeued — mark-on-dequeue lets the
 *     same cell enter the queue from two neighbors (duplicate work, and
 *     on big grids an exploding queue).
 *  2. Mutating the input ('1'->'0') as the visited-set: cheapest, but
 *     SAY you're destroying the caller's grid — prod code takes a
 *     boolean[][] or asks permission.
 *  3. Diagonals don't connect (4-dir unless the problem says 8).
 *
 * Repo bridge: flood-fill is "blast radius" made literal — from this
 * seed, what's reachable? The dispute/state graphs avoid needing it by
 * construction (named transitions = no cycles to discover), and the
 * consistent-hash ring's "which keys move" question is the same
 * reachability instinct on a different structure.
 *
 * Run: javac NumberOfIslands.java && java -ea NumberOfIslands
 */
import java.util.ArrayDeque;
import java.util.Deque;

public final class NumberOfIslands {

    /** B) BFS count — the production-shaped version (no recursion limits). */
    static int numIslands(char[][] grid) {
        int rows = grid.length, cols = grid[0].length, count = 0;
        boolean[][] seen = new boolean[rows][cols];   // trap 2: don't eat the input
        int[][] dirs = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};  // trap 3: 4-dir
        Deque<int[]> queue = new ArrayDeque<>();

        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                if (grid[r][c] != '1' || seen[r][c]) continue;
                count++;                                // a new component
                seen[r][c] = true;                      // trap 1: mark when ENQUEUED
                queue.push(new int[]{r, c});
                while (!queue.isEmpty()) {
                    int[] cell = queue.poll();
                    for (int[] d : dirs) {
                        int nr = cell[0] + d[0], nc = cell[1] + d[1];
                        if (nr < 0 || nr >= rows || nc < 0 || nc >= cols) continue;
                        if (grid[nr][nc] != '1' || seen[nr][nc]) continue;
                        seen[nr][nc] = true;            // enqueue-time marking
                        queue.push(new int[]{nr, nc});
                    }
                }
            }
        }
        return count;
    }

    private static char[][] grid(String... rows) {
        char[][] g = new char[rows.length][];
        for (int i = 0; i < rows.length; i++) g[i] = rows[i].toCharArray();
        return g;
    }

    public static void main(String[] args) {
        // LC200 canonical pair
        assert numIslands(grid("11110", "11010", "11000", "00000")) == 1;
        assert numIslands(grid("11000", "11000", "00100", "00011")) == 3;
        // All water / all land
        assert numIslands(grid("000", "000")) == 0;
        assert numIslands(grid("111", "111")) == 1;
        // Trap 3: diagonals do NOT connect — this is 4 islands, not 1.
        assert numIslands(grid("10", "01")) == 2;
        assert numIslands(grid("101", "010", "101")) == 5;
        // Input not destroyed (trap 2): count twice, same answer.
        char[][] g = grid("11000", "11000", "00100", "00011");
        assert numIslands(g) == 3 && numIslands(g) == 3;
        // The giant island DFS would choke on: 200x200 all land, BFS fine.
        char[][] big = new char[200][200];
        for (char[] row : big) java.util.Arrays.fill(row, '1');
        assert numIslands(big) == 1;

        System.out.println("ALL ASSERTS GREEN — flood-fill BFS (mark-on-enqueue, 4-dir, input intact)");
    }
}

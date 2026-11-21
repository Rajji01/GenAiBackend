import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * DSA #13 — Course Schedule I + II (LC207 / LC210): TOPOLOGICAL SORT via Kahn's BFS.
 * (§3-14 walk 68 — pattern #7 graphs, second entry: dependency ordering.)
 *
 * THE TRIGGER: "can these tasks be ordered so every prerequisite comes first?" /
 * "detect a cycle in a DIRECTED graph". Undirected cycle checks are union-find or
 * parent-tracking DFS; DIRECTED ordering is topo sort. Two implementations exist
 * (Kahn's BFS with indegrees, DFS with 3 colors) — Kahn's is the interview default
 * because the cycle answer falls out FOR FREE: if the sort emits fewer than n nodes,
 * the leftover nodes all sit on (or behind) a cycle.
 *
 * THE INVARIANT: a node enters the queue only when its indegree hits 0 — i.e. every
 * prerequisite has already been emitted. The queue holds "ready" work; emitting a node
 * decrements its dependents. This is EXACTLY a build system / DAG scheduler loop.
 *
 * TRAPS pinned by asserts below:
 *   1. Edge direction: prerequisites[i] = [a, b] means b -> a (take b BEFORE a).
 *      Flipping it still "works" on symmetric tests — assert an ASYMMETRIC case.
 *   2. Cycle detection is emitted-count < n, NOT "queue empty" (the queue always
 *      empties; starved-by-a-cycle nodes just never enter it).
 *   3. Duplicate edges must not break correctness (indegree counts them; they
 *      decrement the same number of times they incremented).
 *   4. Disconnected nodes (no prereqs at all) still appear in the order.
 *
 * Complexity: O(V + E) time, O(V + E) space — every edge is touched exactly once.
 *
 * REPO ECHOES (say these unprompted):
 *   - Flyway migrations: V1 -> V2 -> V3 is a topo order the tool enforces; "never
 *     edit V1 after it ships" keeps the graph append-only.
 *   - The P6 dispute state machine avoids cycles BY CONSTRUCTION (named transitions,
 *     terminal-sticky) — cheaper than detecting them at runtime.
 *   - compose `depends_on: service_healthy` = Kahn's queue with health checks as the
 *     indegree-0 signal (API first, then worker).
 */
public class CourseSchedule {

    /** LC210 — returns a valid order, or an empty array when a cycle makes it impossible. */
    static int[] findOrder(int numCourses, int[][] prerequisites) {
        List<List<Integer>> adj = new ArrayList<>();
        for (int i = 0; i < numCourses; i++) adj.add(new ArrayList<>());
        int[] indegree = new int[numCourses];
        for (int[] p : prerequisites) {
            int course = p[0], prereq = p[1];
            adj.get(prereq).add(course);   // TRAP 1: edge is prereq -> course
            indegree[course]++;
        }

        ArrayDeque<Integer> ready = new ArrayDeque<>();
        for (int i = 0; i < numCourses; i++) if (indegree[i] == 0) ready.add(i);

        int[] order = new int[numCourses];
        int emitted = 0;
        while (!ready.isEmpty()) {
            int node = ready.poll();
            order[emitted++] = node;
            for (int dependent : adj.get(node)) {
                if (--indegree[dependent] == 0) ready.add(dependent);
            }
        }
        // TRAP 2: the queue ALWAYS empties; the cycle shows up as emitted < n.
        return emitted == numCourses ? order : new int[0];
    }

    /** LC207 — just the feasibility bit. */
    static boolean canFinish(int numCourses, int[][] prerequisites) {
        return findOrder(numCourses, prerequisites).length == numCourses || numCourses == 0;
    }

    // --- verification -----------------------------------------------------

    /** A valid topo order must place every prereq before its course. */
    static boolean respects(int[] order, int n, int[][] prereqs) {
        if (order.length != n) return false;
        int[] pos = new int[n];
        for (int i = 0; i < n; i++) pos[order[i]] = i;
        for (int[] p : prereqs) if (pos[p[1]] >= pos[p[0]]) return false;
        return true;
    }

    public static void main(String[] args) {
        // Basic DAG: 0 -> 1 -> 3, 0 -> 2 -> 3 (diamond).
        int[][] diamond = {{1, 0}, {2, 0}, {3, 1}, {3, 2}};
        assert respects(findOrder(4, diamond), 4, diamond) : "diamond DAG must order";
        assert canFinish(4, diamond);

        // TRAP 1 (direction): [1,0] means 0 before 1. An order-checker (not an
        // exact-array assert — many valid orders exist) catches a flipped edge.
        int[][] chain = {{1, 0}, {2, 1}};
        int[] got = findOrder(3, chain);
        assert Arrays.equals(got, new int[]{0, 1, 2}) : "single chain has exactly one order";

        // TRAP 2 (cycle): 0 -> 1 -> 2 -> 0; plus node 3 free-standing.
        int[][] cycle = {{1, 0}, {2, 1}, {0, 2}};
        assert findOrder(4, cycle).length == 0 : "cycle must yield empty order";
        assert !canFinish(4, cycle);
        // Self-loop is the 1-node cycle:
        assert !canFinish(1, new int[][]{{0, 0}}) : "self-loop is a cycle";

        // TRAP 3 (duplicate edges): counted up AND down symmetrically.
        int[][] dup = {{1, 0}, {1, 0}};
        assert respects(findOrder(2, dup), 2, dup) : "duplicate edges must not wedge";

        // TRAP 4 (disconnected nodes appear): n=5, only one edge.
        int[] sparse = findOrder(5, new int[][]{{4, 0}});
        assert sparse.length == 5 : "prereq-free courses still emitted";

        // No edges at all: every order valid, length n.
        assert findOrder(3, new int[0][]).length == 3;
        assert canFinish(0, new int[0][]) : "zero courses is trivially finishable";

        // Scale sanity: a 10k-long chain — O(V+E), no recursion to overflow.
        int n = 10_000;
        int[][] big = new int[n - 1][2];
        for (int i = 1; i < n; i++) big[i - 1] = new int[]{i, i - 1};
        assert respects(findOrder(n, big), n, big) : "10k chain orders fine (no stack use)";

        System.out.println("CourseSchedule: ALL GREEN");
    }
}

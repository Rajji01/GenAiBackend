// #27 — Union-Find (Disjoint Set Union): LC323 Connected Components + LC684 Redundant Connection
//
// THE PATTERN: "are these two in the same group, and merge groups cheaply" — the
// dynamic-connectivity question BFS/DFS answer statically. DSU answers it online:
// edges arrive one by one and every query is ~O(α(n)) ≈ O(1) amortized, with TWO
// optimizations that must BOTH be named in an interview:
//   1. PATH COMPRESSION in find(): every node on the walk re-points to the root.
//   2. UNION BY SIZE/RANK: smaller tree hangs under bigger — depth stays O(log n)
//      even before compression kicks in.
// One alone is "fine"; both together give the inverse-Ackermann bound.
//
// THE TRAPS (each asserted below):
//   T1. Component counting decrements ONLY on a successful union — a duplicate or
//       same-component edge must not shrink the count.
//   T2. Redundant Connection (LC684) returns the edge that CLOSES a cycle — i.e. the
//       first edge whose endpoints already share a root — not "any cycle edge".
//   T3. find() must be idempotent and compression must actually flatten: after one
//       find(deep leaf), the leaf's parent IS the root (asserted directly).
//   T4. union-by-size: the SMALLER root hangs under the bigger — asserted via sizes.
//
// REPO ECHO: merchant_norm's canonical-key merge is union-find in disguise — two
// spellings "connect" via a shared canonical key and their sighting-groups MERGE
// (Accounts Merge, LC721, is literally this: emails = nodes, accounts = edges).
// The walk-9 bug it fixed ("Swiggy"(2) + "SWIGGY Ltd"(2) both dying under HAVING>=4
// before uniting) is what happens when you aggregate BEFORE the union step.
//
// WHEN DSU vs BFS/DFS: static graph, one-shot reachability → BFS/DFS is simpler.
// Edges STREAMING in, or many connectivity queries interleaved with merges → DSU.
//
// Run: javac UnionFind.java && java -ea UnionFind

public class UnionFind {

    static final class DSU {
        final int[] parent;
        final int[] size;
        int components;

        DSU(int n) {
            parent = new int[n];
            size = new int[n];
            components = n;
            for (int i = 0; i < n; i++) { parent[i] = i; size[i] = 1; }
        }

        int find(int x) {
            // iterative two-pass: find root, then compress the whole path.
            int root = x;
            while (parent[root] != root) root = parent[root];
            while (parent[x] != root) { int next = parent[x]; parent[x] = root; x = next; }
            return root;
        }

        /** true iff this union actually merged two components (T1's contract). */
        boolean union(int a, int b) {
            int ra = find(a), rb = find(b);
            if (ra == rb) return false;              // same component: count untouched
            if (size[ra] < size[rb]) { int t = ra; ra = rb; rb = t; }
            parent[rb] = ra;                          // smaller hangs under bigger (T4)
            size[ra] += size[rb];
            components--;                             // ONLY here (T1)
            return true;
        }
    }

    // LC323 — number of connected components in an undirected graph.
    static int countComponents(int n, int[][] edges) {
        DSU d = new DSU(n);
        for (int[] e : edges) d.union(e[0], e[1]);
        return d.components;
    }

    // LC684 — the edge that closes a cycle (tree + exactly one extra edge, 1-indexed).
    static int[] redundantConnection(int[][] edges) {
        DSU d = new DSU(edges.length + 1);            // nodes are 1..n
        for (int[] e : edges) {
            if (!d.union(e[0], e[1])) return e;       // endpoints already connected (T2)
        }
        throw new IllegalArgumentException("input guaranteed to contain one extra edge");
    }

    public static void main(String[] args) {
        // --- LC323 basics ---
        assert countComponents(5, new int[][]{{0,1},{1,2},{3,4}}) == 2;
        assert countComponents(4, new int[][]{}) == 4;                 // no edges: n islands

        // T1: duplicate + same-component edges must NOT over-shrink the count.
        assert countComponents(3, new int[][]{{0,1},{0,1},{1,0},{1,2},{0,2}}) == 1
                : "duplicate/cycle edges decremented the count more than once";

        // T2: redundant connection = the edge that CLOSES the cycle, in input order.
        int[] closing = redundantConnection(new int[][]{{1,2},{1,3},{2,3}});
        assert closing[0] == 2 && closing[1] == 3;
        // later cycle: the tree edges all succeed first.
        closing = redundantConnection(new int[][]{{1,2},{2,3},{3,4},{1,4},{1,5}});
        assert closing[0] == 1 && closing[1] == 4 : "must be {1,4}, the first cycle-closer";

        // T3: path compression flattens — build a deliberate chain 0<-1<-2<-...<-9
        DSU d = new DSU(10);
        for (int i = 1; i < 10; i++) { d.parent[i] = i - 1; }          // hand-built chain
        d.size[0] = 10; d.components = 1;
        int root = d.find(9);
        assert root == 0;
        assert d.parent[9] == 0 && d.parent[5] == 0
                : "compression must re-point every walked node directly to the root";
        assert d.find(9) == 0;                                          // idempotent

        // T4: union by size — smaller root hangs under bigger.
        DSU u = new DSU(6);
        u.union(0, 1); u.union(0, 2);                                   // {0,1,2} size 3
        u.union(3, 4);                                                  // {3,4}   size 2
        int big = u.find(0);
        u.union(3, 0);
        assert u.find(3) == big && u.find(4) == big
                : "smaller tree must hang under the bigger root";
        assert u.size[big] == 5;

        // Scale: 200k nodes in one chain of unions + a find on every node — near-O(1)
        // amortized means this finishes instantly; a compression-less DSU with these
        // adversarial finds would do ~n^2/2 parent hops.
        int n = 200_000;
        DSU big2 = new DSU(n);
        for (int i = 1; i < n; i++) big2.union(i - 1, i);
        for (int i = 0; i < n; i++) assert big2.find(i) == big2.find(0);
        assert big2.components == 1;

        System.out.println("ALL GREEN — DSU: components, cycle-closer, compression, union-by-size, 200k scale");
    }
}

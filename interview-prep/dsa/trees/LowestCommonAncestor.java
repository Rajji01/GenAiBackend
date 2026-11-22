package trees;

/**
 * #19 — Lowest Common Ancestor: BST (LC235) + general binary tree (LC236).
 * Pattern #6 (trees), second entry. ONE problem, TWO structures — and the point
 * of carrying both is the interview beat: **how much the ordering invariant buys.**
 *
 * TRIGGER: "deepest node that has both p and q in its subtree" (a node counts as
 * its OWN ancestor — the p-is-parent-of-q case is the classic forgotten edge,
 * asserted below).
 *
 * LC235 (BST): the ordering invariant turns LCA into a WALK, no recursion:
 *   both values < node -> go left; both > node -> go right; otherwise (split
 *   point, or equal to one of them) -> THIS node is the LCA. O(h) time, O(1)
 *   space, iterative = depth-safe on the 100k skew (asserted). The split-point
 *   insight is the same move as #17's (lo,hi) window: the BST tells you WHICH
 *   side to look, so you never look at both.
 *
 * LC236 (no ordering): post-order recursion. lca(n) returns:
 *   null  = neither p nor q below n,
 *   p/q   = that node found (first match wins — don't descend past a match:
 *           if the other is below it, the match IS the answer anyway),
 *   else the split node where left and right both reported a find.
 *   O(n) time — WITHOUT ordering you must be prepared to touch everything;
 *   that's the "what the invariant buys" sentence: O(h) walk vs O(n) search.
 *
 * ASSUMPTION TO SAY OUT LOUD: both nodes exist in the tree. The LC236 shape
 * returns p if q is missing (it can't tell "found p, q under it" from "found p,
 * q absent") — if existence isn't guaranteed, you need a count-both variant.
 * Interviewers probe exactly this honesty.
 *
 * FOLLOW-UP to name: parent POINTERS turn LC236 into "intersection of two
 * upward paths" = linked-list intersection (LC160) — walk up a+b vs b+a, meet
 * at the LCA. Many LCAs on a static tree -> binary lifting / Euler tour + RMQ
 * (name, don't build — §3-7).
 *
 * REPO ECHO: LCA over a version/migration DAG = "the last common schema both
 * replicas share" — the expand/contract rule exists so that ancestor is always
 * recent; and the BST walk's "the invariant routes the search" is the H18
 * shard-key instinct (the key tells you WHICH shard — you never ask both).
 *
 * Self-verify: javac trees/LowestCommonAncestor.java && java -ea trees.LowestCommonAncestor
 */
public class LowestCommonAncestor {

    static final class Node {
        final int val;
        Node left, right;
        Node(int v) { val = v; }
        Node(int v, Node l, Node r) { val = v; left = l; right = r; }
    }

    /** LC235 — BST: iterative walk, O(h) time, O(1) space. */
    static Node lcaBST(Node root, Node p, Node q) {
        Node cur = root;
        while (cur != null) {
            if (p.val < cur.val && q.val < cur.val) cur = cur.left;
            else if (p.val > cur.val && q.val > cur.val) cur = cur.right;
            else return cur;              // split point, or cur == p or cur == q
        }
        return null;                      // unreachable when both exist (the assumption)
    }

    /** LC236 — general tree: post-order, first-match-wins, split node = answer. */
    static Node lca(Node n, Node p, Node q) {
        if (n == null || n == p || n == q) return n;   // a node is its own ancestor
        Node l = lca(n.left, p, q);
        Node r = lca(n.right, p, q);
        if (l != null && r != null) return n;          // one on each side -> split node
        return l != null ? l : r;                      // bubble the single find up
    }

    public static void main(String[] args) {
        //            6
        //          /   \
        //         2     8
        //        / \   / \
        //       0   4 7   9
        //          / \
        //         3   5
        Node n3 = new Node(3), n5 = new Node(5);
        Node n4 = new Node(4, n3, n5);
        Node n0 = new Node(0);
        Node n2 = new Node(2, n0, n4);
        Node n7 = new Node(7), n9 = new Node(9);
        Node n8 = new Node(8, n7, n9);
        Node root = new Node(6, n2, n8);

        // 1) split across the root
        assert lcaBST(root, n2, n8) == root && lca(root, n2, n8) == root;
        // 2) THE forgotten edge: ancestor of itself (p is q's parent)
        assert lcaBST(root, n2, n4) == n2 : "2 is its own ancestor here";
        assert lca(root, n2, n4) == n2;
        // 3) deep pair under one subtree
        assert lcaBST(root, n3, n5) == n4 && lca(root, n3, n5) == n4;
        // 4) cousins inside the left subtree (split below the root)
        assert lcaBST(root, n0, n5) == n2 && lca(root, n0, n5) == n2;
        // 5) same node twice -> itself
        assert lcaBST(root, n7, n7) == n7 && lca(root, n7, n7) == n7;

        // 6) the general version agrees with the BST version on every BST pair
        Node[] all = {root, n2, n8, n0, n4, n7, n9, n3, n5};
        for (Node a : all) for (Node b : all) {
            assert lcaBST(root, a, b) == lca(root, a, b) : "variants must agree on a BST";
        }

        // 7) depth-safety: 100k right-skewed BST — the ITERATIVE walk must survive.
        int n = 100_000;
        Node skew = new Node(0), t = skew;
        Node[] ref = new Node[n]; ref[0] = skew;
        for (int i = 1; i < n; i++) { t.right = new Node(i); t = t.right; ref[i] = t; }
        // LCA of two deep nodes on a chain = the shallower one (its own ancestor)
        assert lcaBST(skew, ref[99_990], ref[99_999]) == ref[99_990];

        // 8) the honesty case: q NOT in the tree -> LC236 misleadingly returns p.
        Node ghost = new Node(999);
        assert lca(root, n3, ghost) == n3 : "says n3 even though ghost is absent — know this limit";

        System.out.println("LowestCommonAncestor: ALL GREEN");
    }
}

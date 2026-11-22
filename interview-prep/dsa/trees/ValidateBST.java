package trees;

import java.util.ArrayDeque;
import java.util.Deque;

/**
 * #17 — Validate Binary Search Tree (LC98) — pattern #6 (trees) OPENED.
 *
 * TRIGGER: "is this a valid BST?" / anything whose answer depends on the BST
 * ORDERING INVARIANT (kth smallest, successor, range sums). The invariant is
 * about the WHOLE subtree, not the child: every node in the LEFT subtree is
 * < node, every node in the RIGHT subtree is > node.
 *
 * THE CLASSIC WRONG ANSWER (asserted below): checking only node-vs-children.
 *       5
 *      / \
 *     4   6
 *        / \
 *       3   7        <- 3 is a RIGHT descendant of 5 but SMALLER than 5.
 * Every local parent/child pair is fine; the tree is NOT a BST. The fix is to
 * carry the (min, max) WINDOW down the recursion: a node must sit strictly
 * inside the window its ancestors built.
 *
 * TWO CANONICAL SOLUTIONS (both here):
 *  A) bounds recursion  — valid(node, lo, hi): left recurses with hi=node.val,
 *     right with lo=node.val. THE INTEGER TRAP: a node valued Integer.MIN_VALUE
 *     makes an int/Integer sentinel ambiguous — use long bounds (or null
 *     Integers). Pinned by the single-node MIN_VALUE assert.
 *  B) inorder traversal — inorder of a BST is STRICTLY increasing; keep prev,
 *     fail on prev >= cur. Done ITERATIVELY here (explicit stack) because the
 *     recursive version's depth = tree height: a 100k right-skewed chain (every
 *     insert sorted — the realistic degenerate case) StackOverflows recursion.
 *     Same hazard beat as Islands #12 — say it unprompted.
 *
 * DUPLICATES: LeetCode's contract is STRICT (<, not <=) — equal value in the
 * left subtree is invalid. Say the assumption out loud; some textbooks allow
 * duplicates on one side, and the code line that changes is exactly one '<'.
 *
 * COMPLEXITY: both O(n) time; A is O(height) stack, B is O(height) explicit
 * stack — but B's explicit stack survives the 100k chain where recursion dies.
 *
 * REPO ECHOES: the (min,max) window is the walk-77 sliding-window repair rule
 * in tree clothing — an ancestor's constraint NARROWS, never resets. And
 * "local checks pass, global invariant broken" is exactly the walk-12 payment
 * bug class: each transition looked legal node-to-node; the guard ORDER (the
 * global rule) was what money depended on.
 *
 * Self-verify: javac ValidateBST.java && java -ea trees.ValidateBST
 */
public class ValidateBST {

    static final class Node {
        int val;
        Node left, right;
        Node(int v) { val = v; }
        Node(int v, Node l, Node r) { val = v; left = l; right = r; }
    }

    // ---- A) bounds recursion (long bounds kill the MIN_VALUE sentinel trap) ----
    static boolean isValidBounds(Node root) {
        return valid(root, Long.MIN_VALUE, Long.MAX_VALUE);
    }

    private static boolean valid(Node n, long lo, long hi) {
        if (n == null) return true;                 // empty subtree breaks nothing
        if (n.val <= lo || n.val >= hi) return false; // STRICT: duplicates invalid
        return valid(n.left, lo, n.val) && valid(n.right, n.val, hi);
    }

    // ---- B) iterative inorder with prev (depth-safe on skewed trees) ----
    static boolean isValidInorder(Node root) {
        Deque<Node> stack = new ArrayDeque<>();
        Node cur = root;
        long prev = Long.MIN_VALUE;                 // long: MIN_VALUE node must pass
        boolean seen = false;
        while (cur != null || !stack.isEmpty()) {
            while (cur != null) { stack.push(cur); cur = cur.left; }
            cur = stack.pop();
            if (seen && cur.val <= prev) return false; // strictly increasing or bust
            prev = cur.val; seen = true;
            cur = cur.right;
        }
        return true;
    }

    // ---- the WRONG solution, kept on purpose as the counter-example ----
    static boolean childOnlyCheck(Node n) {
        if (n == null) return true;
        if (n.left != null && n.left.val >= n.val) return false;
        if (n.right != null && n.right.val <= n.val) return false;
        return childOnlyCheck(n.left) && childOnlyCheck(n.right);
    }

    public static void main(String[] args) {
        // 1) plain valid BST
        Node ok = new Node(5, new Node(3, new Node(2), new Node(4)), new Node(8, new Node(7), new Node(9)));
        assert isValidBounds(ok) && isValidInorder(ok);

        // 2) THE killer case: every parent/child pair legal, tree invalid.
        Node sneaky = new Node(5, new Node(4), new Node(6, new Node(3), new Node(7)));
        assert childOnlyCheck(sneaky) : "the naive check must PASS it (that's the trap)";
        assert !isValidBounds(sneaky) && !isValidInorder(sneaky) : "real validators must fail it";

        // 3) duplicates are invalid under the strict contract (left-equal child)
        Node dup = new Node(2, new Node(2), null);
        assert !isValidBounds(dup) && !isValidInorder(dup);

        // 4) sentinel traps: single extreme-valued nodes are VALID trees
        assert isValidBounds(new Node(Integer.MIN_VALUE)) && isValidInorder(new Node(Integer.MIN_VALUE));
        assert isValidBounds(new Node(Integer.MAX_VALUE)) && isValidInorder(new Node(Integer.MAX_VALUE));
        // MIN_VALUE as a LEFT child of MIN_VALUE+1 is valid; as a duplicate it isn't
        assert isValidBounds(new Node(Integer.MIN_VALUE + 1, new Node(Integer.MIN_VALUE), null));

        // 5) scale + the depth hazard: 100k right-skewed chain (sorted inserts).
        //    Recursive inorder would StackOverflow here; the iterative one must not.
        int n = 100_000;
        Node skew = new Node(0); Node t = skew;
        for (int i = 1; i < n; i++) { t.right = new Node(i); t = t.right; }
        assert isValidInorder(skew) : "iterative inorder must survive a 100k chain";
        // corrupt one deep value -> invalid (prev >= cur triggers once, deep in)
        t.val = 42;
        assert !isValidInorder(skew);

        System.out.println("ValidateBST: ALL GREEN");
    }
}

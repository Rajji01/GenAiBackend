/**
 * DSA #10 — Linked list essentials (§3-14 walk 52, 2026-11-15). Pattern #5 opened.
 *
 * Two problems that cover the pattern's two core moves:
 *
 * A) Reverse Linked List (LC206) — the THREE-POINTER WALK (prev/cur/next).
 *    The invariant to say out loud: at every step, everything LEFT of
 *    `cur` is already reversed and `prev` is its head; `next` is saved
 *    BEFORE the pointer flip or the rest of the list is orphaned.
 *    THE TRAP: returning `cur` (null at loop end) instead of `prev`.
 *
 * B) Linked List Cycle (LC141/142) — FLOYD's tortoise & hare. Slow moves
 *    1, fast moves 2; they meet iff a cycle exists (in the cycle, fast
 *    gains on slow by exactly 1 node per step — it cannot jump over).
 *    LC142's second phase: reset one pointer to head, walk BOTH at speed
 *    1 — they meet at the cycle's ENTRY. Why: if head→entry = a and
 *    meeting point is b into the cycle (length c), the first meet gives
 *    2(a+b) = a+b+kc  ⇒  a = kc−b  — so "a more steps" from the meeting
 *    point lands exactly on the entry. Say the algebra; it's the
 *    separator between memorized and understood.
 *
 * Repo bridge: the sentinel-node discipline (LRUCache.java's head/tail
 * sentinels killing the null-check zoo) is THE practical linked-list
 * lesson this repo already shipped; and cycle detection is the shape of
 * "does this workflow/state graph loop?" — the dispute state machine
 * avoids it structurally with named transitions + terminal-sticky states.
 *
 * Run: javac ReverseAndCycle.java && java -ea ReverseAndCycle
 */
public final class ReverseAndCycle {

    static final class Node {
        final int val;
        Node next;
        Node(int val) { this.val = val; }
    }

    /** A) LC206 — iterative reverse, O(n)/O(1). Returns the NEW head (prev!). */
    static Node reverse(Node head) {
        Node prev = null, cur = head;
        while (cur != null) {
            Node next = cur.next;   // save BEFORE the flip, or orphan the rest
            cur.next = prev;
            prev = cur;
            cur = next;
        }
        return prev;                 // THE trap: cur is null here
    }

    /** B) LC142 — Floyd: returns the cycle's entry node, or null if acyclic. */
    static Node cycleEntry(Node head) {
        Node slow = head, fast = head;
        while (fast != null && fast.next != null) {
            slow = slow.next;
            fast = fast.next.next;
            if (slow == fast) {                    // met inside the cycle
                Node walker = head;                // phase 2: a = kc - b
                while (walker != slow) {
                    walker = walker.next;
                    slow = slow.next;
                }
                return walker;                      // the entry node
            }
        }
        return null;
    }

    private static Node build(int... vals) {
        Node head = null, tail = null;
        for (int v : vals) {
            Node n = new Node(v);
            if (head == null) head = n; else tail.next = n;
            tail = n;
        }
        return head;
    }

    public static void main(String[] args) {
        // --- A) reverse ----------------------------------------------------
        Node r = reverse(build(1, 2, 3, 4, 5));
        int[] expect = {5, 4, 3, 2, 1};
        for (int v : expect) { assert r.val == v; r = r.next; }
        assert r == null;
        assert reverse(null) == null;                       // empty list
        assert reverse(build(7)).val == 7;                  // single node

        // --- B) cycle ------------------------------------------------------
        assert cycleEntry(build(1, 2, 3, 4)) == null;       // acyclic
        assert cycleEntry(build(1)) == null;                // single, no cycle

        // 1 -> 2 -> 3 -> 4 -> 5 -> (back to 3): entry must be node 3.
        Node head = build(1, 2, 3, 4, 5);
        Node three = head.next.next;
        Node five = three.next.next;
        five.next = three;
        Node entry = cycleEntry(head);
        assert entry == three && entry.val == 3;

        // Self-loop: 1 -> 1 (the smallest cycle; entry is the node itself).
        Node solo = new Node(1);
        solo.next = solo;
        assert cycleEntry(solo) == solo;

        System.out.println("ALL ASSERTS GREEN — reverse (prev/cur/next) + Floyd entry (a = kc - b)");
    }
}

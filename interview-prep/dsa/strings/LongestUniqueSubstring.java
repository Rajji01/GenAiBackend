import java.util.HashMap;
import java.util.Map;

/**
 * DSA #15 — Longest Substring Without Repeating Characters (LC3):
 * the VARIABLE-SIZE sliding window template. (§3-14 walk 77 — pattern #1
 * sliding window, second entry; HitCounter was the fixed-size/time twin.)
 *
 * THE TRIGGER: "longest/shortest contiguous run satisfying a constraint"
 * on a sequence ⇒ two pointers, right expands every step, left advances
 * only when the constraint breaks. O(n) because each pointer moves only
 * forward — the window never re-expands what it gave up.
 *
 * THE TEMPLATE (say it as invariants, not code):
 *   - INVARIANT: s[left..right] always satisfies the constraint AFTER the
 *     repair step. Answer = max window seen at any valid moment.
 *   - EXPAND: right++ unconditionally, admit s[right] into the state.
 *   - REPAIR: while the new char breaks the constraint, evict s[left],
 *     left++. (For LC3 the state is "last index per char", so repair is a
 *     JUMP, not a crawl — see trap 2.)
 *
 * TRAPS pinned by asserts below:
 *   1. left must only move FORWARD: `left = max(left, lastIndex+1)`.
 *      Without the max, "abba" breaks — seeing the second 'a' (last index
 *      0) would pull left BACK from 2 to 1, resurrecting the 'b' duplicate
 *      inside the window and overcounting. The canonical kill-case.
 *   2. Jump, don't crawl: storing last-INDEX per char lets left leap past
 *      the duplicate in O(1). A seen-set + while-crawl is also O(n) total
 *      (amortized) — both fine; know BOTH and say why each is O(n).
 *   3. The window length is right-left+1 computed AFTER repair, never
 *      before (pre-repair windows contain the duplicate).
 *
 * Complexity: O(n) time, O(min(n, alphabet)) space.
 *
 * REPO ECHOES (say unprompted):
 *   - rate_limiter.py IS a sliding window over timestamps — same "evict
 *     from the left until valid" repair loop, time instead of index.
 *   - The chat memory cap (N=6 turns) is a fixed-size window with the
 *     same honesty: what leaves the window is GONE — summarize-or-lose
 *     is the upgrade decision, exactly like window-state eviction here.
 */
public class LongestUniqueSubstring {

    static int lengthOfLongestSubstring(String s) {
        Map<Character, Integer> lastIndex = new HashMap<>();
        int best = 0, left = 0;
        for (int right = 0; right < s.length(); right++) {
            char c = s.charAt(right);
            Integer seen = lastIndex.get(c);
            if (seen != null) {
                left = Math.max(left, seen + 1);  // TRAP 1: forward only
            }
            lastIndex.put(c, right);
            best = Math.max(best, right - left + 1);  // TRAP 3: after repair
        }
        return best;
    }

    public static void main(String[] args) {
        assert lengthOfLongestSubstring("abcabcbb") == 3;  // "abc"
        assert lengthOfLongestSubstring("bbbbb") == 1;
        assert lengthOfLongestSubstring("pwwkew") == 3;    // "wke"

        // TRAP 1 — the "abba" kill-case: without max(), left jumps BACK
        // and the answer overcounts to 3 ("abb"? no — the resurrected
        // window [1..3]="bba" double-counts 'b'). Correct answer: 2.
        assert lengthOfLongestSubstring("abba") == 2 : "abba pins forward-only left";

        // Edges: empty, single, all-unique.
        assert lengthOfLongestSubstring("") == 0;
        assert lengthOfLongestSubstring("x") == 1;
        assert lengthOfLongestSubstring("abcdef") == 6;

        // Duplicate far outside the current window must NOT shrink it:
        // "a" at 0, then unique run — the stale 'a' index is behind left
        // only if left ever passed it; here it hasn't, so seeing 'a'
        // again jumps left to 1. "abcdefa" => 6 ("bcdefa").
        assert lengthOfLongestSubstring("abcdefa") == 6;

        // Scale sanity: 100k chars over a 26-letter alphabet — O(n), one
        // pass, no quadratic re-scan.
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 100_000; i++) sb.append((char) ('a' + (i % 26)));
        assert lengthOfLongestSubstring(sb.toString()) == 26;

        System.out.println("LongestUniqueSubstring: ALL GREEN");
    }
}

// =============================================================================
// DSA deposit #8 — Longest Substring Without Repeating Characters (LC 3)
// Pattern: SLIDING WINDOW (variable size) — pattern #1, opened
// -----------------------------------------------------------------------------
// TRIGGER (recognition): "longest/shortest CONTIGUOUS run satisfying a
//   constraint" ⇒ sliding window. Variable-size variant when the
//   constraint is a property of the window's CONTENTS (unique chars,
//   sum <= k, at most K distinct); fixed-size when the length is given.
//   The win: each pointer moves only forward ⇒ O(n) instead of the
//   O(n^2)/O(n^3) of checking every substring.
//
// THE TEMPLATE (write this before the problem-specific bits):
//   for (right = 0..n-1):
//       admit s[right] into the window state
//       while (window violates the constraint): evict s[left++], shrink
//       answer = max(answer, right - left + 1)
//   The invariant: AFTER the while-loop the window [left..right] is
//   always valid — so taking the max there is always safe.
//
// THIS PROBLEM'S STATE: lastSeen[char] -> most recent index. On a
//   repeat INSIDE the window, jump left straight past the previous
//   occurrence (the optimized variant — no char-by-char eviction loop).
//
// COMPLEXITY: O(n) time (each index visited once), O(min(n, alphabet))
//   space.
//
// GOTCHAS (the ones that bite in interviews):
//   1. left = max(left, lastSeen+1), NOT just lastSeen+1 — a stale
//      lastSeen BEHIND the window must never move left BACKWARD
//      ("abba": at the second 'a', lastSeen['a']=0 but left is already
//      2; moving left back to 1 re-admits the duplicate 'b').
//   2. Update lastSeen AFTER computing left, every iteration.
//   3. Window length is right - left + 1 (off-by-one classic).
//   4. Shrink-loop variant must evict s[left] from the SET before
//      left++ — evicting s[right] instead loops forever.
//
// REPO ECHOES (the interview bridge):
//   - rate_limiter.py IS a sliding window over time instead of index:
//     "evict timestamps older than 60s, then count" = the same
//     admit-right/evict-left/measure shape, with time as the axis.
//   - drift.py's current-vs-baseline windows: two adjacent
//     non-overlapping windows sliding over created_at.
// =============================================================================

import java.util.Arrays;

public class LongestUniqueSubstring {

    public static int lengthOfLongestSubstring(String s) {
        int[] lastSeen = new int[128];           // ASCII; say "HashMap for unicode" aloud
        Arrays.fill(lastSeen, -1);
        int best = 0;
        int left = 0;
        for (int right = 0; right < s.length(); right++) {
            char c = s.charAt(right);
            if (lastSeen[c] >= 0) {
                left = Math.max(left, lastSeen[c] + 1);   // gotcha #1: never move backward
            }
            lastSeen[c] = right;                           // gotcha #2: after the left update
            best = Math.max(best, right - left + 1);       // gotcha #3: +1
        }
        return best;
    }

    // --- self-verifying: java LongestUniqueSubstring runs the cases ---

    public static void main(String[] args) {
        assertEq(lengthOfLongestSubstring("abcabcbb"), 3);  // "abc"
        assertEq(lengthOfLongestSubstring("bbbbb"), 1);     // "b"
        assertEq(lengthOfLongestSubstring("pwwkew"), 3);    // "wke"
        assertEq(lengthOfLongestSubstring(""), 0);
        assertEq(lengthOfLongestSubstring(" "), 1);
        assertEq(lengthOfLongestSubstring("abba"), 2);      // gotcha #1's own test
        assertEq(lengthOfLongestSubstring("abcdef"), 6);    // all unique
        assertEq(lengthOfLongestSubstring("dvdf"), 3);      // "vdf" — stale lastSeen case
        System.out.println("LongestUniqueSubstring: all assertions passed");
    }

    private static void assertEq(int actual, int expected) {
        if (actual != expected) {
            throw new AssertionError("expected " + expected + " got " + actual);
        }
    }
}

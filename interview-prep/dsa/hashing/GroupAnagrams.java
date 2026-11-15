/**
 * DSA #9 — Hashing / canonical key (§3-14 walk 47, 2026-11-15). Pattern #2 opened.
 *
 * LC49 Group Anagrams — but the PATTERN is bigger than the problem:
 *
 *   "group things that are equivalent under some transformation" ⇒
 *   design a CANONICAL KEY: a function where
 *   canon(a) == canon(b)  ⇔  a and b are in the same group,
 *   then it's one HashMap pass. The interview skill is choosing canon().
 *
 * Two canonical keys for anagrams, the trade to recite:
 *  A) sorted characters — "eat" → "aet". O(L log L) per word, works for
 *     any alphabet/unicode, and the key is readable in a debugger.
 *  B) letter-count signature — 26 counts joined with a separator
 *     ("#1#0#0...") O(L) per word; wins when words are long; locked to
 *     a known alphabet.
 *  THE TRAP in B: concatenating counts WITHOUT a separator collides —
 *     counts [1,11] and [11,1] both print "111". The separator IS the
 *     correctness, not formatting (pinned by an assert below).
 *
 * Repo bridge — this exact pattern SHIPPED as merchant_norm.canonicalize():
 * "Swiggy" / "SWIGGY Ltd" / "swiggy." all map to one canonical key so the
 * insights family groups them as ONE payee. Same contract, same trap class
 * (canonicalize must never map two REAL different payees together — a too-
 * aggressive canon() is the false-merge bug, exactly like the missing
 * separator). Grouping keys are for GROUPING, never for display —
 * display_name() picks a real spelling back out, the same way this
 * solution returns the ORIGINAL words, not their keys.
 *
 * Run: javac GroupAnagrams.java && java -ea GroupAnagrams
 */
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class GroupAnagrams {

    /** Variant A — sorted-chars key. O(total chars × log L). */
    static List<List<String>> groupBySorted(String[] words) {
        Map<String, List<String>> groups = new HashMap<>();
        for (String w : words) {
            char[] c = w.toCharArray();
            Arrays.sort(c);
            groups.computeIfAbsent(new String(c), k -> new ArrayList<>()).add(w);
        }
        return new ArrayList<>(groups.values());
    }

    /** Variant B — count-signature key, separator mandatory. O(total chars). */
    static String countKey(String w) {
        int[] counts = new int[26];
        for (char c : w.toCharArray()) counts[c - 'a']++;
        StringBuilder sb = new StringBuilder();
        for (int n : counts) sb.append('#').append(n);   // '#' IS the correctness
        return sb.toString();
    }

    static List<List<String>> groupByCounts(String[] words) {
        Map<String, List<String>> groups = new HashMap<>();
        for (String w : words) {
            groups.computeIfAbsent(countKey(w), k -> new ArrayList<>()).add(w);
        }
        return new ArrayList<>(groups.values());
    }

    private static Set<Set<String>> asSets(List<List<String>> groups) {
        Set<Set<String>> out = new HashSet<>();
        for (List<String> g : groups) out.add(new HashSet<>(g));
        return out;
    }

    public static void main(String[] args) {
        String[] input = {"eat", "tea", "tan", "ate", "nat", "bat"};
        Set<Set<String>> expected = asSets(List.of(
                List.of("eat", "tea", "ate"), List.of("tan", "nat"), List.of("bat")));
        // Both canonical keys produce the same grouping.
        assert asSets(groupBySorted(input)).equals(expected);
        assert asSets(groupByCounts(input)).equals(expected);

        // Edge: empty string and single word group cleanly.
        assert asSets(groupBySorted(new String[]{""})).equals(asSets(List.of(List.of(""))));

        // THE separator trap, demonstrated on the raw signature: without
        // '#', a word with one 'a' + eleven 'b's and one with eleven 'a's
        // + one 'b' would both start "111...". With the separator the keys
        // differ — these two are NOT anagrams and must not merge.
        String w1 = "a" + "b".repeat(11);
        String w2 = "a".repeat(11) + "b";
        assert !countKey(w1).equals(countKey(w2));
        String naive1 = 1 + "" + 11, naive2 = 11 + "" + 1;   // "111" == "111"
        assert naive1.equals(naive2);                          // the collision, shown

        // The grouping returns ORIGINAL words, never keys (display rule).
        for (List<String> g : groupBySorted(input)) {
            for (String w : g) assert Arrays.asList(input).contains(w);
        }

        System.out.println("ALL ASSERTS GREEN — canonical-key grouping (both variants)");
    }
}

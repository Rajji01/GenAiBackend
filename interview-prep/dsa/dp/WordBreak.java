import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * #24 — Word Break (LC139) — DP on prefixes, and WHY memoization is the whole problem.
 *
 * THE TRIGGER: "can this string be segmented using dictionary words?" — a decision
 * over ALL segmentations. Greedy dies instantly (longest-match first strands you:
 * "goalspecial" with {goals, go, goal, special} — longest "goals" leaves "pecial").
 * Recursion without memo re-solves the same suffix exponentially many times on
 * adversarial input ("aaaa...b" with {a, aa, aaa}): the counter in main PROVES the
 * blowup instead of claiming it.
 *
 * THE STATE-DESIGN SENTENCE (the #22 rule applied): dp[i] = "can the PREFIX s[0..i)
 * be segmented" — one boolean per cut position, because the only thing a future
 * decision needs from the past is "is there a valid way to stand at this cut?".
 * HOW you got to the cut is irrelevant → that collapse from exponential paths to
 * n+1 booleans IS dynamic programming.
 *
 * TRAPS (each asserted):
 *   - dp[0] = true is the SEED, not a hack: "the empty prefix is segmented" is what
 *     lets the first word count. Forget it and everything is false.
 *   - The answer is about CUTS, not characters: dp[i] needs some j<i with dp[j] AND
 *     s[j..i) in dict — scanning words, not characters.
 *   - Bound the inner scan by the LONGEST dictionary word: j only needs to reach
 *     back maxLen — turns O(n^2) pair-scans into O(n * maxLen) (big when the dict
 *     words are short and the string is long; asserted at 10k chars).
 *   - contains() on List is O(dict) per probe — Set is not a style choice, it's the
 *     complexity (mirrors #9's canonical-key hashing).
 *
 * LC140 (Word Break II — return ALL segmentations) named, not built: that's
 * ENUMERATION → backtracking (#20's count-vs-enumerate split): output-sensitive,
 * worst-case exponential because the OUTPUT is; dp[] still prunes dead suffixes.
 *
 * TRIE BRIDGE (#23): the dict probe s[j..i)∈Set hashes the substring each time
 * (O(length) per probe). A trie walks forward from each cut ONCE, discovering all
 * dictionary words starting at j in one pass — same asymptotics here, but the trie
 * wins when the dict is huge and shares prefixes (and it's the same build-time
 * structure H24 flattens). Named, not built in this file.
 *
 * REPO ECHO: "is there a valid decomposition" over cut positions = the chunker's
 * problem shape (chunk boundaries over a document) — chunker.py picks boundaries
 * greedily because overlap-tolerant chunks don't need optimality; word break can't,
 * because segmentations are exact. Knowing WHEN greedy is licensed is the #21
 * exchange-argument discipline.
 */
public class WordBreak {

    /** Bottom-up DP, inner scan bounded by the longest dict word. O(n*maxLen). */
    public static boolean wordBreak(String s, Set<String> dict) {
        int n = s.length();
        int maxLen = 0;
        for (String w : dict) maxLen = Math.max(maxLen, w.length());
        boolean[] dp = new boolean[n + 1];
        dp[0] = true; // the seed: empty prefix is segmented
        for (int i = 1; i <= n; i++) {
            for (int j = Math.max(0, i - maxLen); j < i; j++) {
                if (dp[j] && dict.contains(s.substring(j, i))) {
                    dp[i] = true;
                    break; // one witness is enough — dp[i] is a boolean, not a count
                }
            }
        }
        return dp[n];
    }

    /** Naive recursion WITH a call counter — kept to PROVE the exponential blowup
     *  that memoization removes (the counter-example discipline: #18, #22). */
    static long naiveCalls = 0;

    static boolean naive(String s, int start, Set<String> dict) {
        naiveCalls++;
        if (start == s.length()) return true;
        for (int end = start + 1; end <= s.length(); end++) {
            if (dict.contains(s.substring(start, end)) && naive(s, end, dict)) return true;
        }
        return false;
    }

    public static void main(String[] args) {
        Set<String> dict1 = new HashSet<>(List.of("leet", "code"));
        assert wordBreak("leetcode", dict1);
        assert !wordBreak("leetcodex", dict1) : "trailing garbage must fail the LAST cut";

        // Reuse allowed (it's a dict, not a multiset):
        assert wordBreak("applepenapple", new HashSet<>(List.of("apple", "pen")));

        // THE classic false case — every prefix looks promising, no full cut-chain:
        assert !wordBreak("catsandog", new HashSet<>(List.of("cats", "dog", "sand", "and", "cat")));

        // Greedy longest-match counter-example (kept + asserted, #21 discipline):
        Set<String> g = new HashSet<>(List.of("goals", "go", "goal", "special"));
        assert wordBreak("goalspecial", g) : "goal+special exists";
        // longest-first greedy would take "goals" and strand "pecial":
        assert !g.contains("pecial") && !wordBreak("pecial", g) : "the stranded suffix is dead";

        // dp[0] seed sanity: single dict word IS the whole string.
        assert wordBreak("a", new HashSet<>(List.of("a")));
        assert !wordBreak("b", new HashSet<>(List.of("a")));

        // --- the blowup, PROVEN not claimed ---
        Set<String> aa = new HashSet<>(List.of("a", "aa", "aaa"));
        String evil = "a".repeat(22) + "b"; // unsegmentable -> full tree explored
        naiveCalls = 0;
        assert !naive(evil, 0, aa);
        long exploded = naiveCalls;
        assert exploded > 200_000 : "expected exponential call count, got " + exploded;
        assert !wordBreak(evil, aa); // DP: same answer, n*maxLen work
        // (22 chars already costs ~1e5+ calls naive; DP does <= 23*3 inner probes)

        // --- scale + the maxLen bound earning its keep ---
        Set<String> shortWords = new HashSet<>(List.of("ab", "ba", "a"));
        StringBuilder big = new StringBuilder();
        for (int i = 0; i < 5000; i++) big.append("ab");
        assert wordBreak(big.toString(), shortWords); // 10k chars, maxLen=2 -> ~20k probes
        assert !wordBreak(big.toString() + "c", shortWords);

        System.out.println("WordBreak: ALL ASSERTS GREEN (naive exploded at " + exploded + " calls)");
    }
}

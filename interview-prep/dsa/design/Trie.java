import java.util.ArrayList;
import java.util.List;

/**
 * #23 — Implement Trie / Prefix Tree (LC208) + prefix counting (LC1804 shape).
 *
 * THE TRIGGER: the moment a problem says "starts with", "prefix", "autocomplete",
 * "longest common prefix across queries" — a HashMap<String,?> can answer "is this
 * exact word there?" in O(1), but "how many words start with 'app'?" forces it to
 * scan EVERY key. A trie makes the prefix itself the address: walking k characters
 * costs O(k), independent of how many words are stored.
 *
 * THE CORE TRAP (the interview separator): a node EXISTING is not the same as a
 * word ENDING there. Insert "apple" and the node for "app" exists (it's on the
 * path) — but search("app") must be FALSE while startsWith("app") is TRUE. The
 * isEnd flag carries that distinction; forget it and every prefix of every word
 * becomes a phantom member.
 *
 * CHILDREN: array[26] vs HashMap — the classic trade said out loud:
 *   - array[26]: O(1) hop, cache-friendly, but 26 slots ALLOCATED per node even
 *     when 1 is used (lowercase-only assumption is part of the contract — say it).
 *   - HashMap<Character,Node>: pays only for edges that exist, handles unicode,
 *     but boxing + hashing per hop. For LC-style lowercase inputs, array wins.
 *
 * COUNTS, NOT JUST FLAGS: storing passCount (words THROUGH this node) and
 * endCount (words ENDING here) upgrades the trie from membership to analytics:
 * countWordsStartingWith(prefix) = passCount at the prefix node — O(k), no DFS.
 * (endCount also makes duplicates and deletion honest; delete = decrement along
 * the path, which this file includes because interviews always ask.)
 *
 * REPO BRIDGE (HLD H24, typeahead): the trie is the BUILD-time tool, not the
 * query-time one. At 100k QPS you don't walk a trie per keystroke — you FLATTEN
 * it: precompute top-K per prefix into a KV store (H24's fan-out-on-write trade).
 * The trie's job is to make that offline flatten cheap; serving reads the
 * flattened map. Same shape as insights: derive at write/build time, read cheap.
 *
 * Complexity: insert/search/startsWith/countPrefix all O(k) (k = word length);
 * memory O(total chars * 26 slots) for the array variant — the honest cost.
 */
public class Trie {

    private static final class Node {
        final Node[] child = new Node[26];
        int passCount; // words whose path goes THROUGH this node (incl. ending here)
        int endCount;  // words ENDING exactly here (0/1 if set-semantics, >1 = multiset)
    }

    private final Node root = new Node();

    public void insert(String word) {
        Node cur = root;
        for (int i = 0; i < word.length(); i++) {
            int c = word.charAt(i) - 'a';
            if (cur.child[c] == null) cur.child[c] = new Node();
            cur = cur.child[c];
            cur.passCount++;
        }
        cur.endCount++;
    }

    /** Walk to the node for s, or null if the path dies. Shared by all reads. */
    private Node walk(String s) {
        Node cur = root;
        for (int i = 0; i < s.length(); i++) {
            cur = cur.child[s.charAt(i) - 'a'];
            if (cur == null) return null;
        }
        return cur;
    }

    public boolean search(String word) {
        Node n = walk(word);
        return n != null && n.endCount > 0; // THE trap: node existing != word ending
    }

    public boolean startsWith(String prefix) {
        Node n = walk(prefix);
        return n != null && n.passCount > 0; // passCount>0 guards deleted paths
    }

    public int countWordsStartingWith(String prefix) {
        Node n = walk(prefix);
        return n == null ? 0 : n.passCount;
    }

    /**
     * Delete one occurrence. Returns false (and changes nothing) if absent —
     * the check-then-mutate order matters: decrementing counts for a word that
     * isn't there would corrupt every node on its path.
     */
    public boolean delete(String word) {
        if (!search(word)) return false;
        Node cur = root;
        for (int i = 0; i < word.length(); i++) {
            cur = cur.child[word.charAt(i) - 'a'];
            cur.passCount--;
        }
        cur.endCount--;
        return true;
    }

    /** Collect up to limit words under prefix (DFS) — the "autocomplete rung 1"
     *  that H24 replaces with a precomputed top-K at real scale. */
    public List<String> wordsWithPrefix(String prefix, int limit) {
        List<String> out = new ArrayList<>();
        Node n = walk(prefix);
        if (n != null) dfs(n, new StringBuilder(prefix), out, limit);
        return out;
    }

    private void dfs(Node n, StringBuilder path, List<String> out, int limit) {
        if (out.size() >= limit) return;
        for (int k = 0; k < n.endCount && out.size() < limit; k++) out.add(path.toString());
        for (int c = 0; c < 26; c++) {
            if (n.child[c] != null && n.child[c].passCount > 0) {
                path.append((char) ('a' + c));
                dfs(n.child[c], path, out, limit);
                path.deleteCharAt(path.length() - 1);
            }
        }
    }

    public static void main(String[] args) {
        // --- LC208 contract + THE trap ---
        Trie t = new Trie();
        t.insert("apple");
        assert t.search("apple");
        assert !t.search("app") : "node for 'app' exists on apple's path - isEnd must say NO";
        assert t.startsWith("app");
        assert !t.startsWith("apx");
        t.insert("app");
        assert t.search("app") : "now 'app' genuinely ends here";

        // --- counts: prefix analytics in O(k), no DFS ---
        t.insert("application");
        t.insert("banana");
        assert t.countWordsStartingWith("app") == 3;  // apple, app, application
        assert t.countWordsStartingWith("appl") == 2; // apple, application
        assert t.countWordsStartingWith("b") == 1;
        assert t.countWordsStartingWith("zz") == 0;

        // --- delete: decrement-along-the-path, absent = no-op ---
        assert !t.delete("apricot") : "absent delete must not corrupt path counts";
        assert t.countWordsStartingWith("ap") == 3 : "failed delete changed nothing";
        assert t.delete("apple");
        assert !t.search("apple");
        assert t.startsWith("appl") : "application still holds the path alive";
        assert t.countWordsStartingWith("app") == 2;
        assert t.delete("application");
        assert !t.startsWith("appl") : "passCount guard: dead path reports false";
        assert t.search("app") : "shorter word survives deletion of its extension";

        // --- autocomplete rung 1 (the thing H24 precomputes away) ---
        Trie ac = new Trie();
        for (String w : new String[] {"car", "card", "care", "cat", "dog"}) ac.insert(w);
        List<String> got = ac.wordsWithPrefix("ca", 10);
        assert got.size() == 4 && got.get(0).equals("car") : got.toString();
        assert ac.wordsWithPrefix("ca", 2).size() == 2 : "limit respected (top-K shape)";

        // --- scale: 20k generated words, O(k) reads stay O(k) ---
        Trie big = new Trie();
        for (int i = 0; i < 20_000; i++) {
            // base-26 encode i -> a..z word (length <= 4), prefixed to cluster
            StringBuilder sb = new StringBuilder("w");
            int v = i;
            do { sb.append((char) ('a' + (v % 26))); v /= 26; } while (v > 0);
            big.insert(sb.toString());
        }
        assert big.countWordsStartingWith("w") == 20_000;
        assert big.countWordsStartingWith("wa") > 0;

        System.out.println("Trie: ALL ASSERTS GREEN");
    }
}

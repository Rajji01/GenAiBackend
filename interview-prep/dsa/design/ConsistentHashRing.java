// Consistent hashing — the Shrayansh/C&C HLD staple, hand-rolled (§3-14 walk 22).
//
// THE PROBLEM: shard by hash(key) % N and adding one node remaps ~ALL keys
// (every key whose hash % changed — on average (N-1)/N of them). For a cache
// tier that's a full cold-start stampede; for sharded inventory it's a data
// migration of almost everything.
//
// THE IDEA: hash NODES and KEYS onto the same ring [0, 2^32). A key belongs
// to the first node clockwise from it. Adding/removing a node only moves the
// keys in ITS arc — ~1/N of the keyspace, nothing else.
//
// VIRTUAL NODES (the part juniors skip): with few physical nodes the arcs are
// wildly uneven (one node can own half the ring by luck). Give each node V
// replicas ("node#0".."node#V-1") on the ring: arcs average out (stddev falls
// ~1/sqrt(V)), and a heavier machine can simply get more vnodes (weighting).
//
// REPO BRIDGE: HLD.md H11 §8 — sharding ticketing inventory BY SHOW puts all
// of a show's seat rows (and their @Version lock) on one home; consistent
// hashing is how that home assignment survives adding shard #4 without
// remapping shows 1..3's data. Same math decides which Redis/cache node owns
// `avail:<showId>` in a client-sharded cache tier.
//
// Hash: FNV-1a 32-bit (deterministic, no deps — MD5/Murmur in real life).
// Ring: TreeMap<Integer(unsigned-compared), String> + ceilingEntry = the
// "first node clockwise" lookup in O(log R), R = total vnodes.
//
// Self-asserting main (run: javac ConsistentHashRing.java && java ConsistentHashRing):
//   1. deterministic lookup
//   2. balance with vnodes (no node owns > 2x fair share at V=200)
//   3. THE theorem: adding a node moves ONLY keys now owned by the new node
//      (nothing moved between old nodes), and the moved fraction is small
//   4. removing a node moves ONLY its own keys, each to the next arc
//   5. modulo sharding counter-example: node added -> most keys remap

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

public class ConsistentHashRing {

    private final TreeMap<Long, String> ring = new TreeMap<>(); // position -> physical node
    private final int vnodesPerNode;

    public ConsistentHashRing(int vnodesPerNode) {
        this.vnodesPerNode = vnodesPerNode;
    }

    public void addNode(String node) {
        for (int v = 0; v < vnodesPerNode; v++) {
            ring.put(hash(node + "#" + v), node);
        }
    }

    public void removeNode(String node) {
        for (int v = 0; v < vnodesPerNode; v++) {
            ring.remove(hash(node + "#" + v), node);
        }
    }

    /** First node clockwise from the key's position; wrap to the ring's start. */
    public String nodeFor(String key) {
        if (ring.isEmpty()) throw new IllegalStateException("empty ring");
        Map.Entry<Long, String> e = ring.ceilingEntry(hash(key));
        return (e != null ? e : ring.firstEntry()).getValue();
    }

    /** FNV-1a 32-bit, widened to long so plain long compares are "unsigned". */
    static long hash(String s) {
        int h = 0x811c9dc5;
        for (int i = 0; i < s.length(); i++) {
            h ^= s.charAt(i);
            h *= 0x01000193;
        }
        return h & 0xffffffffL;
    }

    // ---------------- self-asserting drill ----------------

    public static void main(String[] args) {
        int KEYS = 20_000;
        List<String> keys = new ArrayList<>();
        for (int i = 0; i < KEYS; i++) keys.add("show:" + i);

        // 1. deterministic
        ConsistentHashRing r = new ConsistentHashRing(200);
        r.addNode("A"); r.addNode("B"); r.addNode("C");
        for (String k : keys) assertTrue(r.nodeFor(k).equals(r.nodeFor(k)), "deterministic");

        // 2. balance with vnodes: nobody owns > 2x fair share
        Map<String, Integer> owned = count(r, keys);
        for (Map.Entry<String, Integer> e : owned.entrySet()) {
            assertTrue(e.getValue() < 2.0 * KEYS / 3, "balance " + e);
        }
        System.out.println("ownership A/B/C = " + owned);

        // 3. ADD node D: only keys that now land on D moved; old nodes never
        //    traded keys among themselves. Moved fraction is modest.
        Map<String, String> before = snapshot(r, keys);
        r.addNode("D");
        int moved = 0;
        for (String k : keys) {
            String now = r.nodeFor(k);
            if (!now.equals(before.get(k))) {
                moved++;
                assertTrue(now.equals("D"), "a moved key must move TO the new node, not between old ones");
            }
        }
        System.out.printf("add D: moved %d/%d (%.1f%%; fair share would be 25%%)%n",
                moved, KEYS, 100.0 * moved / KEYS);
        assertTrue(moved > 0 && moved < KEYS / 2, "add moves a bounded slice, not the world");

        // 4. REMOVE node D: exactly D's keys moved, each to some surviving node.
        Map<String, String> withD = snapshot(r, keys);
        r.removeNode("D");
        for (String k : keys) {
            String now = r.nodeFor(k);
            if (withD.get(k).equals("D")) {
                assertTrue(!now.equals("D"), "D's keys re-homed");
            } else {
                assertTrue(now.equals(withD.get(k)), "non-D keys MUST NOT move on D's removal");
            }
        }

        // 5. the modulo counter-example: 3 -> 4 nodes remaps ~75% of keys.
        int remapped = 0;
        for (int i = 0; i < KEYS; i++) {
            if (Math.floorMod(Long.hashCode(hash("show:" + i)), 3)
                    != Math.floorMod(Long.hashCode(hash("show:" + i)), 4)) remapped++;
        }
        System.out.printf("modulo sharding 3->4 nodes: remapped %d/%d (%.1f%%) - the disease%n",
                remapped, KEYS, 100.0 * remapped / KEYS);
        assertTrue(remapped > KEYS / 2, "modulo remaps most keys - that's why the ring exists");

        System.out.println("ALL ASSERTS GREEN - consistent hash ring behaves");
    }

    private static Map<String, String> snapshot(ConsistentHashRing r, List<String> keys) {
        Map<String, String> m = new HashMap<>();
        for (String k : keys) m.put(k, r.nodeFor(k));
        return m;
    }

    private static Map<String, Integer> count(ConsistentHashRing r, List<String> keys) {
        Map<String, Integer> m = new HashMap<>();
        for (String k : keys) m.merge(r.nodeFor(k), 1, Integer::sum);
        return m;
    }

    private static void assertTrue(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }
}

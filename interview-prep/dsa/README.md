# dsa/ — Data Structures & Algorithms track

**Pillar 4 of 4.** See [`../README.md`](../README.md) for the dual mandate.

**Why its own track:** DSA is the one pillar that does NOT fall out of the project naturally.
The platform teaches systems/GenAI/HLD/LLD by being built; DSA needs deliberate, separate reps.
So it runs as its own thread — pattern by pattern, a few problems each, with notes on the
*recognition trigger* ("when I see X, reach for Y"), not just the solution.

---

## How this track runs (the method)

1. **Pattern-first, not problem-count-first.** Learn the pattern's shape + when it applies, then
   solve 2–4 representative problems. Recognising the pattern in a disguised problem is the skill
   interviews test — not having memorised 500 solutions.
2. **Each solved problem gets a note:** the trigger ("sorted array + pair → two pointers"), the
   approach, complexity, and the gotcha that bit me. Code in the language I'll interview in
   (Java primary — it's the moat; Python where it's cleaner).
3. **One deposit per DSA walk** (rule §3-11 "small is fine"): either a new pattern's notes, or
   2–3 problems under a pattern already started. Rotation keeps it moving without cramming.
4. **Tie back where honest.** A few patterns *do* echo the project (sliding-window ↔ the rate
   limiter; graph/topo ↔ the saga/dispute state machines; heap ↔ a priority queue for the worker).
   Note the echo — it makes the pattern stick and gives an interview bridge from project to DSA.

---

## Pattern roadmap (tick as covered)

| # | Pattern | Repo echo (if any) | Problems solved | Status |
|---|---|---|---|---|
| 1 | Two pointers / sliding window | `rate_limiter.py` sliding window; chat memory cap = fixed window | 2 | started (#3 HitCounter, #15 LC3 variable window) |
| 2 | Hashing / frequency map (+ prefix sums) | `merchant_norm.canonicalize` (canonical-key grouping); dedup by event_id; running balance = prefix sum | 2 | started (#9 Group Anagrams, #16 Subarray Sum = K) |
| 3 | Binary search (on answer too) | threshold/cap tuning against an SLO (shape) | 2 | started (#7 Rotated Search + boundary template) |
| 4 | Stack / monotonic stack + deque | "next event that clears me" over a time series (stopped-charge shape); windowed extremum = rate-limiter skeleton with max instead of count | 2 | started (#8 Daily Temperatures, #28 Sliding Window Maximum) |
| 5 | Linked list | LRUCache's sentinel DLL; named-transition state machines avoid cycles structurally | 2 | started (#10 Reverse + Floyd cycle entry) |
| 6 | Trees / BST / traversal | recovery decision tree (shape only); "local checks pass, global invariant broken" = the walk-12 guard-order bug class | 3 | started (#17 Validate BST, #19 LCA ×2, #23 Trie) |
| 7 | Graphs (BFS/DFS/topo/union-find) | blast-radius reachability; state graphs avoid cycles by construction; Flyway = enforced topo order; BFS-as-clock; merchant canonical-merge = DSU | 4 | started (#12 Islands, #13 topo, #14 multi-source BFS, #27 Union-Find) |
| 8 | Heap / priority queue | bounded leaderboards (H14 worst-offenders panels); top-k alerts | 2 | started (#11 Kth Largest + stream variant) |
| 9 | Backtracking | choose/recurse/unchoose = the saga's do/compensate discipline; enumerate-vs-count = the /insights digest-vs-rows split | 1 | started (#20 Combination Sum) |
| 10 | Dynamic programming | retry budget = min-cost-to-terminal shape; sentinel discipline = null-not-fake-0 (`/stats`) | 3 | started (#18 Coin Change I+II, #22 House Robber I+II, #24 Word Break) |
| 11 | Intervals | seat-hold windows; load-shed cap = peak concurrency | 3 | started (#6 Merge Intervals + Meeting Rooms II, #25 Non-overlapping) |
| 12 | Greedy | retry budget / load-shed = greedy with an exchange argument; lease claim = monotone reachability | 3 | started (#21 Jump Game I+II, #25 activity selection, #26 Task Scheduler) — **ALL 12 PATTERNS NOW OPEN** |

**Suggested order:** 1 → 2 → 3 → 5 → 4 → 6 → 7 → 8 → 11 → 12 → 9 → 10
(high-frequency + foundational first; DP/backtracking last).

---

## Queued (from market signals — see JARVIS_CHAIN §2)
- ~~**Design an LRU cache, O(1) get+put**~~ ✅ solved 2026-10-25 → see the log below.

## Solved log (append as problems are done)

**#1 · [2026-10-25] LRU Cache (O(1) get+put)** — [`design/LRUCache.java`](design/LRUCache.java)
(compiled + self-asserting `main` run green)
- **Pattern:** design-a-data-structure — HashMap whose VALUES are doubly-linked-list nodes.
- **Trigger:** "O(1) get AND put" + "evict least-recently-used" ⇒ map for lookup, DLL for
  order; neither alone does both. Map-value-is-list-node is the whole trick.
- **Approach:** sentinel head/tail (no null checks), get = hit + move-to-head, put = update-
  or-insert-at-head, over capacity ⇒ evict `tail.prev` from list AND map.
- **Complexity:** O(1)/O(1), space O(capacity).
- **Gotchas pinned by the self-asserts:** (1) eviction must clean the MAP (Node stores key
  for this), (2) a GET refreshes recency, (3) updating an existing key never evicts,
  (4) sentinels kill the null-check zoo.
- **Repo echoes:** `model_router.py`'s unbounded client cache = this structure's missing
  capacity bound; H3's idempotency table = cache-without-eviction (its flagged TTL = this
  problem's policy, by time). Production twin to NAME after hand-rolling:
  `LinkedHashMap(cap, 0.75f, true)` + `removeEldestEntry`.

Solutions will live as `dsa/<pattern>/<problem>.java` (or `.py`) with the note inline at top.

**#2 · [2026-11-08] Top-K Frequent Elements (LC347)** — [`design/TopKFrequent.java`](design/TopKFrequent.java)
(compiled + self-asserting `main` run green — heap AND bucket variants)
- **Pattern:** top-k ⇒ **MIN-heap of size k** (the root is the weakest of the best-k; a
  newcomer only has to beat the root). O(n log k) — the answer when k << n or data streams.
- **The three-way ladder to recite:** sort-all O(n log n) → min-heap O(n log k) → bucket-sort
  by count O(n) (counts bounded by n). Name all three, then justify the heap for streaming /
  bounded memory.
- **Gotchas pinned by the self-asserts:** (1) MIN-heap not max (max-of-all is the complexity
  you were asked to beat), (2) evict only when size > k (off-by-one drops a winner — pinned by
  the late-arriving heavy-hitter case), (3) ties: LC accepts any; determinism needs a secondary
  key — say it unprompted.
- **Repo echoes:** THE insights question — "top merchants by count" (`/stats` category
  breakdown, walk-5 recurring view: SQL GROUP BY does the counting, this is its in-memory
  twin); walk-9 `display_name` is the tie-break rule made explicit ((count, alpha)).

**#3 · [2026-11-08] Design Hit Counter (LC362)** — [`design/HitCounter.java`](design/HitCounter.java)
(compiled + self-asserting `main` run green — deque AND circular-bucket variants)
- **Pattern:** sliding window over a time axis (pattern #1 opened) — "count events in the
  trailing W seconds" is the accounting half of every rate limiter.
- **The two designs to compare out loud:** (A) deque of timestamps — exact, O(1) amortized hit,
  evict-on-read; memory O(hits) = **unbounded under attack**. (B) circular buckets — two
  fixed arrays size W, index `sec % W`, a bucket whose stored second ≠ current is STALE
  (lapped) and reads 0 / resets on write; O(W) memory forever, second-granularity.
- **Gotchas pinned by the self-asserts:** (1) the LAP trap — t=700 lands in the same bucket as
  t=400 (`%300`); without the stored-second check you count ghost hits from the previous
  revolution; (2) boundary — window is `(t−W, t]`, an entry AT t−W is expired (`<=` in the
  evict); (3) my own caught-live bug: wrote an expectation forgetting t=1,2,3 had expired at
  t=400 — re-derive the window before asserting, same discipline as the tests.
- **Repo echoes:** `rate_limiter.py` IS variant A + a refusal check; Redis INCR+EXPIRE
  fixed-window limiters are variant B's granularity trade at scale; LLD.md Card 2's
  window-vs-bucket beat is this problem's design question wearing production clothes.

### 4 · Consistent Hash Ring — design/hand-rolled (§3-14 walk 22) — `design/ConsistentHashRing.java`
- **Pattern:** design-structure (TreeMap-as-ring; `ceilingEntry` = "first node clockwise", wrap to
  `firstEntry`). The HLD staple implemented instead of hand-waved.
- **The theorem the self-asserts PIN:** adding node D moves ONLY keys that now belong to D (not one
  key traded between old nodes — asserted per key), and removing D re-homes ONLY D's keys. The
  counter-example runs in the same main: `hash % 3 → % 4` remapped **74.8%** of 20k keys; the ring
  moved 10.9%.
- **Virtual nodes:** each physical node gets V ring positions; arcs even out ~1/√V and weighting =
  more vnodes. **Honest caught-live lesson:** at V=200 with FNV-1a over short labels ("A#0"…)
  ownership was still skewed (A=50.8%, inside the asserted 2× bound but ugly) — weak bit-mixing on
  similar strings; real rings use MD5/Murmur exactly for this. The assert bound (2× fair share) is
  itself the honest statement of what vnodes do and don't buy.
- **Repo echoes:** HLD.md H11 §8 — shard ticketing inventory BY SHOW (a show's seat rows + their
  `@Version` lock need ONE home; the ring is how shard #4 joins without remapping shows 1–3), and
  client-sharded cache tiers (`avail:<showId>` → which Redis node).

### 5 · Bloom Filter — design/hand-rolled (§3-14 walk 23) — `design/BloomFilter.java`
- **The contract to recite:** "definitely NOT present" guaranteed, "present" = probably. False
  negatives NEVER (one unset bit is PROOF of absence), false positives tunable. Delete impossible
  (shared bits) → counting bloom (~8× memory) is the fix's name.
- **Tuning formulas pinned by asserts:** m = −n·ln p/(ln 2)², k = (m/n)·ln 2 → n=1M @ 1% ≈ 1.2 MB +
  k=7 (vs 100+ MB HashSet — the sales pitch). K hashes from TWO (Kirsch–Mitzenmacher h1+i·h2, h2
  forced odd so it cycles the ring).
- **Run result:** 50k inserts → ZERO false negatives (asserted per key); measured FP 0.502% vs
  designed 1% (BitSet rounds m up — measured BETTER than design is the expected direction); the
  assert also demands fp>0 (a 0-FP reading at this load = broken measurement, not a perfect filter).
- **Repo echoes:** notification dedup-by-event_id at scale — bloom in front makes "definitely new"
  (99.5% here) skip the SELECT; FP = one wasted SELECT, FN = impossible = no duplicate sneaks past.
  Same shape: username-taken, URL-crawled, SSTable pre-checks.

**#6 · [2026-11-12] Merge Intervals (LC56) + Meeting Rooms II (LC253)** — [`intervals/MergeIntervals.java`](intervals/MergeIntervals.java)
(compiled + self-asserting `main` run green — pattern #11 opened)
- **Trigger:** "overlapping ranges" / "how many simultaneous" / "free slots" ⇒ **sort by start,
  one linear walk**. Then two shapes: MERGE as you walk (union) or COUNT concurrent opens (sweep).
- **merge():** overlap iff `next.start <= curEnd`; extend with `max(curEnd, e)`.
  **minRooms():** sort `starts[]` and `ends[]` separately, two pointers; answer is the PEAK of the
  running count, not the final value.
- **Gotchas pinned by the self-asserts:** (1) input is NOT sorted — the sample passes without the
  sort, hidden cases don't; (2) touching `[1,4],[4,5]` DOES merge (`<=`, say the assumption out
  loud); (3) contained `[1,10],[2,3]` — `max()` or the end shrinks; (4) rooms tie: a meeting ending
  at t frees its room BEFORE one starting at t (`end <= start` → free first), else back-to-back
  wrongly needs 2 rooms.
- **Repo echoes:** "do two holds on this seat overlap?" is merge()'s predicate (inventory hold
  windows); Meeting Rooms II IS "peak concurrent in-flight" — the number the load-shed caps
  (narration H4's 8, booking's 16) are sized against.

**#7 · [2026-11-14] Search in Rotated Sorted Array (LC33) + the boundary template (LC278/LC875 shape)** — [`binarysearch/RotatedSearch.java`](binarysearch/RotatedSearch.java)
(compiled + self-asserting `main` run green — pattern #3 opened)
- **Trigger A (LC33):** "sorted but rotated" ⇒ at any mid, **one half is always a normal sorted
  run** — decide which (compare `nums[lo] <= nums[mid]`), range-check the target against THAT
  half, discard the other. One pass, O(log n), no find-the-pivot pre-step.
- **Trigger B (the bigger skill):** the answer-space is a **monotonic predicate** [F,F,T,T] ⇒
  binary search the BOUNDARY, not a value: `while (lo < hi)` with `hi = mid` on T (keep the
  candidate) / `lo = mid + 1` on F; `lo` IS the answer, no end-of-loop ±1 patching. First bad
  version, ship-capacity, Koko speed, integer sqrt — all this one template.
- **Gotchas pinned by the self-asserts:** (1) THE equality trap — `nums[lo] <= nums[mid]` must
  treat `lo == mid` as "left sorted" (pinned by `[3,1]`); (2) overflow-safe `lo + (hi-lo)/2`;
  (3) the none-true case returns the `hi+1` sentinel, asserted; (4) **self-caught while
  writing:** asserted Koko's answer from memory with the wrong h (6 vs the canonical 8) —
  the run failed, the fix was doing the ceil-div arithmetic by hand. Re-derive, don't recall.
- **Repo echoes:** the boundary template is exactly how you'd tune the semantic-cache cosine
  threshold or a load-shed cap against an SLO — feasibility ("p99 < 2s at cap C") is monotonic
  in C, so binary-search the cap and measure per probe.

**#8 · [2026-11-15] Daily Temperatures (LC739, monotonic stack)** — [`stacks/DailyTemperatures.java`](stacks/DailyTemperatures.java)
(compiled + self-asserting `main` run green — pattern #4 opened)
- **Trigger:** "for each element, the NEXT greater/smaller to the right/left" ⇒ one pass + a
  stack kept monotonic. The stack holds **indices** of elements still waiting for their answer;
  each new element pops everyone it answers.
- **The complexity sentence to say unprompted:** the nested-looking while is O(n) amortized —
  every index is pushed once and popped at most once. Without this sentence the interviewer
  hears O(n²).
- **Gotchas pinned by the self-asserts:** (1) indices not values (the answer is a DISTANCE);
  (2) strict comparison — equal temps wait together (`[80,80,85] → [2,1,0]`); (3) leftovers =
  0 by initialization, no cleanup loop; (4) the all-decreasing and V-shaped inputs exercise
  the never-answered and burst-pop extremes.
- **Repo echoes:** "next event that clears me" over a time series (per-payee: the next sighting
  that un-flags a stopped-charge); the histogram variant (LC84) is the capacity-planning cousin.

**#9 · [2026-11-15] Group Anagrams (LC49, canonical-key hashing)** — [`hashing/GroupAnagrams.java`](hashing/GroupAnagrams.java)
(compiled + self-asserting `main` run green — pattern #2 opened, BOTH key variants)
- **Trigger (bigger than the problem):** "group things equivalent under a transformation" ⇒ design
  a **canonical key** where `canon(a)==canon(b) ⇔ same group`, then one HashMap pass. The skill
  interviews test is choosing canon(), not writing the loop.
- **The two keys + the trade:** sorted-chars (O(L log L), any alphabet, debugger-readable) vs
  26-count signature (O(L), alphabet-locked). **THE TRAP pinned by an assert:** concatenating
  counts WITHOUT a separator collides (`[1,11]` and `[11,1]` both print "111") — the separator IS
  the correctness.
- **Repo echo (shipped, in anger):** `merchant_norm.canonicalize()` is this exact pattern —
  "Swiggy"/"SWIGGY Ltd" → one key so insights group one payee; too-aggressive canon() = the
  false-merge bug (same class as the missing separator); keys are for GROUPING, `display_name()`
  returns a real spelling (this solution likewise returns original words, never keys).

**#10 · [2026-11-15] Reverse Linked List (LC206) + Cycle Entry (LC141/142, Floyd)** — [`linkedlist/ReverseAndCycle.java`](linkedlist/ReverseAndCycle.java)
(compiled + self-asserting `main` run green — pattern #5 opened)
- **Reverse:** the prev/cur/next three-pointer walk; invariant = "left of cur is reversed, prev
  is its head"; save `next` BEFORE the flip; **the trap: return `prev`, not the null `cur`**.
- **Floyd:** slow×1/fast×2 meet iff cycle (fast gains exactly 1/step inside the cycle — can't
  jump over); **phase 2 = the separator:** reset to head, both walk ×1, meet AT the entry
  because `2(a+b) = a+b+kc ⇒ a = kc−b` — say the algebra, don't just recite the trick.
  Self-loop + single-node edges asserted.
- **Repo echoes:** LRUCache's sentinel DLL (the null-check-zoo killer) is the practical
  linked-list lesson already shipped; cycle detection = "does this state graph loop?" — the
  dispute machine avoids it structurally (named transitions, terminal-sticky).

**#11 · [2026-11-21] Kth Largest — array (LC215) + stream (LC703)** — [`heap/KthLargest.java`](heap/KthLargest.java)
(compiled + self-asserting `main` run green — pattern #8 opened)
- **The move:** MIN-heap of size k for LARGEST (root = the weakest of the best-k = the answer /
  the eviction candidate). O(n log k), streaming-friendly, bounded memory. Say the alternative
  unprompted: **quickselect** is O(n) avg / O(n²) worst, in-place, NOT streaming — heap wins on
  streams or k << n; quickselect wins one-shot in-memory.
- **LC703's insight:** the heap IS the answer-state — `add()` pushes, trims, peeks; no
  recomputation per query.
- **Traps pinned by asserts:** min-heap-for-largest (polarity), trim AFTER offer (pre-trim drops
  a late winner — `[1,2,3,100], k=1`), duplicates are positional not distinct (`[5,5,4]` k=2 → 5).
- **Repo echoes:** "alert when a value enters the top-k" (p99-ish tracking without sorting the
  world); H14's worst-offenders panel = a bounded leaderboard = this structure.

**#12 · [2026-11-21] Number of Islands (LC200, flood-fill BFS)** — [`graphs/NumberOfIslands.java`](graphs/NumberOfIslands.java)
(compiled + self-asserting `main` run green — pattern #7 opened)
- **Trigger:** "connected components in a grid" ⇒ scan; unvisited land = NEW component; flood-fill
  it so it never recounts. BFS over recursive DFS **and say why unprompted**: DFS depth = island
  size (a 300×300 all-land grid ≈ 90k frames = StackOverflow; the 200×200 all-land case is asserted).
- **Traps pinned:** mark **when ENQUEUED** not when dequeued (else a cell enters the queue from two
  neighbors — duplicate work, exploding queue); `boolean[][] seen` instead of mutating the caller's
  grid (asserted: counting twice gives the same answer); diagonals don't connect (`101/010/101` = 5).
- **Repo echoes:** flood-fill = "blast radius" made literal (from this seed, what's reachable?);
  BFS-with-frontier is the base of every shortest-path variant (rotten oranges, word ladder).

**#13 · [2026-11-22] Course Schedule I+II (LC207/210, topological sort — Kahn's BFS)** — [`graphs/CourseSchedule.java`](graphs/CourseSchedule.java)
(compiled + self-asserting `main` run green — pattern #7 second entry: dependency ordering)
- **Trigger:** "order tasks so prerequisites come first" / "cycle in a DIRECTED graph" ⇒ topo sort.
  Kahn's over 3-color DFS **and say why**: the cycle answer falls out FREE (emitted < n ⇒ cycle) and
  there's no recursion to overflow (10k-chain asserted).
- **The invariant:** a node enters the queue only at indegree 0 — every prereq already emitted; the
  queue holds READY work. This is literally a build-system/DAG-scheduler loop.
- **Traps pinned:** edge DIRECTION (`[a,b]` = b→a — asserted on an asymmetric chain, not a symmetric
  case a flipped edge would pass); cycle = emitted-count < n, NOT "queue empty" (it always empties);
  duplicate edges count up and down symmetrically; prereq-free nodes still emitted; self-loop = the
  1-node cycle.
- **Repo echoes:** Flyway V1→V2→V3 = enforced topo order (append-only graph); P6 state machine avoids
  cycles BY CONSTRUCTION (cheaper than detecting); compose `depends_on: service_healthy` = Kahn's
  queue with health as the indegree-0 signal.

**#14 · [2026-11-22] Rotting Oranges (LC994, multi-source BFS + level counting)** — [`graphs/RottenOranges.java`](graphs/RottenOranges.java)
(compiled + self-asserting `main` run green — pattern #7 third entry: BFS as a CLOCK)
- **Trigger:** "spreads simultaneously from MANY sources, how many steps?" ⇒ seed the queue with ALL
  sources at tick 0; the frontier IS the clock. One O(V) pass vs O(sources×V) of per-source BFS.
  (01-Matrix LC542 = same template, distances instead of minutes.)
- **Traps pinned:** minutes = LEVELS via size-snapshot, counted only when something ROTS (the lone
  `{2,1}` = 1 not 2); unreachable fresh ⇒ -1 via an up-front fresh COUNT (never re-scan per tick);
  zero fresh ⇒ 0 before any traversal; rot ON enqueue; the `{2,1,1,1,2}` = 2-not-4 assert IS the
  multi-source point; 200×200 open grid asserts levels = Manhattan distance.
- **The ownership beat:** in-place mutation is the TRAP in Islands but the TOOL here — the grid IS
  the infection state, so the mutation carries the answer's own semantics. Know why the same move flips.
- **Repo echoes:** the lease rule inverted (N replicas' sweeps = unwanted multi-source; the lease makes
  one source per tick); "minutes to fully rotten" = the queue-depth drain drill in graph clothing.

**#15 · [2026-11-22] Longest Substring Without Repeating Chars (LC3, variable sliding window)** — [`strings/LongestUniqueSubstring.java`](strings/LongestUniqueSubstring.java)
(compiled + self-asserting `main` run green — pattern #1 second entry: the variable-size template)
- **Trigger:** "longest/shortest contiguous run satisfying a constraint" ⇒ right expands every step,
  left repairs only on violation; O(n) because both pointers move only FORWARD.
- **Traps pinned:** `left = max(left, lastIndex+1)` — the **"abba" kill-case** (without max, left jumps
  BACK and resurrects a duplicate inside the window); window length computed AFTER repair; last-INDEX
  map = O(1) jump vs seen-set crawl (both amortized O(n) — know both); 100k-char scale assert.
- **Repo echoes:** `rate_limiter.py` IS this repair loop over timestamps; chat memory cap N=6 = the
  fixed-size twin with the same eviction honesty (what leaves the window is gone — summarize-or-lose).

**#16 · [2026-11-22] Subarray Sum Equals K (LC560, prefix sum + hashmap)** — [`arrays/SubarraySumEqualsK.java`](arrays/SubarraySumEqualsK.java)
(compiled + self-asserting `main` run green — prefix-sum pattern opened under #2)
- **Trigger:** "count contiguous subarrays summing to k" with NEGATIVES possible — negatives
  structurally break the sliding window (no monotonicity), which is the question behind the question.
  Identity: sum(i..j) = prefix[j] − prefix[i−1] ⇒ count earlier prefixes equal to (prefix − k).
- **Traps pinned:** seed `{0:1}` (whole-array matches die without it); map stores COUNTS
  (`[0,0,0]`,k=0 = 6); count BEFORE insert (no zero-length self-match).
- **Live-caught lesson (the assert failed first run):** at 100k alternating ±1 the COUNT overflows
  int (~2.5e9 pairs) and went NEGATIVE — the answer can be quadratic in n even when the algorithm is
  O(n); return long when counting pairs at scale. Final assert = the closed form C(m,2)+C(m+1,2).
- **Repo echoes:** running balance over a transaction timeline IS a prefix sum; H15's
  precomputed-aggregates rung = the same "pay once, answer range queries O(1)" instinct.

**#17 · [2026-11-22] Validate BST (LC98, bounds window + iterative inorder)** — [`trees/ValidateBST.java`](trees/ValidateBST.java)
(compiled + self-asserting `main` run green — pattern #6 (trees) opened)
- **Trigger:** anything resting on the BST ORDERING invariant. The invariant is about the whole
  SUBTREE, not the child — **the classic wrong answer (kept in the file as `childOnlyCheck` and
  asserted to PASS the killer case `[5,4,6,null,null,3,7]`)** checks only parent/child pairs.
- **The two canonical fixes:** (A) carry a (lo,hi) window down the recursion — an ancestor's
  constraint NARROWS, never resets (the sliding-window repair rule in tree clothing); (B) inorder
  is strictly increasing — keep `prev`, fail on `prev >= cur`.
- **Traps pinned:** `long` bounds (an `Integer.MIN_VALUE` node makes int sentinels ambiguous —
  single-extreme-node cases asserted); duplicates invalid under the STRICT contract (say the
  assumption; one `<` changes it); **depth hazard said unprompted** — inorder done ITERATIVELY
  because a 100k right-skewed chain (sorted inserts, the realistic degenerate) StackOverflows
  recursion; asserted at 100k incl. a deep corruption caught.
- **Repo echoes:** "every local transition looked legal, the GLOBAL rule was broken" = the walk-12
  payment guard-order bug class; the narrowing window = constraints compose downward, exactly how
  the dispute machine's named transitions keep illegal states unconstructible.

**#18 · [2026-11-22] Coin Change I+II (LC322/LC518, unbounded knapsack)** — [`dp/CoinChange.java`](dp/CoinChange.java)
(compiled + self-asserting `main` run green — pattern #10 (DP) opened; greedy kept as the counter-example)
- **Trigger:** min/ways to reach a target by REUSABLE choices where greedy has no exchange
  argument. **The greedy-fails asserts:** `{1,15,25}` amount 30 — greedy 6 coins, DP 2 (15+15);
  `{1,3,4}` amount 6 — greedy 3, DP 2. US-coin intuition is a trap (that system is canonical).
- **Traps pinned:** sentinel = `amount+1`, NOT `Integer.MAX_VALUE` (+1 overflows negative and
  silently wins every min — the walk-55 "-1, not 0, not a gap" rule in DSA clothes: unreachable
  stays distinct from cheap); extend only REACHABLE states; dp[0]=1 for ways (the `{0:1}` seed
  of #16 again); **LC518 loop order IS the semantics** — coins outer = combinations (4), amount
  outer = permutations (9), asserted on `{1,2,5}`/5; ways counts explode → `long` (fib(81)
  asserted exactly — #16's overflow lesson pre-applied).
- **The state-space sentence to say unprompted:** this is BFS on the amounts-graph with coins as
  edges; DP is its memoized form, BFS levels = coin count (ties #14's BFS-as-clock).
- **Repo echoes:** retry budgets = min-cost-to-terminal; threshold sweeps = evaluating a 1-D
  state table; sentinel discipline = `/stats` null-not-fake-0.0.

**#19 · [2026-11-22] Lowest Common Ancestor — BST (LC235) + general (LC236)** — [`trees/LowestCommonAncestor.java`](trees/LowestCommonAncestor.java)
(compiled + self-asserting `main` run green — pattern #6 second entry; both variants cross-checked on every pair)
- **The beat of carrying both:** what the ordering invariant BUYS — BST = an O(h)/O(1) iterative
  WALK (both smaller → left, both bigger → right, else the split point IS the answer; depth-safe,
  100k-skew asserted); general tree = O(n) post-order (null / found / split) — without ordering
  you must be prepared to touch everything.
- **Traps pinned:** a node is its OWN ancestor (p-parent-of-q asserted); first-match-wins — don't
  descend past a match; **the honesty limit asserted:** LC236 returns p when q is ABSENT (can't
  distinguish "q under p" from "q missing") — say the both-exist assumption or offer count-both.
- **Follow-ups to name (not build):** parent pointers → LC160 two-path intersection; many queries
  on a static tree → binary lifting / Euler tour + RMQ.
- **Repo echoes:** "the invariant routes the search" = H18's shard key (the key names the shard —
  never ask both); LCA over a migration graph = the last common schema expand/contract protects.

**#20 · [2026-11-22] Combination Sum (LC39, backtracking)** — [`backtracking/CombinationSum.java`](backtracking/CombinationSum.java)
(compiled + self-asserting `main` run green — pattern #9 opened; BOTH buggy variants kept and asserted)
- **Trigger + the card's whole point:** "return ALL the ways" — #18's twin with the question
  flipped, and the flip changes the tool: **count/optimize → DP table; enumerate the list →
  backtracking** (output can be exponential; no table saves you — walk the tree and prune).
  Agreement asserted: `{1,2,5}`/5 → 4 results = the DP count.
- **The three traps, each asserted via a kept counter-example:** (1) **aliasing** — record a COPY;
  the no-copy variant returns the right NUMBER of slots, all drained to empty by unchoose;
  (2) **start-index IS the dedup** — loop-from-0 enumerates permutations (`{1,2}`/5: 8 vs 3,
  asserted); non-decreasing generation needs no Set hacks; (3) forgotten UNCHOOSE leaks the path
  into siblings (the remove = the tree walk's rollback).
- **Complexity honesty:** output-sensitive, worst-case exponential — never quote O(n); sorting +
  break-prune kills dead subtrees, doesn't change the bound.
- **Repo echoes:** choose/recurse/unchoose = saga do/compensate (every exit restores entry state);
  enumerate-vs-count = digest COUNTS in SQL vs materialized rows bounded by Card-13 caps.

**#21 · [2026-11-22] Jump Game I+II (LC55/LC45, greedy)** — [`greedy/JumpGame.java`](greedy/JumpGame.java)
(compiled + self-asserting `main` run green — pattern #12 opened: **all 12 roadmap patterns now
have a run-verified entry**)
- **Trigger:** a choice's benefit is an INTERVAL of next positions — the best interval swallows
  the rest, so greedy gets an **exchange argument**. The card's beat is the CONTRAST with #18:
  Coin Change's big coin can STRAND you (non-monotone), Jump Game's extra fuel never hurts
  (reachability monotone in `farthest`) — demand the exchange argument before trusting greedy;
  "it passed the sample" is not one.
- **LC45 = #14's BFS-as-a-clock WITHOUT the queue:** levels are contiguous index ranges, so
  `curEnd`/`farthest` (two ints) replace the frontier; crossing `curEnd` = one more jump.
- **Traps pinned:** single-element = 0 jumps (the loop bound `i < n-1` kills the jump-off-the-end
  +1 bug); `i > farthest` is the strand check, NOT `nums[i]==0` (`[2,0,0]` true vs `[1,1,0,1]`
  false); farthest-REACH beats biggest-VALUE; level boundary updates only AT `curEnd` (mid-scan
  update merges BFS levels — `[1,2,2]`=2 asserted); 100k all-ones (n−1) + giant-first-hop (1).
- **Repo echoes:** retry/backoff budgeting = greedy with a whitelist-guaranteed exchange argument;
  the lease's greedy-claim-TTL-frees works for the same monotone reason; "demand the exchange
  argument" = §3-7 applied to algorithms.

**#22 · [2026-11-22] House Robber I+II (LC198/LC213, 2-state DP + the circular case-split)** — [`dp/HouseRobber.java`](dp/HouseRobber.java)
(compiled + self-asserting `main` run green — pattern #10 second entry; greedy counter-example KEPT and asserted)
- **Trigger:** maximize a sum where picking forbids neighbors. The state-design rule to say:
  **the table's width = how far the recurrence reaches back** — dp[i] looks back 2, so two rolling
  ints replace the array; O(n) space is a failure to read your own recurrence.
- **LC213's trick = break the cycle, don't solve it:** any valid plan skips house 0 OR house n−1 →
  two LINEAR runs on slices, max of both. Divergence made visible: `[2,1,1,2]` = 4 linear, 3
  circular. Edges asserted: n=1 (slices would be empty — special-case), n=2, all-equal ring.
- **Greedy asserted to FAIL:** `[4,5,4]` — take-the-max grabs 5, kills both 4s (5 vs DP's 8); and
  asserted to get LUCKY elsewhere ("luck is not an argument") — the #21 exchange-argument test
  applied and failing (taking a house changes both neighbors, non-monotone).
- **Scale:** 1M alternating 1/100, closed-form assert, O(n)/O(1).
- **Repo echoes:** case-split-to-reuse-the-linear-solver = the outbox move (remove the cycle —
  dual write — rather than solving it); exclusive-neighbor shapes = seat adjacency holds.

**#23 · [2026-11-27] Implement Trie / Prefix Tree (LC208 + LC1804 prefix counts)** — [`design/Trie.java`](design/Trie.java)
(compiled + self-asserting `main` run green first try — design family #6)
- **Trigger:** "starts with" / "prefix" / autocomplete — a HashMap answers exact membership in
  O(1) but must scan EVERY key for a prefix question; a trie makes the prefix the ADDRESS:
  every operation O(k) in the word's length, independent of corpus size.
- **THE trap asserted:** node-exists ≠ word-ends — insert "apple" and the "app" node exists on
  the path, but `search("app")` must be FALSE while `startsWith("app")` is TRUE (`endCount`
  carries the distinction; forget it and every prefix becomes a phantom member).
- **Counts, not flags:** `passCount`/`endCount` per node upgrade membership → analytics:
  `countWordsStartingWith` = one O(k) walk, no DFS; delete = check-THEN-decrement along the path
  (absent-delete asserted a no-op — mutating first would corrupt every node on the path);
  `passCount > 0` guard keeps deleted paths honestly dead while shorter words survive.
- **Children trade said out loud:** array[26] (O(1) hop, cache-friendly, 26 slots allocated,
  lowercase contract) vs HashMap (sparse-friendly, unicode, boxing per hop) — LC inputs → array.
- **Repo bridge (HLD H24):** the trie is the BUILD-time tool, not the query-time one — at real
  QPS you flatten it to precomputed top-K per prefix in a KV store; `wordsWithPrefix(limit)` is
  rung-1 autocomplete, kept to show exactly what H24 precomputes away. 20k-word scale assert.

**#24 · [2026-11-27] Word Break (LC139, DP on prefixes)** — [`dp/WordBreak.java`](dp/WordBreak.java)
(compiled + self-asserting `main` run green — DP pattern third entry; the blowup PROVEN, not claimed)
- **Trigger:** "can this string be segmented from a dictionary?" — a decision over all
  segmentations. The state-design sentence (#22's rule): dp[i] = "can the PREFIX s[0..i) be
  segmented" — the only thing the future needs from the past is "is this cut reachable?",
  HOW you reached it is irrelevant → exponential paths collapse into n+1 booleans.
- **The blowup asserted with a counter:** naive recursion on "a"×22+"b" with {a,aa,aaa} =
  **900,140 calls** (measured in the main, not quoted from a blog); the DP does ≤ n·maxLen
  probes for the same answer. Greedy longest-match counter-example KEPT and asserted
  ("goalspecial"/{goals,go,goal,special} — "goals" strands "pecial"; #21 discipline).
- **Traps pinned:** dp[0]=true is the SEED (empty prefix), not a hack; inner scan bounded by
  the LONGEST dict word (O(n²) → O(n·maxLen), earned at a 10k-char assert); Set-not-List for
  probes (#9's hashing lesson); answer lives at CUTS, not characters.
- **Named, not built:** LC140 (all segmentations) = enumeration → backtracking (#20's
  count-vs-enumerate split) with dp[] as the dead-suffix pruner; the #23 trie as the dict
  probe when the dictionary is huge and prefix-heavy (one forward walk per cut).
- **Repo echo:** cut positions over a string = chunk boundaries over a document — chunker.py
  is LICENSED to be greedy (overlap-tolerant), word break is not (exact segmentation): knowing
  when greedy is licensed is the exchange-argument discipline.

**#25 · [2026-11-28] Non-overlapping Intervals (LC435, activity selection)** — [`intervals/NonOverlappingIntervals.java`](intervals/NonOverlappingIntervals.java)
(compiled + self-asserting `main` ALL GREEN first run — feeds BOTH intervals (3rd) and greedy (2nd))
- **The flip:** "minimum removals" = n − "maximum kept" — and maximum-compatible-intervals is
  textbook ACTIVITY SELECTION, the one greedy whose exchange argument is clean enough to say
  in full: sort by END, keep the earliest-ending compatible interval; swapping any optimal
  choice X for the earlier-ending E can never block anything X admitted, so greedy ties optimal.
- **The trap asserted, both ways (#21 discipline):** sort-by-START keeps `[1,100]` and evicts
  three compatible intervals (3 removals vs the correct 1 — the giant blocks everything), AND
  it AGREES on an easy case — luck is not an argument; a strategy being right somewhere proves
  nothing. Touching ≠ overlapping (`start >= lastEnd`, LC435's contract) pinned too.
- **Never update lastEnd to a later end on conflict** — keeping the earliest end open IS the
  strategy; nested intervals resolve to the shorter one automatically. 200k-interval scale
  assert with a closed-form answer (+ the every-interval-doubled variant = exactly n removals).
- **Repo echo:** seat-hold windows are intervals; "which holds to reject to keep the calendar
  conflict-free" is this problem — and the walk-16 lease design dodges the whole class by
  refusing overlaps at INSERT time, so no one computes a minimal eviction set at 3am.

**#26 · [2026-12-31] Task Scheduler (LC621, greedy + heap)** — [`greedy/TaskScheduler.java`](greedy/TaskScheduler.java)
(compiled + self-asserting `main` run green first try — greedy row → 3 entries)
- **Two solutions that must agree:** the O(n) frame FORMULA `(maxFreq−1)·(n+1) + tiesAtMax`
  vs the honest heap+cooldown-queue SIMULATION — cross-checked on every case including a
  10k skewed input (the #25 discipline: luck is not an argument; a clever closed form earns
  trust by agreeing with the simulation it replaces).
- **THE trap asserted:** forgetting `max(formula, tasks.length)` — on dense inputs (8 task
  types × 3, n=2) the frames all fill, no idle is ever needed, and the formula alone
  under-reports (6 vs 24). Dense-case = the classic wrong submission.
- **Simulation beats:** max-heap = "spend the heaviest hitter while you can" (same exchange
  argument as #11's min-heap eviction); the cooldown deque is FIFO by park-time so one
  `peekFirst` per tick suffices; `readyAt = tick + n + 1` off-by-one pinned by the A×4/n=3
  → 13 case.
- **Repo bridge:** the cooldown queue IS a per-task-type rate limiter — `readyAt` is the
  token-refill instant (`token_bucket.py` / the Redis Lua bucket); "scheduler with cooldown"
  questions are rate-limiter questions wearing a CPU hat.

**#27 · [2027-01-01] Union-Find / DSU (LC323 components + LC684 redundant connection)** —
[`graphs/UnionFind.java`](graphs/UnionFind.java) (compiled + self-asserting `main` ALL GREEN
first run — graphs row → 4 entries; the pattern's union-find half finally opened)
- **Name BOTH optimizations:** path compression (two-pass iterative find — asserted that a
  hand-built 10-deep chain's leaf points DIRECTLY at the root after one find) + union by
  size (smaller root hangs under bigger — asserted via the size table). Together = inverse-
  Ackermann ≈ O(1) amortized; 200k-node chain + a find on every node finishes instantly.
- **T1 asserted:** component count decrements ONLY on a successful union — duplicate and
  same-component edges must not shrink it (`{0,1}` thrice + a closing edge still = 1, not
  negative nonsense). `union()` returning boolean IS the contract.
- **T2 asserted:** LC684 returns the FIRST edge whose endpoints already share a root (the
  cycle-CLOSER in input order), not "any cycle edge" — `{1,4}` case pinned.
- **DSU vs BFS/DFS said out loud:** static one-shot reachability → BFS/DFS simpler; edges
  STREAMING in or queries interleaved with merges → DSU is the online answer.
- **Repo bridge:** `merchant_norm`'s canonical-key merge is union-find in disguise (Accounts
  Merge LC721: emails = nodes, accounts = edges); walk-9's bug ("Swiggy"(2) + "SWIGGY Ltd"(2)
  both dying under `HAVING >= 4` before uniting) = aggregating BEFORE the union step.

**#28 · [2027-01-02] Sliding Window Maximum (LC239, monotonic DEQUE)** —
[`stacks/SlidingWindowMaximum.java`](stacks/SlidingWindowMaximum.java) (compiled + self-asserting
`main` ALL GREEN first run — 200 randomized cases brute-checked, 200k/k=1000 in 17ms; stacks
row -> 2 entries, the pattern's deque half opened)
- **The shape to recite:** "windowed max/min with enqueue-right AND expire-left" => a
  DECREASING deque of INDICES. New element kills weaker tail candidates (bigger AND newer =
  dies later, can never be beaten by them); front leaves only when its INDEX expires.
- **Why not a heap, said fully:** a heap can't evict the element that just left the window —
  you need (value,index) pairs + a stale-discard loop at the top, i.e. the deque's front-expiry
  done worse at log n per step. Monotonic deque = eviction free because candidates stay sorted
  by construction.
- **Traps asserted:** index-expiry not value-eviction (duplicates `[4,4,2,1]` pinned); answers
  only from `i >= k-1`; strict-vs->= tail-kill BOTH correct — asserted to AGREE against brute
  force on 200 duplicate-heavy randomized arrays (know why, don't memorize which).
- **Amortized sentence:** every index enters once, leaves once (expiry or kill) => O(n) despite
  the nested while — #8's "pushed once, popped once", deque edition.
- **Repo bridge:** `rate_limiter.py`'s sliding window IS this skeleton (expire-left, append-
  right — it needs count, not max); drift monitor's rolling windows (w123/133) same shape.

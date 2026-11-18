# Lesson 17 — The text editor tool (Anthropic-defined tools)

> **Course module:** built-in tools — Claude ke paas ek READY-MADE tool hai jiski schema
> model ke andar baked hai: the text editor.
> **Runnable twins:** [`17_text_editor_claude.py`](17_text_editor_claude.py) (stub schema +
> poora handler + path-confinement) · [`17_text_editor.py`](17_text_editor.py) (Gemini —
> built-in nahi hai, same handler ko custom declarations ke peeche).
> **⚠️ Version-drift alert:** course `claude-3-5/3-7-sonnet` era ke strings sikha raha hai
> (`text_editor_20241022/20250124` + name `str_replace_editor`). **Aaj ke models (Claude 4+,
> tera `claude-haiku-4-5` bhi) pe current shape hai:**
> `{"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}` — type AUR name
> dono badle hain. Twins current wala use karte hain.

---

## 1. "Anthropic-defined tool" ka matlab — schema UNKI, implementation TERI

Ab tak (L14–16) har tool ke liye TU do cheezein likhta tha: function + JSON schema. Text
editor mein **schema model ke andar baked hai** — tu request mein sirf ek chhota STUB bhejta
hai:

```python
tools=[{"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}]
```

Na `description`, na `input_schema` — model stub dekh ke andar hi andar poori spec expand
kar leta hai (aur wo spec us model ke TRAINING mein hai, isliye wo is tool ko custom tools
se zyada reliably use karta hai — yahi in built-in tools ka asli fayda hai).

**PAR — confusion wala hissa jo course sahi pakadta hai:** implementation ab bhi TERI hai.
Claude sirf `tool_use` block bhejta hai ("view karo ye file", "replace karo ye text") —
**file ko chhoone wala code tu likhta hai.** Wahi L14 ka sach, bold mein: model REQUEST
karta hai, EXECUTE tera code karta hai. Schema kiski hai, ye boundary nahi badalta.

## 2. Handler ka contract — `command` field dispatch karta hai

`tool_use.input` mein ek `command` field aata hai; teri ek function usse dispatch karti hai:

| command | input fields | kya karna hai | kya lautana hai |
|---|---|---|---|
| `view` | `path` (+ optional `view_range: [start, end]`) | file padho (LINE NUMBERS ke saath!) ya directory list karo | numbered content / listing |
| `create` | `path`, `file_text` | nayi file likho | "created" confirmation |
| `str_replace` | `path`, `old_str`, `new_str` | `old_str` ko dhoond ke replace karo — **EXACTLY EK occurrence hona chahiye** | "replaced" / error |
| `insert` | `path`, `insert_line`, `new_str` | line N ke BAAD text ghusao | "inserted" |
| `undo_edit` | `path` | last edit wapas lo | "undone" |

Teen handler-design beats jo course ke demo mein chhupe hain:
1. **`view` numbered lines lautaye** — model unhi numbers se `insert_line` aur edits plan
   karta hai. Bina numbers ke wo andhera mein hai. (Pehchana? Claude Code ka Read tool bhi
   `cat -n` format deta hai — same reason.)
2. **`str_replace` ambiguity pe FAIL kare** — `old_str` 0 baar mile to "not found", 2+ baar
   mile to "not unique" error do. Chupchap pehla replace karna = silent corruption. Error
   model ko jaata hai, wo bada context leke retry karta hai (L14 ka "Claude learns from
   errors"). (Ye bhi pehchana? Claude Code ke Edit tool ka EXACT yahi rule hai.)
3. **`undo_edit` ke liye har write se pehle backup** — ek per-path stack; undo = pop.

## 3. SECURITY — ab model ke paas tera FILESYSTEM hai

Ye lesson ka sabse important hissa, jo course ne SKIP kiya: text editor handler ek
**side-effect tool hai jo arbitrary paths leta hai.** Bina guard ke:
- `path: "../../.env"` → **teri API keys padh li** (path traversal),
- `path: "C:/Users/.../.ssh/id_rsa"` → absolute path escape,
- `create` se kahin bhi kuch bhi likh diya.

Isliye twin ka handler **path-confined** hai: har path resolve hota hai aur ek SANDBOX root
ke andar hona MANDATORY hai (`resolved.is_relative_to(root)` — fail to error-as-data). Ye
wahi posture hai jo tere repo mein har jagah hai: P5 ka whitelist read-only isi liye hai
("no tool writes"), MCP ka thesis ("untrusted client = prompt-injected agent ka blast
radius"), aur Claude Code khud tujhse har edit pe permission isi liye maangta hai. **Jo bhi
text-editor handler likhe, confinement + protected-file list (.env, .git) day-one se.**

## 4. Version strings — drift table (course vs aaj)

| Model era | `type` | `name` |
|---|---|---|
| claude-3-5-sonnet (course) | `text_editor_20241022` | `str_replace_editor` |
| claude-3-7-sonnet (course) | `text_editor_20250124` | `str_replace_editor` |
| **Claude 4+ (aaj — haiku-4-5 samet)** | **`text_editor_20250728`** | **`str_replace_based_edit_tool`** |

Course ka `get_text_edit_schema(model)` helper idea sahi hai (version MODEL se bandhi hai);
bas uski table ab purani hai. Naya name bhi note kar — `str_replace_based_edit_tool`, sirf
type nahi badla. Galat pair bhejne pe 400 milta hai. (Latest mapping hamesha docs se —
course khud link deta hai.)

## 5. Gemini side — built-in NAHI hai, aur usi se sabak

Gemini ke paas is tarah ka client-side text-editor built-in nahi hai — wahan tu SAME paanch
commands ko **custom FunctionDeclarations** bana ke deta hai (twin file mein same handler,
alag schema-source). Fark ek line mein: **Anthropic-defined = schema model ke training mein
(reliability free milti hai); Gemini/custom = schema tu likhta hai (description ki quality
teri zimmedari — L14 ka "description = prompt engineering" wapas aa gaya).** Handler, path
confinement, str_replace ka uniqueness rule — sab provider-agnostic hain.

## 6. Tere project se rishta

- **Ye lesson literally "Claude Code kaise bana hai" hai** — view-with-line-numbers =
  Read, str_replace-unique = Edit, create = Write. Ab tu jaanta hai tere roz ke tools
  andar se kaise dikhte hain.
- **P5/MCP posture ka counter-example:** narration ke tools deliberately read-only hain;
  text editor READ+WRITE hai — isliye confinement/protected-paths/undo wahan optional
  nahi, core hai. "Kaunse tools doon" ka jawab hamesha blast-radius se shuru hota hai.
- **Agentic coding ka base primitive:** editor tool + L15 ka loop = ek mini coding agent.
  Course ka "software engineer out of the gate" wahi hai — par PRODUCTION mein uske upar
  permission-gates chahiye (Claude Code ka ask-before-edit).

## 7. Self-drill

1. Stub itna chhota kyu hai — description/input_schema kyu nahi bhejni padti, aur iska
   reliability se kya rishta hai?
2. `str_replace` mein old_str 2 jagah mile to handler ko kya karna chahiye aur KYU — silent
   first-replace ka failure mode kya hai?
3. `view` line numbers ke saath kyu lautata hai? Kaunsa doosra command unpe depend karta hai?
4. `path: "../../.env"` wale tool_use ka handler mein exact safar trace kar — kahan rukta
   hai, kya wapas jaata hai, aur model phir kya karega?
5. Course ka version-helper idea (model → schema stub) aaj ke models pe kaise update hoga?
   Galat type/name bhejne pe kya milta hai?

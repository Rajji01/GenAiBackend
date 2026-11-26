# P8 D4 — the deploy sequence (`P8_DEPLOY.md`)

**Walk 43 (2026-11-26).** The one ordered click-path from "zero AWS resources" to "a
green verification", assembled from the pieces already authored across both tracks.
Everything here that touches a real AWS resource is **[Rajat]** (standing rule §3-2);
every [Claude] step is authored/verifiable without credentials. This doc ADDS no new
Terraform — it sequences what exists and says honestly what does not exist yet (§D).

> The source docs stay canonical — this is the *order*, they are the *detail*:
> `infra/README.md` (narration SQS), `../ticketing-platform/infra/terraform/README.md`
> (Week-4 foundation), `P7_DESIGN.md` (the un-authored AWS half), `smoke.sh` /
> `verify.sh` (the checks), `interview-prep/HLD.md` H13 (what each check proves).

---

## §0 Why this order — cost-aware sequencing

Three phases, **cheapest and smallest blast radius first**:

| Phase | What | Standing cost while idle | Why this slot |
|---|---|---|---|
| A | Narration SQS leg | ~zero (2 queues, pay-per-request) | Proves the whole terraform→env→live-drill loop for pennies before anything expensive exists |
| B | Ticketing foundation | **Real money**: NAT gateway + RDS Multi-AZ + ALB ≈ the three idle-cost meters | The big landing — only after the cheap rehearsal |
| C | Narration cloud half (P7 AWS) | — | **Not yet authored as Terraform** — design-only; do not look for files that don't exist |

One-time prerequisites (before any phase): AWS account with `ap-south-1` as the region
in both tracks' defaults; `terraform`, `docker`, `aws` CLI installed + `aws configure`;
and for Phase B a Terraform **state bucket + lock table** (its README step 1).

## §A Phase A — narration async leg (SQS + DLQ) · [Rajat] ~15 min

1. `cd narration-enrichment/infra && terraform init && terraform validate && terraform plan`
   — read the plan: **two queues, one redrive policy**, nothing else.
2. `terraform apply`, then copy the two outputs into the gitignored `.env`:
   `INGEST_QUEUE_URL=…`, `INGEST_DLQ_URL=…`.
3. Restart the API, start the worker (`uv run python -m narration_enrichment.worker`).
   `job_queue.get_queue()` picks SQS up from the env — zero code changes; empty var
   still falls back to in-memory (compose/dev unaffected).
4. **Verify, in H13-ladder order:** `bash smoke.sh` (zero-quota wiring; must stay green
   with SQS on) → one real `POST /policies/ingest-async` → watch claim→DONE in the
   worker log + `GET /jobs/{id}` → `GET /ops/ingest` shows depth AND a real DLQ count
   (null disappears — the honest-None finally gets a number).
5. **The failure drill that makes it "operated", not "deployed"** (quota-priced, §3-6,
   detailed in `infra/README.md`): kill the worker mid-PROCESSING → wait out the 900s
   visibility timeout → restart → the redelivery must be **dropped by the CAS** and the
   Day-5 sweep must re-arm the job. Also run `POST /jobs/{id}/retry` once on a DEAD job
   (walk 35's lever) so the un-park path is proven on real SQS.

## §B Phase B — ticketing AWS foundation · [Rajat], the Week-4 session

The 7-step flow lives in `../ticketing-platform/infra/terraform/README.md` ("Apply flow
— who does what") — run it as written. The sequence in one line:

> state backend → `init` → `validate`/`plan` (Claude reads the plan) → **build+push
> x86 images to ECR** → `apply -var image_tag=<git-sha>` → `CREATE DATABASE inventory;
> booking;` on the RDS instance (Flyway builds each schema on first boot, §3-10) →
> `ALB=$(terraform output -raw alb_dns_name) ./verify.sh`.

Two things the README says that deserve bold here:
- **Images before apply** — ECS services point at `<ecr_url>:<git-sha>`; applying first
  means tasks crash-loop on a missing image while the ALB health-checks them to death.
- **`verify.sh` is the [Claude] step**: both services' `/actuator/health` through the
  ALB + the booking-path probe, exit-nonzero so it can gate. After it: confirm RDS is
  reachable ONLY from tasks (the SG chain held) and `flyway_schema_history` has rows.

Pending inputs this phase still needs from Rajat: the `WEEK4_DESIGN.md` §7 lean
confirmations (or just accept `example.tfvars` → a gitignored `prod.tfvars`).

## §C What "green" means per phase (the H13 ladder, applied)

| Check | Rung | Proves | Costs |
|---|---|---|---|
| `smoke.sh` (narration) | smoke | wiring + auth posture survived the deploy (the 401×3 assert) | zero quota |
| `verify.sh` (ticketing) | smoke/deep | both services UP **through the ALB** (SG chain + target groups + secrets injection all held) | zero |
| Live ingest + kill-the-worker | deep | at-least-once semantics on REAL SQS, not the in-memory fake | quota + time |
| Eval harnesses (`run_eval*.py`) | deep | quality at this commit — run deliberately, release-gating, never per-commit (P8_DESIGN §4) | real quota |

## §D Phase C — the narration cloud half: NOT YET AUTHORED, by design

P7's AWS half (RDS+pgvector for the vector store, Secrets Manager for the key, API
Gateway in front, ECS for API+worker) exists as **design intent in `P7_DESIGN.md`
only — there is no Terraform for it in this repo today.** Honest sequencing:

1. It reuses Phase B's landing (same VPC/SG/IAM shapes, an ECS service pair like
   ticketing's) — authoring it BEFORE Phase B has been applied once would be writing
   a second guess on top of an unproven first one.
2. When Rajat greenlights it, [Claude] authors `narration-enrichment/infra/` additions
   the same way as Phase A (skeleton + README + flagged un-validated), and the swap
   points are already seams: `database_url` (SQLite→RDS), `policy_s3_bucket`,
   `GEMINI_API_KEY` from Secrets Manager instead of `.env`.

## §E Teardown + cost hygiene · [Rajat]

Reverse order of money: `terraform destroy` in ticketing first (NAT + RDS + ALB are
the idle-cost meters; `skip_final_snapshot`/`deletion_protection` are already set for
disposability), then narration's queues (near-free — can stay up between sessions).
After a ticketing destroy, nothing in narration breaks: the tracks share no state.

## §F Definition of done

- **D4 (this doc):** the sequence exists, phases ordered by cost/blast-radius, every
  real-AWS step tagged [Rajat], every claim traceable to an existing file, Phase C's
  non-existence stated instead of implied. ✅
- **The capstone's live leg** stays [Rajat]: Phases A and B actually run. The repo-side
  evidence to collect while running them: `terraform plan` output, `smoke.sh` +
  `verify.sh` transcripts, the kill-the-worker log lines — those become the README's
  "operated it" proof (rule §3-6: live results reported honestly, boring or not).

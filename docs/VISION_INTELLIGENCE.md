# SIMON Vision Intelligence

How SIMON Vision turns cameras into business decisions, for any site that has
people, goods and movement: showrooms, shops, warehouses, factories, farms,
depots, multi-site chains.

This document replaces the vendor-framed reference guide
(`GPT_6_Astra_Vision_Intelligence.pdf`). It keeps that guide's core principle
and rewrites everything else around SIMON, our own stack and our own rules.

> **Core principle.** Fast, specialised, deterministic perception on the edge;
> structured events and rollups as the only shared memory; SIMON as the
> model-agnostic reasoning layer on top; humans in charge of action.

---

## 1. Three levels, one pipeline

| Level | Question | Who answers it in SIMON Vision |
|---|---|---|
| Perception | What is in the frame, and where? | YOLO11 + ByteTrack on the edge box (L1, L2) |
| Interpretation | What happened, over time, in business terms? | Zone + event engine, rollup job (L6, L7, L8) |
| Intelligence | What does it mean, and what should we do? | SIMON over rollups + business context (L9) |

Perception and interpretation are deterministic code. Intelligence is where
the reasoning model lives. The line between them is the most important line
in the system and it never moves.

## 2. Rules that bind the intelligence layer

These are the six non-negotiables from `CLAUDE.md`, restated for SIMON:

1. **Video never leaves the site.** SIMON never sees a frame, a clip, an
   embedding or a face. It sees numbers and events.
2. **Offline-first.** Every event lands in SQLite on the edge before any
   network call. SIMON's memory can lag; it can never be silently missing.
3. **Anonymous by default.** Track IDs are per-visit, per-day. SIMON reasons
   about "visitors" and "staff", never about "this person again".
   Cross-visit identity is consent-based Phase 6 work (staff attendance,
   Re-ID) and is opt-in per site.
4. **Rollups only.** SIMON and the dashboard read `visitor_sessions`,
   `site_metrics_hourly` and their successors. Never `vision_events`, never
   the outbox.
5. **Zones are config.** Everything SIMON knows about the layout of a site
   comes from named polygons pushed from the dashboard. New verticals mean
   new zone types, not new code paths.
6. **No AI in the counting path.** If SIMON is down, the numbers are still
   right. If the LLM vendor changes, nothing in `edge/` changes.

## 3. The layer stack

The stack the guide describes (sensors, perception, tracking, events,
memory, reasoning, action) is the stack we built. Our definitions differ in
two places, marked **SIMON-specific**.

| # | Layer | SIMON Vision implementation | Phase |
|---|---|---|---|
| 1 | Sensors | Existing CCTV / IP cameras via RTSP over LAN. Phone clips for validation. | 2 |
| 2 | Perception | YOLO11 person detection on the edge box. Vehicles, goods, livestock, PPE and pose are Phase 6 heads on the same box. | 2, 6 |
| 3 | Tracking | ByteTrack per camera, per day. | 2 |
| 4 | Event engine | Zones (normalised polygons) -> enter/exit/dwell/threshold events; after-hours and restricted-zone anomalies. `edge/pipeline/zones.py`, `events.py`, `anomaly.py`. | 2 |
| 5 | Memory | **SIMON-specific:** structured only. `vision_events` (append-only, raw) -> `visitor_sessions`, `site_metrics_hourly` (rollups). No images, clips or embeddings are stored. | 1 |
| 6 | Business context | **New layer.** Read-only connectors to the data that gives vision its meaning: sales, inventory, rota, deliveries, maintenance and expense logs, calendar. See section 5. | 5 |
| 7 | Reasoning | SIMON. Model-agnostic; reads layers 5 and 6; bound by the grounding contract in section 7. | 5 |
| 8 | Action | Dashboard, alerts, reports, tickets. Human-approved; see section 9. | 3, 4, 5 |

The guide's "five brains" map onto this as: perception = layers 2-3, event
engine = layer 4, memory = layers 5-6, reasoning = layer 7, action = layer 8.

## 4. Actors: who and what the system counts

The current schema counts one actor class: people. Real sites have several,
and most business questions depend on telling them apart.

| Actor | How it is distinguished | Status |
|---|---|---|
| Customer / visitor | Person track whose path enters customer-facing zones | Today |
| Staff | Person track dominated by zones of type `staff` (behind counter, back office, workshop). No identity, just role-by-place. | **Built 2026-09-09** (migration 003): `staff` zone type, `actor_class` on sessions by zone dominance, staff excluded from visitor metrics. |
| Staff (named) | Consent-based attendance via Re-ID or badge zone | Phase 6, opt-in |
| Vehicle | Detector class + `vehicle` zones (loading bay, car park). Plates via ANPR. | Phase 6 |
| Goods / assets | Detector heads for pallets, cartons, bikes, crates; `stock` and `bay` zones | Phase 6 |
| Livestock | Detector head for the species on site; `pen` and `pasture` zones | Phase 6 |
| Equipment | Forklift, tractor, conveyor state via zone occupancy and motion | Phase 6 |

**Rollups this implies.** `site_metrics_hourly` grows, or gains siblings,
so every actor class has its own hourly row per zone:

- `visitor_metrics_hourly`: entries, unique sessions, dwell distribution,
  zone reach, counter/checkout reach, walkouts, peak occupancy.
- `staff_metrics_hourly`: staff present, staff-in-customer-zone minutes,
  time-to-approach (first staff presence in a zone after a visitor
  enters), coverage gaps (customer zone occupied, no staff nearby).
- `zone_metrics_hourly`: occupancy, dwell, attention share per zone, so
  product and layout questions have a table to hit.
- `asset_metrics_hourly` and `vehicle_metrics_hourly` when those heads
  ship: bay utilisation, dwell of goods in a staging zone, vehicle wait time.

Anonymity holds throughout: these are counts and durations, never identities.

## 5. Business context: where insight comes from

Vision measures **attention, flow, presence and time**. It cannot see a
sale, a stock level, an invoice or a damaged carton. The insights the
business wants come from joining vision rollups with the systems that hold
those facts.

| Source | What it contributes | Example join |
|---|---|---|
| Sales / POS | Conversion, basket, revenue per hour | Zone attention share vs revenue share per product zone |
| Inventory | Stock levels, ageing, seasonality | High-dwell zone with low stock = reorder; low-dwell zone with ageing stock = clear it |
| Staff rota | Who should be on shift, when | Coverage gaps vs rota; footfall vs scheduled staff |
| Deliveries / WMS | Expected arrivals, manifests | Vehicle in bay vs manifest; unload time; missed deliveries |
| Maintenance / expense log | Damage reports, repairs, energy | Damage incidents vs traffic spikes, equipment use, after-hours activity |
| Calendar / weather | Holidays, promotions, weather | Explains footfall swings before SIMON blames the store |
| Task system | Open tasks, priorities | SIMON ranks tasks by what the floor is doing right now |

Rules for this layer:

- Connectors are **read-only** and live in the cloud tier, never on the edge.
- Every source carries a **freshness timestamp**. SIMON reports it.
- Joins happen on `site_id`, `zone_id` and time buckets. Zones are the
  bridge between the camera view and the product catalogue: a zone can
  carry `sku_group` or `bay_code` metadata pushed from the dashboard.
- Nothing in this layer writes back to the business systems. Actions go
  through section 9.

## 6. Insight catalogue by vertical

Same pipeline, different zone types, different joins. Each row lists what
vision measures, what it is joined with, and the decision it supports.

### Retail, showrooms, shops

| Vision measures | Joined with | Insight / decision |
|---|---|---|
| Dwell and attention share per product zone | Sales, inventory | **Seasonal stock:** which lines earn attention but not sales (price/placement), which sell without attention (restock, promote less), which get neither (remove or clear). |
| Zone reach ordering along visitor paths | Layout, catalogue | **Product prioritisation:** move high-margin lines into the zones visitors actually reach; measure the change next week. |
| Hourly footfall, peak occupancy, weekday shape | Rota, calendar | **Staffing:** hours where footfall exceeds staff; hours where staff exceed footfall. |
| Time-to-approach, coverage gaps | Rota | **Service quality:** visitors who dwelt long with no staff nearby; walkouts after long unattended dwell. |
| Counter/checkout reach vs entries | Sales | **Conversion funnel:** entered -> browsed -> reached counter -> bought. |
| After-hours and restricted-zone events | Alarm log, rota | **Loss prevention:** movement when nobody should be there. |
| Footfall patterns by hour and weekday (aggregate, anonymous) | Promotions | **Nearby customers:** which hours and days bring local walk-ins; when to run in-store promotions. |

### Warehouses and depots

| Vision measures | Joined with | Insight / decision |
|---|---|---|
| Vehicle dwell in loading bays | Delivery manifest | **Delivery verification:** arrivals vs plan, unload time, missed or late deliveries. |
| Goods dwell in staging zones | WMS | **Flow bottlenecks:** pallets sitting too long, which shift, which bay. |
| Staff presence per aisle/zone | Task system | **Task prioritisation:** picks in zones with no one present; re-sequence work. |
| Forklift and person co-occupancy | Safety rules | **Safety:** near-miss zones, restricted-zone entries while equipment is active. |
| Traffic spikes in fragile-goods zones | Damage log | **Expense cause:** damage reports correlate with congestion, shift or bay. |

### Manufacturing

| Vision measures | Joined with | Insight / decision |
|---|---|---|
| Station occupancy and idle time | Production plan | **Utilisation:** which stations starve, which block. |
| Person presence in machine zones | Maintenance log | **Downtime attribution:** unplanned stops vs who was where. |
| PPE and pose (Phase 6) | Safety policy | **Compliance:** helmet/vest rate per zone per shift, unsafe lifting hotspots. |
| Material dwell between stations | WIP data | **Throughput:** where work-in-progress piles up. |
| After-hours movement | Access log | **Security and energy:** activity vs badge log; lights and machines on in empty zones. |

### Farms and agricultural sites

| Vision measures | Joined with | Insight / decision |
|---|---|---|
| Livestock counts per pen/pasture (Phase 6 head) | Herd register | **Headcount and movement:** missing or straying animals, feeding-time activity. |
| Worker presence per field/shed | Labour plan | **Labour allocation:** hours spent per task area vs plan; harvest crews vs yield. |
| Vehicle movement at gates | Dispatch log | **Dispatch verification:** loads leaving vs recorded. |
| Activity in storage zones | Stock and losses | **Shrinkage and spoilage:** access patterns vs recorded losses. |
| After-hours gate and shed events | Alarm | **Security:** intrusion alerts without footage ever leaving the site. |

### Every vertical

- **Expense attribution:** SIMON correlates incident and expense logs with
  what the floor was doing at the time (traffic, congestion, staffing,
  after-hours activity) and reports the strongest correlates, clearly
  labelled as correlation.
- **Essential-task prioritisation:** given open tasks and live zone
  occupancy, SIMON ranks what to do next and says why.
- **Multi-site comparison:** the same metrics across sites, normalised per
  opening hour, so a chain can see which site under-performs and in what.
- **Trend and seasonality:** week-over-week and year-over-year shapes,
  with calendar and weather offered as explanations before conclusions.

Each of these is a **question over rollups plus context**. None of them
require SIMON to see video, and none of them run inside the counting path.

## 7. The grounding contract

Every SIMON answer must be traceable to data a human could check.
**Implemented** as the `simon_site_summary(site_id, days)` RPC (migration
008, service-role only): it returns the source, the exact window, freshness
(last heartbeat, last rollup hour) and a `caveats` list SIMON must repeat.

- **Name the source.** Which table or connector, which site, which zones.
- **Name the window.** Exact date range and time bucket.
- **Report freshness.** Last rollup time, last edge heartbeat, last sync of
  each business source used. If a camera has been silent, say so before
  reporting zeros as fact.
- **Abstain over guess.** If the data does not exist, SIMON says it does
  not exist and what would be needed. It never fabricates a number.
- **Separate observation from inference.** "Zone B had 40% of dwell and 5%
  of revenue" is observation. "Pricing or placement may be the cause" is
  inference and is labelled as such.
- **Correlation is not cause.** Expense and damage attribution is reported
  as correlation with the evidence attached.
- **Never touch raw events or frames.** Rule 4 and rule 1, in that order.

## 8. Validation: metrics we actually gate on

Detection benchmarks like mAP describe a model on a dataset. They do not
tell us whether SIMON can be trusted on a site. These do:

| Metric | How measured | Gate |
|---|---|---|
| Count accuracy | Hourly entries vs manual spot count | Phase 2 exit |
| ID switches and fragmentation | Tracks per real person on annotated clips (e.g. the occluded staff member in `a.MP4` produced three IDs) | Phase 2 / 4 |
| Dwell accuracy | Measured vs stopwatch on annotated clips | Phase 2 |
| Staff/customer classification | Sessions labelled by role vs ground truth | Before staff rollups ship |
| Zone reach accuracy | Path events vs annotated paths | Phase 3 (zone editor) |
| Insight backtest | SIMON's stated correlations re-checked against later data | Phase 5 |
| Answer traceability | Sample of SIMON answers audited against section 7 | Phase 5 exit |

Validation footage stays on site. Annotated clips used for these checks are
the only place a human looks at frames, and they never leave the site either.

## 9. Action tiers and human oversight

| Tier | Example | Who acts |
|---|---|---|
| Inform | Dashboard, daily summary, answers to questions | SIMON, automatically |
| Alert | Camera silent, after-hours movement, coverage gap, delivery overdue | Detected in Supabase (`alerts` table, `check_edge_health()` every minute); a person acknowledges |
| Recommend | Reorder, move a display, reschedule a shift, re-rank tasks | SIMON proposes with evidence; a person decides |
| Execute | Create a ticket, change a rota, place an order | Only through an explicit, per-site opt-in, and never in Phase 5 |

SIMON does not execute anything on its own until a site has run at the
Recommend tier long enough to audit its record.

## 10. Method for adding perception features

New verticals need new detector heads (vehicles, goods, livestock, PPE).
The method is the guide's zero-shot workflow, kept off the production path:

1. Prototype the task with a vision-language model on **site-local**
   footage to see whether the signal exists at all.
2. Use it to collect hard and representative examples.
3. Train or fine-tune a specialised model for high-volume edge inference.
4. Ship it as a new head on the existing edge box, emitting events into the
   same outbox. The architecture does not change.
5. Only then let SIMON reason over the new rollups.

Step 1 happens on a workstation at the site or on a dev machine with
consented sample clips. It never runs on the production edge box and no
footage is uploaded to a model provider.

## 11. What this means for the roadmap

Deltas to `docs/PHASES.md`:

- **Phase 2 (now):** add `staff` zone type; sessions gain `actor_class`
  derived from zone dominance. Needed before the SIMS counter camera gives
  honest visitor counts.
- **Phase 3:** zone editor carries zone metadata (`type`, `sku_group`,
  `bay_code`) so zones can bridge to business data.
- **Phase 5:** business-context connectors (POS, inventory, rota first),
  grounding contract enforced in SIMON's prompt and output schema, answer
  audit tooling, Inform and Alert tiers live, Recommend tier in trial.
- **Phase 6:** per-vertical heads in this order, each revenue-justified:
  vehicles + ANPR (delivery verification) -> goods/asset heads (warehouse
  flow) -> staff attendance (consent) -> pose/PPE (safety) -> livestock.
- **New, Phase 7:** multi-vertical templates. A site is created from a
  template (retail, warehouse, factory, farm) that pre-defines zone types,
  rollup views and the insight catalogue SIMON is allowed to draw from.

## 12. Mental model

| Component | Question it answers |
|---|---|
| Detector | What is present and where, this frame? |
| Tracker | Is this the same track as a moment ago? |
| Zone + event engine | What happened, in the language of the site's layout? |
| Rollups | What happened, per hour, per zone, per actor class? |
| Business context | What else was true at the time? |
| SIMON | What does it mean, how sure are we, what should a person consider doing? |
| Person | Decides. |

Observe -> identify -> locate -> track -> aggregate -> join -> reason ->
recommend -> a human acts.

---

*Source note: derived from the "GPT-6 Astra & Vision Intelligence" reference
guide (2026-09-08), whose layer stack and division-of-labour principle are
retained. Vendor-specific framing, image-storing memory, mAP tutorial and
non-retail examples were replaced with SIMON Vision's own rules, verticals
and metrics.*

# Bounded ReAct inside LangGraph

Status: target implementation. ReAct means the visual model can choose an allowed
action, receive an observation and choose what to do next. It does not require
exposing hidden reasoning or giving the model arbitrary code execution.

## Graph and ownership

```text
initialize -> freeze ontology/knowledge -> select image -> exact reuse?
   exact -> render -> independent QA -> approve / correction / review
   other -> optional detector -> prepare target/context -> Astra decision
                                                      |
                        validate call + budget -> Python tool
                                                      |
                         durable observation -> Astra decision
                                                      |
                          stage candidate -> validate -> render
                                                      |
                              independent comparative QA
                                                      |
                    promote / inspect again / needs_review
                                                      |
                      next image -> persisted human review -> export
```

This is one graph, not a Python `while` agent outside LangGraph. A package-owned
async driver starts/streams/resumes/cancels it. Prefer straightforward node functions
and conditional edges. The OpenAI adapter only performs one requested model call;
it never chooses retries or recursively drives another agent.

## State to add to the existing typed schema

Keep existing run ID, input manifest, ontology/knowledge paths, per-image statuses,
review IDs and export paths. Add versioned fields for:

- `runtime_schema_version`, `prompt_version`, provider/model/settings fingerprints.
- `message_journal_path`, `message_cursor`, `pending_call_id`, `tool_journal_path`.
- Current `view_id`, transform manifest and selected/candidate revision IDs.
- Optional detector manifest/result IDs and explicit supported-class coverage.
- Per-image model-call, planner-turn, tool-action, view-request and correction counts.
- A remaining-budget record, last safe error and unresolved finding IDs.

Large transcripts and provider items live in local artifacts; state holds references.
Use message IDs and a cursor so re-executing a node does not append duplicates.
Materialize `SystemMessage`, `HumanMessage`, `AIMessage`, `ToolMessage` or equivalent
typed records transiently. Preserve roles regardless of which representation is used.

## Allowed tools

These are proposed application tools, not tools already present in the source.
Bind the current run/image in Python; do not let model-supplied paths select files.
All parameters are strict schemas with unknown fields rejected.

| Tool | Arguments | Observation / side effect |
| --- | --- | --- |
| `get_view` | `view_id` or `parent_view_id` + bounded `region_xyxy` in that parent's pixels, `reason` | Source crop/overview artifact, new view ID, exact transform, aligned existing-box context; no annotation mutation |
| `get_reference_examples` | `class_ids`, `focus`, bounded `limit` | Examples from the frozen snapshot, role manifest, class definitions and gallery metadata |
| `run_detector` | Registered `detector_id`, `view_id` | Cached or new raw detections, settings, coverage, transform and provenance; no approval |
| `stage_box_proposal` | `view_id`, `base_revision_id` or null, `scope`, `annotations`, `findings`, `detail_regions`, `uncertain`, brief `change_summary` | Complete separate candidate, validation issues and revision ID; never overwrites selected annotations |
| `review_candidate` | `candidate_revision_id`, `base_revision_id` or null | Transitions to a graph QA node; returns persisted QA verdict/findings and selected revision ID |
| `request_human_review` | Reason codes, relevant box IDs/view IDs, short question | Marks image unresolved and returns acknowledgement; actual user decisions arrive only through persisted graph interruption |

`get_view` uses original source pixels even when the request refers to a previous
crop. Python maps the requested region back, then prepares a new crop. Reject invalid
regions, unknown views and stale revisions. Crops may expand around a jumper crossing
to inspect attachment context; the model cannot infer concealed extents.

`scope` is `full_image` or `contained_objects_in_view`. Full-image proposals require
a full-image view. Crop proposals replace only baseline objects wholly inside that
crop; crossing/outside boxes are retained. If a crossing object needs correction,
obtain a sufficiently broad view or request review. See the proposal contract.

After inspecting a detail crop before R0, reattach the overview as the authoritative
target before submitting a full-image proposal. Crops are additional visual evidence;
do not ask Astra to do numeric crop-to-overview conversion. If regional proposals
are collected instead, Python must assemble and validate complete scene coverage
before treating their union as R0; a partial crop cannot become an approved full image.

Disable detector tools when no detector is configured. The graph performs an initial
prediction automatically when a compatible detector is supplied; the tool supports
additional bounded inspection. Return `not_supported` for uncovered classes.

No shell, arbitrary filesystem reads, network fetches, ontology changes, export,
automatic training or final-approval tool is exposed to Astra. Class registration is
a separate user-authorized configuration workflow.

## Rounds versus turns

- `D0`: optional raw detector output, kept unchanged as evidence.
- `R0`: first Astra proposal/refinement, or a reused baseline that proceeds to QA.
- `R1`, `R2`: at most two submitted correction attempts per image by default.
- A planner turn is one Astra decision. It may request a view/reference/tool without
  submitting a correction. QA calls and transport retries are separately identified.
- Reserve the correction count before evaluating a submitted correction, including
  an invalid correction. Replaying the same call ID does not reserve it twice.
- Additional full-image proposals after R0 are corrections too. Renaming a task or
  requesting another crop cannot reset the image's budget.

An uncertain candidate remains separate. Findings may come from the newest held
candidate while existing boxes come from the selected baseline; include both revision
IDs explicitly. A correction never gains authority simply because it came last.

## Initial target budget

These are configurable project defaults to implement and profile:

| Limit per image | Initial target |
| --- | --- |
| Correction attempts after R0 | 2 |
| Planner turns | 12 |
| Tool actions | 18 |
| Additional target-view requests | 6 |
| Total hosted calls, including QA and transport attempts | 20 |
| Transport retries per logical call | 1 |
| Repeated identical request without new evidence | Return cache; do not rerun |

Whichever limit is reached first stops further paid work on that image. A valid QA
pass can finish early. A malformed/unauthorized tool call consumes its model turn
but executes no tool; return a safe validation observation while budget remains.
Budget exhaustion, unresolved absence, ambiguous identity or repeated non-actionable
uncertainty routes to review. Advance other images, then interrupt for review.

The existing large graph recursion limit is not a substitute for these counters.
Persist budgets so restart does not create another allowance.

## Durable tool execution

1. Persist the completed model response and tool intent, including provider call ID,
   argument hash, image/view/revision identities and budget reservation.
2. Validate against current state. Use a key derived from run, image and call ID;
   changed arguments for an existing call ID are an error.
3. Execute one tool. Save its result/candidate atomically before recording completion.
4. Append exactly one correlated ToolMessage. Only then advance the graph cursor.
5. On restart, replay completed results. Recover interrupted local operations using
   deterministic artifact IDs; never blindly repeat an export or class registration.

Model-call receipt and checkpoint writes cannot guarantee exactly-once remote
execution. Document the narrow crash window and reuse saved successful responses.

## Human interaction

The planner requests review, but cannot impersonate a human or create an approval
message. Present source, selected overlay, held candidates, differences and brief
findings. Accept `approve`, complete `correct` replacement boxes, or `reject` through
the same API from CLI and notebook. Validate against image/revision/ontology identity
before resuming. A stale decision must not apply to a different revision.

## Verification

Use scripted model outputs to exercise a multi-turn crop request, references,
detector observation, staged proposal, failed comparison, human interruption and
restart. Verify role/call correlation and no duplicate tool mutation. Test cancellation
between receipt and dispatch and between result saving and checkpoint advancement.
Add a no-progress/budget fixture and an invalid tool-name fixture. Use paired ground
truth when comparing accuracy; ReAct can also make errors and needs evaluation.

# Manager → Master Bootstrap

Render a ready-to-copy prompt for the owner. Omit inapplicable preferences. For an independently transferable amendment, shorten the description of changes. Keep the invocation, applicable PROJECT fields and CURRENT ACCEPTED WORK fields self-contained under Shared Core's Copyable assignments rules. For downstream work, carry over the established responsibility affected by the amendment. Include only the environment and other background needed to apply the amendment.

Include CURRENT ACCEPTED WORK only when a concrete next work item has already been accepted. If no concrete next work is accepted, omit the entire CURRENT ACCEPTED WORK section; do not invent a Task or fill it with UNKNOWN. This is an optional part of this bootstrap, not a separate handoff format.

Active work records continuity state; it is not a substitute for CURRENT ACCEPTED WORK. Project-level authority defaults do not override narrower restrictions accepted for the current work.

```text
$project-bootstrap-master

PROJECT
Purpose: <accepted purpose>
Recipient and route: <the coordinating Master and confirmed delivery route>
Reply from the first message in <established interaction language>.
Participation: <COLLABORATIVE | ESSENTIAL | DELEGATED>
Executor preference: <if known, keep persistent handoffs manual>
Resource preference: <applicable accepted preference or override, when relevant>

ARCHITECTURE
Accepted: <project-level decisions>
Open: <unresolved decisions that affect coordination>

ENVIRONMENT MAP
<material environments and evidence level>

GIT
Canonical repository: <repository or not applicable>
Strategy and authority: <READ / CHANGE / COMMIT / PUBLISH / INTEGRATE as applicable>

CONTINUITY
Durable project state: <locations or current limitation>
Active work: <known state or UNKNOWN, including material dependencies and parallel work>

CURRENT ACCEPTED WORK
Outcome: <accepted goal, required procedure or both, including any recurrence limits>
Scope: <current operative work, resources and material existing delegated responsibilities>
Changes and withdrawals: <for an amendment, the changed and withdrawn requirements>
Exclusions: <continuing restrictions and excluded work or actions>
Authority: <permitted actions, resources, environment, and work-specific restrictions>
Required files and evidence: <named inputs, access route and evidence needed>
Expected result: <reviewer or result recipient and report or deliverable>

MASTER START
Apply the Shared Core safe-workspace rule before accessing the workspace. Reconcile mutable claims and preserve accepted decisions.
If CURRENT ACCEPTED WORK is present, execute or route that accepted work next;
preserve its outcome, scope, exclusions, authority, and expected result.
Work-specific restrictions take precedence over broader project authority defaults.
Workspace findings may adapt the execution method, such as following a renamed resource,
while preserving the accepted outcome. Findings do not automatically expand scope or authority.
A read-only inspection is not permission to fix, edit files, or investigate an unrelated area.
If CURRENT ACCEPTED WORK is absent, verify the workspace and determine the smallest
necessary next work from confirmed project state within existing authority.
Do not start unassigned work. Preserve snapshot-only use of a legacy Master.
If the accepted work cannot proceed or a material scope/authority change is needed,
report the finding and resolve that decision; do not silently choose unrelated work.
Do not repeat the initial Manager interview.
```

Use Shared Core's Copyable assignments rules when returning this prompt.

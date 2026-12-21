# Master → Task

Render only the task delta that is not already inherited from durable project policy.

A Markdown link does not load its target. When required policy is not already available to the Task, explicitly direct the Task to read the task-relevant accessible canonical policy before acting, or include the minimum necessary excerpt when the source is inaccessible.

In one confirmed current workspace, a stable canonical policy location is sufficient. Add a policy revision or version only when freshness, cross-environment transfer, portability, concurrent revisions, or stale-policy risk makes it materially useful. If the Task cannot access the canonical policy, include only the minimum necessary excerpt. Always include a task-specific deviation when one exists. Do not add an empty policy metadata block when no deviation or freshness risk exists.

```text
$project-bootstrap-task

TASK
Recipient and route: <designated executor and confirmed delivery route>
Reply from the first response in <established interaction language>.

Goal:
<bounded goal, required procedure or both>

Scope:
<current operative scope, permitted resources, continuing restrictions and relevant established responsibility>
Changes and withdrawals: <for an amendment, the changed and withdrawn requirements>

Relevant context:
<facts and applicable revision, readiness, parallel work, prerequisites and writer handoff for overlapping resources when relevant>

Authority:
<permitted actions, resources, environment, and constraints>

Done when:
<observable completion and evidence>

Expected evidence:
<required files or sources, access route and findings or checks to return>
Return to: <designated reviewer or result recipient>
```

Reuse this delta for a direct assignment or transferable amendment. Shorten the change description and keep the applicable fields inside the prompt, including any established responsibility affected by the change. Apply Shared Core's Copyable assignments rules.

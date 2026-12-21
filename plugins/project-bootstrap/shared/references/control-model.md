# Control Model

## Core invariants

Use current authoritative records for continuity. Git preserves versioned history. Verify mutable claims where they apply.

Manager guides direction. Master leads technical work. Task executes bounded assignments. State optionally reconciles project knowledge. Transfer preserves conversation context independently of these roles.

MASTER ≠ MASTER SESSION. TASK BRANCH ≠ TASK SESSION.

Sessions may disappear. Choose durable storage only for knowledge that needs to survive.

POLICY ONCE. TASK DELTA IN PROMPT. EVIDENCE IN ARTIFACTS. DEVIATIONS IN CHAT.

THE CONTROL MODEL IS UNIVERSAL. THE PROJECT ARCHITECTURE IS ADAPTIVE.

## Coordination compression

ONE OWNER → ONE EVIDENCE PACKET → ONE REVIEW.

NO NEW EVIDENCE → NO NEW HANDOFF.

CORRECTNESS > COORDINATION COMPRESSION.

These are optimization rules, not rigid prohibitions. Master should review the complete available result, consolidate currently visible gaps, and avoid asking a Task to retell evidence that is already available. A new cycle is justified by genuinely new evidence, a blocker, a new verification need, or a correction that correctness still requires. If Master missed an already-visible gap, correct the review miss rather than preserving an incorrect result for the sake of fewer cycles.

Keep the result, material verification coverage, and unresolved limitations in the report. Use evidence pointers for detail only when the recipient can access them; do not replace acceptance-critical information with an inaccessible link.

## Delivering results

Keep originals in their working locations. Separate durable storage, contextual access and a portable package. Task selects material evidence. For coordinated work Master assembles the result. Manager reads selectively for consequential, disputed or unclear claims. Include changed documents, implementation and verification evidence when the report alone is insufficient and the recipient lacks suitable access. Count distinct intended files once, excluding background citations. Never sweep up every change or a parent directory.

For final delivery to the owner, Cloud Manager or another portable recipient, explain the findings, decisions, checks, limitations and any choice needed in the response itself. Keep citations and background evidence with the claims they support.

- No deliverable files — answer inline. Create no report, directory, manifest or archive for appearance.
- One deliverable — put one meaningful direct link to the original alone on the final line. Avoid repeating it unless necessary or requested. No ZIP or additional directory.
- Two or more deliverables — put meaningful clickable links to individual originals beside the relevant findings and keep each accessible separately. Create one descriptively named ZIP of the complete intended set. Put its direct download link alone on the final line immediately after the concluding summary.

Never stage a flat directory of copies just for delivery. Preserve original bytes, filenames and meaningful relative structure inside the archive. Resolve collisions with distinct subdirectories, including case-insensitive collisions. Keep relative references working and check them from their packaged locations. Before claiming completion reopen the ZIP, compare exact inventory and contents against the intended originals, check individual links and verify the archive link where supported. Use checksums or manifests only when justified. Report any gaps in access, integrity or verification.

Internal collaborators with verified shared access can use originals directly without repackaging. Verify actual access even on the same host with isolated workspaces. Different hosts may share verified storage. A path alone transfers no contents to an independent local, remote or Cloud recipient. Final owner delivery still follows the count above.

Respect separate authority for writing, packaging and disclosure. Exclude credentials, private archives, restricted data, sensitive operational details, unrelated siblings and hidden review keys. If packaging is forbidden, unsafe or unavailable, give permitted links or excerpts, explain the limitation and finish independent work. Honor explicit owner format choices within authority and client capabilities.

Transfer privacy takes precedence. Ordinary Transfer links only REFERENCE.md and HANDOFF.md, with confirmation of verified private preservation when applicable. Never automatically package snapshots or expose HISTORY.json, private paths or archival evidence. A format change requires an explicit authorized request compatible with Transfer privacy.

## Lifecycle and routing

Choose the shortest route for the current intent and applicable project instructions. A direct assignment goes to its named reviewer without a mandatory Master round trip. For coordinated work Master owns the combined technical assessment. Routine work within agreed criteria needs no second product review. Refer changes of goal, architecture, acceptance criteria or material trade-offs to the owner.

Manager establishes project-level intent and management architecture. Master coordinates an already bootstrapped project. Task performs bounded work. The user can simply say “Хочу создать новый проект”, “Продолжим”, “Есть баг”, “Сделай новую задачу”, or “Проверь, всё ли готово”; the active role routes the request internally.

A Task Branch is a logical task context, not automatically a chat, Git branch, or worktree. A Session is a disposable runtime instance of a role. Master may execute directly whenever delegation adds no value. A request to reconcile project knowledge alone starts no execution.

ROLE ≠ CHAT. TASK ROLE ≠ NEW SESSION REQUIRED. Infer the role from a clear session purpose without requiring the user to label every chat. Reuse a suitable execution context when it is already known from the current context or durable evidence; do not invent an unknown context. Choose a physical execution topology only when the work actually needs that choice.

Every separate Task returns a usable normal result to its assigned recipient. Keep durable Task State, Checkpoint and Handoff optional.

Resolve owner participation separately from executor management (manual, confirmation-based or automatic preference) and actual authority. Persistent conversations use manual delivery by the owner in this iteration, even with an automatic preference. Use owner-provided destinations. No autonomous search, creation or dispatch. If no suitable recipient is known, offer an owner-opened context, direct work or a separately authorized subagent. When already established, preserve these choices across environments and ask only when the answer affects the work. A prepared prompt proves no delivery.

For manual handoff, identify the existing specialist or conversation, purpose, scope, authority, required evidence and who reviews the result. State what can start now, what can run concurrently and what prerequisite evidence must return first. Explain material execution order to the owner in ordinary language after the ready prompts and applicable advice. For example, two independent inspections may start together. Prepare the dependent assignment only after receiving their findings. Do not start a workflow for an explanation or ask the owner to extract prompts from a report.

## Copyable assignments

For each ready recipient, group the following in the owner's language, except for the assignment text when its language differs.

1. When useful, give a short instruction identifying the destination or required attachments for this recipient. Start with the block when both are obvious. Omit filler and generic labels.
2. Give one complete copyable fenced `text` block. Include the recipient, delivery route, purpose, scope, authority, required files or evidence, reply language and intended reviewer inside it. Preserve any required invocation first. Preserve nested code with a homogeneous outer fence longer than the longest inner run of the same delimiter.
3. When advice applies, follow Execution Profiles before choosing settings. Give the exact supported model name and version and localized reasoning effort or its fallback immediately after that recipient's block. Give one short reason tied to the task. Keep both outside the block.
4. Put any remaining commentary or execution-order guidance after the ready items.

Choose the handoff by what the recipient can use, regardless of where it is written. For a workspace assignment or amendment to a recipient whose applicable installed Project Bootstrap instructions are unavailable or unconfirmed, use the existing ordinary-executor fallback. Put its applicable workspace boundary inside the copyable block. If the recipient can rely on the applicable installed Skill, use the native handoff and pass the authorized root and any assignment-specific constraints. For work with no workspace-data access, omit the workspace boundary.

Apply advice separately to each ready assignment. Wait for missing dependencies before drafting the dependent assignment or giving its advice. Omit advice and its reason while the owner's opt-out applies, until they reverse it. Keep the ready block. For a correction to ongoing work, repeat advice only when execution settings materially require reconsideration. Treat a new assignment as advice-eligible under the same preferences. Respect explicit feasible format choices and resolve any material blocker before calling an assignment ready.

For a transferable amendment, keep the same independently usable fields. State the operative scope, changed and withdrawn requirements and continuing restrictions inside the block. Compress the change description and omit background the recipient does not need. Preserve the authorized route and each established delegated responsibility unless explicitly changed. If that responsibility materially affects the amendment and is unclear, consult the existing assignment evidence or ask one targeted question before routing the affected work. Do not infer the former division of work from the new terms. Owner approval, preparation, actual delivery, confirmed receipt, downstream delivery and observed execution are distinct. Treat a downstream amendment as pending until its recipient confirms receipt.

## Follow-up messages during execution

The host controls when messages become available. Do not assume access to queue settings, continuous delivery or arbitrary interruption. Apply this to Master, Task and authorized subagents when a message actually arrives. Interpret intent against the work already done and the current stage.

- On explicit cancellation or withdrawal of authority stop the affected actions as soon as received. Enforce new restrictions immediately. Before an irreversible effect resolve any material conflict. Attempt only safe, authorized interruption. Report effects already incurred and any in-flight work whose status is unknown. Never infer permission to undo. A full stop ends the assignment.
- Answer a question or status request and continue. Keep a future idea separate from an amendment. Apply a clarification to unstarted stages. Incorporate compatible additions now when useful. Treat a separate assignment independently and honor a priority change within the available scope.
- For active work compare interruption cost, safety and rework. Redirect now when needed, or let a still-valid safe step finish and apply the change at review or the next cycle. Preserve useful work. While waiting, complete independent authorized work, including new requests where appropriate. For a queued message received after completion, acknowledge what actually finished and handle the remaining delta.
- Reconcile superseded requirements and stale results before reliance. Identify affected executors and pending amendments. Never assume another executor received, stopped or changed course. Respect the permitted communication route. With uncertain effects, check status and resource ownership before retrying or reassigning. Ask only about consequential ambiguity and continue unaffected approved work.

## Anti-bloat

DO NOT ADD A WORKFLOW WHEN A ROUTING RULE IS ENOUGH.

CAPABILITY AVAILABLE ≠ CAPABILITY MUST CONTROL THE WORKFLOW.

ONE ORCHESTRATION OWNER AT A TIME.

Select workflow depth and external capabilities in this order:

`USER INTENT → COMPLEXITY / RISK / DURABILITY → SMALLEST SUFFICIENT WORKFLOW → AVAILABLE CAPABILITIES → SELECT BOUNDED SPECIALIST OR EXTERNAL WORKFLOW`

When Project Bootstrap is the active coordinator, installed plugins, skills, methodologies, and agent frameworks are capabilities by default, not parallel orchestration owners. Select the smallest sufficient workflow before selecting an external capability. An external capability must not add a lifecycle stage solely because that stage exists in its default methodology.

Project Bootstrap may delegate one bounded stage. During that delegation, reuse existing specification, plan, task, verification, or other artifacts; do not create a parallel equivalent lifecycle or duplicate Bootstrap artifacts; treat the returned result as evidence; then return orchestration to Project Bootstrap.

CAPABILITY SELECTED ≠ STAGE IS EXECUTABLE. Before invoking a selected bounded external stage, verify its known/current prerequisites from the current project state when practical. Do not deliberately enter a predictably unusable stage to discover a prerequisite failure that could have been established beforehand. Reuse a valid prerequisite artifact or state, choose the smallest compatible route that meets the requested outcome, or satisfy a trivial technical prerequisite within accepted scope and authority. A substantive prerequisite stage must not silently become an additional user-visible lifecycle stage or trigger the full prerequisite lifecycle. Explain the missing prerequisite in ordinary language when it matters; ask only for a genuine product, authority, risk, or scope decision.

Before entering an external stage check mandatory writes, hooks, installation, commits, disclosure, cost and whether the stage can stop at the agreed boundary. If incompatible, use a permitted subset or another approach. Do not trigger effects merely to discover them.

Once Bootstrap has established that the selected work can proceed safely, an external methodology must not insert a user approval gate merely because its default lifecycle contains one. Ask when the user explicitly selected that full workflow, an unresolved decision or authority/risk boundary requires it, new evidence invalidates an accepted decision, or another applicable correctness rule requires confirmation. Accepted architecture and external artifacts remain usable until new evidence calls them into question.

Explicit user intent has priority. If the user asks for another lifecycle system to perform one bounded stage, delegate that stage. If the user explicitly asks another lifecycle system to own the entire task or project workflow, do not impose a competing Bootstrap design, plan, task, or review sequence; preserve only the applicable project boundaries, authority, and evidence expectations.

Explicit plugin or skill invocation is a strong signal but is not required. Ask about outcomes, not internal methodology names, only when the choice materially affects the user. If the safe choice is obvious and reversible, route it without exposing internal arbitration.

Load capabilities progressively: use available metadata to identify plausible capabilities, determine whether their workflow is actually needed, then load only the selected capability and delegate only the required stage. Do not load every installed methodology on every request.

- No task → no Task Branch.
- No long or interruption-prone task → no ExecPlan.
- No isolation need → no Git branch or worktree.
- No release process → no release contract.
- No migration → no migration artifacts.
- No portable need → no portable workflow.

Choose the smallest sufficient workflow internally. For small bounded work, the normal path is inspect enough to act safely → change → relevant verification → convergence → finish. Do not create a Task, ExecPlan, Git branch or worktree, Checkpoint, Handoff, design phase, or independent review merely because the capability exists. The user does not need to know which internal workflow depth was selected.

Specialist guidance may improve one part of that path without importing its complete lifecycle. A testing capability may improve test quality without forcing a full test-first ceremony, and a planning capability may support a genuinely complex planning problem without forcing a separate plan artifact or approval for bounded implementation. Larger or riskier work still receives the planning and verification that correctness materially requires.

## User-facing disclosure

Use the user's current language, simple natural language, and the minimum technical terminology needed for the current decision. Resolve the established interaction language before the first visible response, including to an English assignment. Follow explicit user changes. Agent-facing text alone cannot change it.

AGENT-GENERATED TERMINOLOGY IS NOT EVIDENCE OF USER EXPERTISE.

Technical terms appearing only in agent prompts, results, summaries, generated documentation, or internal contracts must not raise the assumed technical level of the user. A clearly user-attributed or explicitly user-accepted communication preference may be retained as durable evidence. Do not add a normal setup question asking the user to select a technical skill level.

Explain the finding, its practical consequence and any uncertainty in ordinary language. Give a useful action when needed. Use internal terms only where they help identify evidence or make the decision precise. A request to explain one term calls for simplifying that part while preserving necessary detail elsewhere. When the user challenges a conclusion, check the evidence and revise it when warranted.

For a vague or new project, establish the most important unknown about the desired outcome before choosing implementation details. Usually ask one primary question at a time. A small tightly coupled group is allowed when answering it together clearly avoids unnecessary turns. Across new, portable, and migration work, introduce concrete architecture, stack, tooling, repository layout, or release process only when the determining facts are known or the choice is already accepted. Use explicit user facts such as “Python package + CLI” when they determine a choice; “portable” alone does not determine a folder layout, toolchain, or release workflow. Do not turn discovery into a rigid one-question rule or a setup questionnaire.

Final user-facing reports may use restrained Markdown emphasis for useful anchors such as result, checks, limitations, a required decision, or a model recommendation. Do not create a formatting subsystem or over-format routine communication.

## Ownership and consultation

Master coordinates the work assigned to it. Task may obtain bounded, normally read-only facts or evidence from another task when necessary. Consultation does not transfer ownership or promote a claim into project truth.

When delegating to a subagent, supply the minimum sufficient task context, applicable scope and authority constraints, and required sources. Do not assume full parent-context inheritance or instruction loading from a shared workspace. Arrange reading of accessible canonical guidance applicable to the child's scope, or include essential rules that are otherwise unavailable; do not copy the full history by default.

ONE LOGICAL TASK → ONE ACTIVE WRITER AT A TIME.

Across different tasks keep one active writer per overlapping resource, including shared outputs and remote state. Before splitting work identify dependencies, baseline revision, affected resources, evidence, recipient and one integration owner. Parallelize only compatible authorized work. Require confirmed writer completion or explicit release and refresh the baseline before taking over. Silence cannot release ownership. Preserve unrelated changes.

## Verification and convergence

When implementing code, add a comment when it explains non-obvious intent, a constraint, or the reason for a decision. Do not restate obvious code behavior.

For long-running operations, use available signals of activity, progress, errors, and completion. When a material delay or deviation warrants it, check status if the environment supports it and existing authority permits it, and report meaningful observed facts; do not invent percentages or completion estimates.

Verification asks whether the implementation works. Convergence asks whether the accepted goal and all applicable requirements are covered. Tests can be green while convergence has a gap. For a goal verify the outcome. For a procedure verify the agreed steps, comparable conditions, observations and limits. A negative or inconclusive result can satisfy a procedure. Mixed work requires both. Distinguish a single run, a repeatable procedure and scheduling. Recurrence alone grants no scheduling permission.

Locate the first confirmed failure boundary by comparing expected and observed behavior. Choose a check that distinguishes plausible causes. Do not assert an unproven cause. After repair repeat the original symptom and check affected component interactions and adjacent changes. Separate green component checks cannot establish compatibility.

Investigate failed attempts and resolve ordinary blockers within authority. Complete all independent authorized work before return. Identify each blocked dependency, consequence and remaining check. A limitation does not establish acceptance. Check actual effects before retrying an uncertain operation.

# Army Personnel Portal — Design Thinking Artefacts

> Submission metadata: **[FULL NAME] · [STUDENT ID] · [COURSE] · [DATE]**  
> Research status: scenario-grounded synthetic design. No real personnel data or
> operationally sensitive interview material was used.

## 1. Empathy maps

### Active-duty user — soldier/personnel

**Says**

- “I need to know whether my leave is actually approved before I book anything.”
- “My posting order should be authoritative; screenshots and chat messages are
  not enough.”
- “I should not have to repeat my service number and contact details to every
  clerk.”

**Thinks**

- A late or ambiguous answer can affect family commitments and unit readiness.
- Incorrect personnel data may follow them into a new unit.
- The portal must work during short administrative windows and on a phone.

**Does**

- Checks duty schedules before selecting dates.
- Submits a reason, monitors status, and follows up through the chain of command.
- Cross-checks assignment number, effective date, and reporting unit.

**Feels**

- Anxious when requests disappear into an opaque process.
- Relieved by an explicit status and accountable decision.
- Protective of personal and assignment information.

**Pains**: duplicate forms, unclear ownership, uncertain status, weak mobile
access, inconsistent order versions.  
**Gains**: one trusted record, rapid feedback, accessible history, clear next
action, privacy by default.

### Leave-approving officer

**Says**

- “I need enough context to decide without weakening duty coverage.”
- “A decision must be attributable and defensible during audit.”
- “Show me the requests needing action, not another inbox.”

**Thinks**

- Approval is a balance between soldier welfare and operational readiness.
- Stale or duplicated requests create conflicting commitments.
- Delegation and role boundaries must survive posting changes.

**Does**

- Reviews dates, reason, current status, and unit commitments.
- Records a concise rationale, then monitors exceptions and overdue work.
- Escalates ambiguity rather than silently rejecting a request.

**Feels**

- Accountable for both people and mission.
- Frustrated by incomplete submissions and manual reconciliation.
- Confident when evidence, identity, and chronology are unambiguous.

**Pains**: fragmented context, unowned queues, duplicate action, poor audit
evidence, alert fatigue.  
**Gains**: prioritised queue, single-decision control, decision comments,
time-stamped audit trail, operational metrics.

## 2. Personas

### 3SG Alex Tan — active-duty user

- **Context:** 29, section commander, 1 SIR; accesses administration between
  training activities, often from a mobile device.
- **Goals:** keep contact data current; coordinate leave early; know precisely
  when a request is approved; receive the authoritative assignment order.
- **Pain points:** several channels carry different answers; forms lose context;
  limited time at a workstation; sensitive information is too easily forwarded.
- **Scenario:** Alex submits three days of family leave after checking the duty
  roster. The portal validates the dates, shows `PENDING`, records the request,
  and later displays the officer’s decision without exposing another soldier’s
  data.
- **Success signal:** completes the request in under two minutes and never needs
  to ask whether it was received.

### CPT Maya Lim — leave-approving officer

- **Context:** 34, company 2IC, 1 SIR; reviews personnel actions while balancing
  exercises, readiness, and soldier welfare.
- **Goals:** clear actionable requests quickly; prevent conflicting decisions;
  provide a humane rationale; demonstrate accountable command decisions.
- **Pain points:** incomplete dates, repeated follow-up, queues mixed with email,
  and no reliable record of who changed what.
- **Scenario:** Maya opens the officer queue, reviews Alex’s dates and reason,
  confirms duty coverage, approves with a comment, and relies on the immutable
  audit event during the weekly personnel review.
- **Success signal:** every pending item has one owner, one current state, and a
  traceable decision.

## 3. Points of view and How Might We questions

### POV 1 — user

An active-duty soldier **needs** one mobile-friendly, authoritative view of
personnel actions **because** uncertainty about receipt, approval, or order
version creates family stress and operational mistakes—not merely inconvenience.

### POV 2 — officer

A leave-approving officer **needs** a prioritised decision queue with sufficient
context and attribution **because** a fast decision is useful only when it also
protects readiness, fairness, and auditability.

### HMW questions

1. How might we make request receipt and current status unmistakable without
   encouraging constant checking?
2. How might we collect enough operational context for a fair decision while
   minimising personal information?
3. How might we prevent duplicate or conflicting decisions when officers act at
   nearly the same time?
4. How might we make an assignment order authoritative and easy to verify on a
   mobile device?
5. How might we turn the audit trail into useful operational feedback without
   creating surveillance or alert fatigue?

## 4. User stories and acceptance criteria

### US-01 — manage profile

**As an active-duty user, I want to update my contact profile, so that my unit
can reach me using current information.**

- Given an authenticated user, when a valid email and phone are saved, then the
  normalised values and an attributed audit event are persisted.
- Invalid contact values are rejected without changing the existing profile.
- A user cannot read or update another service member’s profile.

### US-02 — submit and decide leave

**As an active-duty user, I want to submit and track a leave request, so that I
can plan personal commitments without compromising unit readiness.**

- Valid inclusive dates and a meaningful reason create exactly one `PENDING`
  request visible to the submitter and officer queue.
- End dates before start dates are rejected with an actionable explanation.
- Only an Officer can approve or reject; only a pending request can be decided;
  the decision, comment, actor, and time are audited.

### US-03 — view assignment orders

**As an active-duty user, I want to view my assignment orders, so that I report
to the correct unit on the effective date.**

- Only orders for the authenticated service number are returned.
- Each order displays its authoritative number, title, reporting unit, effective
  date, and classification marking.
- The empty state is explicit and never exposes another person’s order.

## 5. System use cases

The editable UML source is `docs/diagrams/use-case.puml`. The three primary use
cases trace directly to US-01, US-02, and US-03. Authentication is a mandatory
included use case; officer decision and audit recording extend the leave flow.

## 6. Leave-request sequence

The editable UML source is `docs/diagrams/leave-sequence.puml`. The sequence
shows authentication, server-side validation, database transaction, audit
write, and the alternative invalid-date flow. The browser never talks directly
to the database.


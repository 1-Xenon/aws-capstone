#!/usr/bin/env python3
"""Generate the assessed six-page Stage 1 PDF from repository-owned content."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas


OUT = Path("docs/stage1-design-thinking.pdf")
PAGE = landscape(A4)
W, H = PAGE
INK = HexColor("#17251D")
ARMY = HexColor("#304B37")
MOSS = HexColor("#58735F")
SAND = HexColor("#E8E1CF")
PAPER = HexColor("#F8F7F2")
LINE = HexColor("#D2D5CE")
RED = HexColor("#913C31")
MUTED = HexColor("#626A64")


def wrapped_lines(text, width, font="Helvetica", size=8.4):
    lines = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if stringWidth(candidate, font, size) <= width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        lines.append(current)
    return lines


def text(c, value, x, y, width, size=8.4, leading=11, color=INK, bold=False):
    font = "Helvetica-Bold" if bold else "Helvetica"
    c.setFont(font, size)
    c.setFillColor(color)
    for line in wrapped_lines(value, width, font, size):
        c.drawString(x, y, line)
        y -= leading
    return y


def bullet_list(c, items, x, y, width, size=8.1, leading=10.4, color=INK):
    for item in items:
        c.setFillColor(ARMY)
        c.circle(x + 2, y + 2, 1.6, fill=1, stroke=0)
        y = text(c, item, x + 10, y, width - 10, size, leading, color) - 4
    return y


def header(c, page, kicker, title):
    c.setFillColor(PAPER)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(INK)
    c.rect(0, H - 58, W, 58, fill=1, stroke=0)
    c.setFillColor(SAND)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(34, H - 22, kicker.upper())
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 19)
    c.drawString(34, H - 44, title)
    c.setFont("Helvetica", 7.5)
    c.setFillColor(MUTED)
    c.drawRightString(
        W - 34, 20, f"ARMY PERSONNEL PORTAL  ·  {page}/6  ·  SYNTHETIC CAPSTONE DATA"
    )


def label(c, value, x, y, color=ARMY):
    c.setFillColor(color)
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(x, y, value.upper())


def card(c, x, y, width, height, title, accent=ARMY):
    c.setFillColor(white)
    c.setStrokeColor(LINE)
    c.roundRect(x, y - height, width, height, 6, fill=1, stroke=1)
    c.setFillColor(accent)
    c.rect(x, y - 3, width, 3, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(INK)
    c.drawString(x + 14, y - 22, title)
    return y - 38


def actor(c, x, y, name):
    c.setStrokeColor(INK)
    c.setLineWidth(1.2)
    c.circle(x, y, 7, fill=0, stroke=1)
    c.line(x, y - 7, x, y - 30)
    c.line(x - 11, y - 16, x + 11, y - 16)
    c.line(x, y - 30, x - 10, y - 43)
    c.line(x, y - 30, x + 10, y - 43)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(x, y - 57, name)


def arrow(c, x1, y, x2, label_text, dashed=False):
    c.setStrokeColor(MOSS)
    c.setFillColor(MOSS)
    c.setDash(3, 2) if dashed else c.setDash()
    c.line(x1, y, x2, y)
    direction = 1 if x2 > x1 else -1
    c.line(x2, y, x2 - direction * 6, y + 3)
    c.line(x2, y, x2 - direction * 6, y - 3)
    c.setDash()
    c.setFont("Helvetica", 6.8)
    c.setFillColor(INK)
    c.drawCentredString((x1 + x2) / 2, y + 4, label_text)


def page_empathy(c):
    header(c, 1, "Stage 1 · Understand", "Empathy maps: two operational perspectives")
    margin, gap = 34, 16
    col = (W - margin * 2 - gap) / 2
    top = H - 78
    personas = [
        (
            "ACTIVE-DUTY USER · 3SG ALEX TAN",
            ARMY,
            [
                (
                    "SAYS",
                    "“I need to know whether leave is actually approved before I book anything.”\n“My posting order should be authoritative—not a screenshot.”",
                ),
                (
                    "THINKS",
                    "Late answers affect family commitments and readiness. Incorrect data may follow me into a new unit. This must work in a short mobile admin window.",
                ),
                (
                    "DOES",
                    "Checks duty schedules, submits a reason, monitors status, follows up through command, and verifies order number, date and reporting unit.",
                ),
                (
                    "FEELS",
                    "Anxious when requests disappear; relieved by accountable decisions; protective of personal and assignment information.",
                ),
            ],
            "Pains · duplicate forms · opaque status · weak mobile access\nGains · one trusted record · clear next action · privacy",
        ),
        (
            "LEAVE-APPROVING OFFICER · CPT MAYA LIM",
            RED,
            [
                (
                    "SAYS",
                    "“I need enough context to decide without weakening duty coverage.”\n“A decision must be attributable and defensible during audit.”",
                ),
                (
                    "THINKS",
                    "Approval balances welfare and readiness. Duplicates create conflicting commitments. Role boundaries must survive posting changes.",
                ),
                (
                    "DOES",
                    "Reviews dates, reason and current state; records rationale; monitors overdue work; escalates ambiguity rather than silently rejecting.",
                ),
                (
                    "FEELS",
                    "Accountable for people and mission; frustrated by reconciliation; confident when identity, evidence and chronology are clear.",
                ),
            ],
            "Pains · fragmented context · duplicate action · alert fatigue\nGains · prioritised queue · single decision · audit trail",
        ),
    ]
    for index, (name, accent, quadrants, gains) in enumerate(personas):
        x = margin + index * (col + gap)
        y = top
        c.setFillColor(accent)
        c.roundRect(x, y - 25, col, 25, 5, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(x + 12, y - 17, name)
        y -= 36
        half = (col - 10) / 2
        for qindex, (qtitle, body) in enumerate(quadrants):
            qx = x + (qindex % 2) * (half + 10)
            qy = y - (qindex // 2) * 124
            c.setFillColor(white)
            c.setStrokeColor(LINE)
            c.roundRect(qx, qy - 112, half, 112, 5, fill=1, stroke=1)
            label(c, qtitle, qx + 11, qy - 18, accent)
            text(c, body, qx + 11, qy - 35, half - 22, 7.5, 9.5)
        y -= 258
        c.setFillColor(SAND)
        c.roundRect(x, y - 55, col, 55, 5, fill=1, stroke=0)
        text(c, gains, x + 12, y - 19, col - 24, 7.8, 12, INK, True)


def page_personas(c):
    header(c, 2, "Stage 1 · Define", "Personas grounded in Army administration")
    margin, gap = 34, 18
    col = (W - 2 * margin - gap) / 2
    top = H - 80
    data = [
        (
            "3SG Alex Tan",
            "ACTIVE-DUTY USER · SECTION COMMANDER · 1 SIR",
            ARMY,
            "29 · Mobile-first between training activities · Values certainty and discretion",
            [
                "Keep contact details current",
                "Coordinate leave early",
                "Know precisely when a decision is final",
                "Receive the authoritative assignment order",
            ],
            [
                "Several channels carry different answers",
                "Forms lose context and require re-entry",
                "Limited workstation time",
                "Sensitive information is easily forwarded",
            ],
            "Alex checks duty coverage, submits three days of family leave, receives a visible PENDING state, and later sees the officer’s attributed decision—without any exposure of another soldier’s data.",
            "Completes the request in under two minutes and never asks whether it was received.",
        ),
        (
            "CPT Maya Lim",
            "OFFICER · COMPANY 2IC · 1 SIR",
            RED,
            "34 · Balances exercises, readiness and soldier welfare · Values accountable judgment",
            [
                "Clear actionable requests quickly",
                "Prevent conflicting decisions",
                "Give a humane rationale",
                "Demonstrate accountable command decisions",
            ],
            [
                "Incomplete submissions",
                "Personnel actions mixed with email",
                "Repeated follow-up",
                "No reliable record of who changed what",
            ],
            "Maya opens a prioritised queue, reviews Alex’s dates and reason, confirms coverage, approves with a comment, and relies on the immutable event during the weekly personnel review.",
            "Every pending item has one owner, one current state and a traceable decision.",
        ),
    ]
    for i, item in enumerate(data):
        name, role, accent, context, goals, pains, scenario, signal = item
        x = margin + i * (col + gap)
        y = top
        c.setFillColor(accent)
        c.roundRect(x, y - 66, col, 66, 7, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 21)
        c.drawString(x + 18, y - 29, name)
        c.setFont("Helvetica-Bold", 7.2)
        c.drawString(x + 18, y - 49, role)
        y -= 82
        label(c, "Operational context", x, y, accent)
        y = text(c, context, x, y - 15, col, 8, 10.5) - 9
        left = (col - 12) / 2
        cy = card(c, x, y, left, 132, "Goals", accent)
        bullet_list(c, goals, x + 13, cy, left - 26, 7.5, 9.4)
        cy = card(c, x + left + 12, y, left, 132, "Pain points", RED)
        bullet_list(c, pains, x + left + 25, cy, left - 26, 7.5, 9.4)
        y -= 147
        cy = card(c, x, y, col, 90, "Usage scenario", accent)
        text(c, scenario, x + 14, cy, col - 28, 7.8, 10)
        y -= 105
        c.setFillColor(SAND)
        c.roundRect(x, y - 50, col, 50, 6, fill=1, stroke=0)
        label(c, "Success signal", x + 14, y - 17, accent)
        text(c, signal, x + 14, y - 32, col - 28, 7.8, 9.5, INK, True)


def page_pov(c):
    header(c, 3, "Stage 1 · Reframe", "Human-centred points of view and HMW questions")
    margin, top = 34, H - 82
    width = W - 68
    half = (width - 16) / 2
    y1 = card(c, margin, top, half, 116, "POV 1 · Active-duty user", ARMY)
    text(
        c,
        "An active-duty soldier needs one mobile-friendly, authoritative view of personnel actions because uncertainty about receipt, approval or order version creates family stress and operational mistakes—not merely inconvenience.",
        margin + 15,
        y1,
        half - 30,
        10,
        14,
    )
    y2 = card(
        c, margin + half + 16, top, half, 116, "POV 2 · Leave-approving officer", RED
    )
    text(
        c,
        "A leave-approving officer needs a prioritised decision queue with sufficient context and attribution because a fast decision is useful only when it also protects readiness, fairness and auditability.",
        margin + half + 31,
        y2,
        half - 30,
        10,
        14,
    )
    label(
        c,
        "Five design opportunities derived from the POV statements",
        margin,
        top - 145,
        MOSS,
    )
    questions = [
        (
            "01",
            "How might we make request receipt and current status unmistakable without encouraging constant checking?",
        ),
        (
            "02",
            "How might we collect enough operational context for a fair decision while minimising personal information?",
        ),
        (
            "03",
            "How might we prevent duplicate or conflicting decisions when officers act at nearly the same time?",
        ),
        (
            "04",
            "How might we make an assignment order authoritative and easy to verify on a mobile device?",
        ),
        (
            "05",
            "How might we turn the audit trail into useful operational feedback without creating surveillance or alert fatigue?",
        ),
    ]
    qy = top - 167
    for number, question in questions:
        c.setFillColor(ARMY if int(number) % 2 else MOSS)
        c.circle(margin + 18, qy - 17, 18, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(margin + 18, qy - 21, number)
        c.setFillColor(white)
        c.setStrokeColor(LINE)
        c.roundRect(margin + 48, qy - 34, width - 48, 34, 5, fill=1, stroke=1)
        text(c, question, margin + 62, qy - 21, width - 76, 9, 11, INK, True)
        qy -= 48


def page_stories(c):
    header(c, 4, "Stage 1 · Align", "User stories with testable acceptance criteria")
    margin, gap = 34, 13
    width = (W - 2 * margin - 2 * gap) / 3
    top = H - 80
    stories = [
        (
            "US-01 · MANAGE PROFILE",
            ARMY,
            "As an active-duty user, I want to update my contact profile, so that my unit can reach me using current information.",
            [
                "Valid email and phone are normalised and persisted.",
                "Every change records actor, action and time.",
                "Invalid data changes nothing.",
                "Another member’s profile is inaccessible.",
            ],
            "Unit + BDD: profile service and contact update scenario",
        ),
        (
            "US-02 · MANAGE LEAVE",
            RED,
            "As an active-duty user, I want to submit and track a leave request, so that I can plan personal commitments without compromising unit readiness.",
            [
                "Inclusive valid dates create one PENDING request.",
                "End-before-start is rejected clearly.",
                "Only Officer decides; only PENDING is mutable.",
                "Outcome, comment, actor and time are audited.",
            ],
            "Unit + integration + BDD: submit, invalid dates, approve",
        ),
        (
            "US-03 · VIEW ORDERS",
            MOSS,
            "As an active-duty user, I want to view my assignment orders, so that I report to the correct unit on the effective date.",
            [
                "Results are scoped to the signed-in service number.",
                "Number, title, unit, date and marking are shown.",
                "The empty state is explicit.",
                "No other member’s order can be exposed.",
            ],
            "Integration + BDD: assignment-order visibility scenario",
        ),
    ]
    for i, (title, accent, story, criteria, trace) in enumerate(stories):
        x = margin + i * (width + gap)
        c.setFillColor(accent)
        c.roundRect(x, top - 30, width, 30, 5, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 8.4)
        c.drawString(x + 12, top - 20, title)
        y = card(c, x, top - 41, width, 139, "User · need · benefit", accent)
        text(c, story, x + 14, y, width - 28, 9.4, 13, INK, True)
        y = top - 195
        cy = card(c, x, y, width, 180, "Acceptance criteria", accent)
        bullet_list(c, criteria, x + 14, cy, width - 28, 8, 11)
        y -= 195
        c.setFillColor(SAND)
        c.roundRect(x, y - 61, width, 61, 5, fill=1, stroke=0)
        label(c, "Constructive alignment", x + 13, y - 18, accent)
        text(c, trace, x + 13, y - 35, width - 26, 7.7, 9.4, INK, True)


def ellipse(c, x, y, w, h, value, accent=ARMY):
    c.setFillColor(white)
    c.setStrokeColor(accent)
    c.setLineWidth(1.3)
    c.ellipse(x - w / 2, y - h / 2, x + w / 2, y + h / 2, fill=1, stroke=1)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 7.5)
    lines = value.split("\n")
    for i, line in enumerate(lines):
        c.drawCentredString(x, y + (len(lines) - 1) * 4 - i * 9 - 2, line)


def page_use_case(c):
    header(c, 5, "Stage 1 · UML", "System use cases · top three user stories")
    actor(c, 77, 390, "Active-duty User")
    actor(c, 77, 175, "Officer")
    actor(c, W - 70, 294, "AWS Cognito")
    sx, sy, sw, sh = 155, 65, W - 310, H - 150
    c.setFillColor(HexColor("#F0F3EF"))
    c.setStrokeColor(MOSS)
    c.roundRect(sx, sy, sw, sh, 8, fill=1, stroke=1)
    label(c, "System boundary · Personnel Portal", sx + 14, sy + sh - 20, MOSS)
    positions = {
        "auth": (W / 2, 410),
        "profile": (290, 320),
        "leave": (W / 2, 320),
        "orders": (W - 290, 320),
        "decision": (335, 190),
        "audit": (W / 2 + 80, 175),
    }
    ellipse(c, *positions["auth"], 130, 42, "Authenticate")
    ellipse(c, *positions["profile"], 150, 48, "Manage profile\nUS-01")
    ellipse(c, *positions["leave"], 165, 48, "Submit + track leave\nUS-02", RED)
    ellipse(c, *positions["orders"], 155, 48, "View assignment orders\nUS-03")
    ellipse(c, *positions["decision"], 155, 48, "Approve / reject leave", RED)
    ellipse(c, *positions["audit"], 145, 42, "Record audit event", MOSS)
    # actor associations
    arrow(c, 100, 367, 220, "uses")
    arrow(c, 100, 340, W / 2 - 83, "submits")
    arrow(c, 100, 315, W - 368, "views")
    arrow(c, 100, 190, 257, "decides")
    arrow(c, W - 92, 294, W / 2 + 65, "authenticates")
    # relationships
    arrow(c, 290, 290, W / 2 - 57, "<<include>> audit", True)
    arrow(c, W / 2, 294, W / 2 + 58, "<<include>>", True)
    arrow(c, 408, 190, W / 2 + 8, "<<include>>", True)
    arrow(c, 407, 205, W / 2 - 50, "<<extend>> leave", True)
    c.setFillColor(SAND)
    c.roundRect(175, 76, 270, 48, 5, fill=1, stroke=0)
    text(
        c,
        "Guardrail · only PENDING leave can be decided; identity, outcome, comment and time are retained.",
        188,
        105,
        244,
        7.5,
        9.5,
        INK,
        True,
    )
    c.setFillColor(SAND)
    c.roundRect(W - 445, 76, 270, 48, 5, fill=1, stroke=0)
    text(
        c,
        "Traceability · US-01 profile · US-02 leave · US-03 orders · Cognito is included by every protected flow.",
        W - 432,
        105,
        244,
        7.5,
        9.5,
        INK,
        True,
    )


def page_sequence(c):
    header(
        c, 6, "Stage 1 · UML", "Leave request sequence · soldier → system → database"
    )
    names = ["Soldier", "Portal UI", "Flask Leave Service", "PostgreSQL RDS", "Officer"]
    xs = [62, 215, 410, 615, 780]
    top, bottom = H - 102, 70
    for x, name in zip(xs, names):
        c.setFillColor(ARMY if name not in {"PostgreSQL RDS", "Officer"} else MOSS)
        c.roundRect(x - 50, top - 24, 100, 24, 4, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 7.4)
        c.drawCentredString(x, top - 16, name)
        c.setStrokeColor(LINE)
        c.setDash(3, 3)
        c.line(x, top - 24, x, bottom)
        c.setDash()
    y = top - 48
    arrow(c, xs[0], y, xs[1], "1  Submit dates + reason")
    y -= 28
    arrow(c, xs[1], y, xs[2], "2  POST /leave · Cognito identity")
    y -= 26
    arrow(c, xs[2] - 12, y, xs[2] + 58, "3  Validate identity, dates, reason")
    y -= 16
    c.setStrokeColor(MOSS)
    c.setFillColor(HexColor("#F0F3EF"))
    c.roundRect(185, y - 122, 505, 122, 4, fill=1, stroke=1)
    label(c, "ALT · VALID REQUEST", 195, y - 15, MOSS)
    y -= 35
    arrow(c, xs[2], y, xs[3], "4  BEGIN + INSERT leave (PENDING)")
    y -= 23
    arrow(c, xs[2], y, xs[3], "5  INSERT audit (LEAVE_SUBMITTED)")
    y -= 23
    arrow(c, xs[3], y, xs[2], "6  COMMIT · request ID", True)
    y -= 23
    arrow(c, xs[2], y, xs[1], "7  Redirect + confirmation", True)
    y -= 40
    arrow(c, xs[4], y, xs[1], "8  Open officer queue")
    y -= 23
    arrow(c, xs[1], y, xs[2], "9  GET /officer/leave")
    y -= 23
    arrow(c, xs[2], y, xs[3], "10  SELECT pending scoped queue")
    y -= 23
    arrow(c, xs[3], y, xs[2], "11  Requests", True)
    y -= 23
    arrow(c, xs[4], y, xs[1], "12  Approve + comment")
    y -= 23
    arrow(c, xs[1], y, xs[2], "13  POST decision")
    y -= 23
    arrow(c, xs[2], y, xs[3], "14  UPDATE status + INSERT audit")
    y -= 23
    arrow(c, xs[3], y, xs[2], "15  COMMIT exactly one decision", True)
    c.setFillColor(HexColor("#F8EAE7"))
    c.setStrokeColor(RED)
    c.roundRect(185, 74, 505, 48, 4, fill=1, stroke=1)
    label(c, "ELSE · INVALID DATE RANGE", 195, 107, RED)
    arrow(c, xs[2], 87, xs[1], "400 · End date must be on/after start", True)


def generate():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(OUT), pagesize=PAGE, pageCompression=1)
    c.setTitle("Army Personnel Portal — Stage 1 Design Thinking")
    c.setAuthor("[FULL NAME]")
    for draw in [
        page_empathy,
        page_personas,
        page_pov,
        page_stories,
        page_use_case,
        page_sequence,
    ]:
        draw(c)
        c.showPage()
    c.save()
    print(f"Generated {OUT} ({OUT.stat().st_size} bytes, exactly 6 pages)")


if __name__ == "__main__":
    generate()

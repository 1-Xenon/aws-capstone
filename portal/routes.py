from __future__ import annotations

from datetime import date

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from portal.auth import (
    administrator_required,
    login_required,
    officer_required,
    personnel_required,
)
from portal.extensions import db
from portal.models import AssignmentOrder, AuditEvent, LeaveRequest, UserProfile
from portal.repositories import (
    SqlAlchemyAuditLog,
    SqlAlchemyLeaveRepository,
    SqlAlchemyProfileRepository,
)
from portal.services.leave import LeaveService, LeaveValidationError
from portal.services.profile import ProfileService, ProfileValidationError
from portal.services.architecture import (
    ArchitectureOperationError,
    ArchitectureService,
)


portal = Blueprint("portal", __name__)


def leave_service():
    return LeaveService(SqlAlchemyLeaveRepository(), SqlAlchemyAuditLog())


def architecture_service():
    return ArchitectureService(current_app.config)


@portal.get("/")
def index():
    return redirect(url_for("portal.dashboard"))


@portal.get("/dashboard")
@login_required
def dashboard():
    if g.identity["role"] == "Administrator":
        return redirect(url_for("portal.administrator_architecture"))
    number = g.identity["service_number"]
    leave = LeaveRequest.query.filter_by(service_number=number).all()
    orders = AssignmentOrder.query.filter_by(service_number=number).all()
    return render_template("dashboard.html", leave=leave, orders=orders)


@portal.route("/profile", methods=["GET", "POST"])
@personnel_required
def profile():
    number = g.identity["service_number"]
    model = db.session.get(UserProfile, number)
    if model is None:
        abort(404)
    if request.method == "POST":
        try:
            ProfileService(SqlAlchemyProfileRepository()).update_contact(
                number, request.form.get("email", ""), request.form.get("phone", "")
            )
            SqlAlchemyAuditLog().record(
                actor=number,
                action="PROFILE_UPDATED",
                resource_type="UserProfile",
                resource_id=number,
            )
            db.session.commit()
            flash("Contact details updated", "success")
            return redirect(url_for("portal.profile"))
        except ProfileValidationError as error:
            db.session.rollback()
            return render_template("profile.html", profile=model, error=str(error)), 400
    return render_template("profile.html", profile=model)


@portal.route("/leave", methods=["GET", "POST"])
@personnel_required
def leave():
    number = g.identity["service_number"]
    if request.method == "POST":
        try:
            leave_service().submit(
                number,
                date.fromisoformat(request.form.get("start_date", "")),
                date.fromisoformat(request.form.get("end_date", "")),
                request.form.get("reason", ""),
            )
            db.session.commit()
            flash("Leave request submitted for officer review", "success")
            return redirect(url_for("portal.leave"))
        except (LeaveValidationError, ValueError) as error:
            db.session.rollback()
            requests = LeaveRequest.query.filter_by(service_number=number).all()
            return (
                render_template("leave.html", requests=requests, error=str(error)),
                400,
            )
    requests = LeaveRequest.query.filter_by(service_number=number).all()
    return render_template("leave.html", requests=requests)


@portal.post("/leave/<int:leave_id>/cancel")
@personnel_required
def cancel_leave(leave_id):
    try:
        leave_service().cancel(leave_id, g.identity["service_number"])
        db.session.commit()
        flash("Leave request cancelled", "success")
    except LeaveValidationError as error:
        db.session.rollback()
        abort(400, str(error))
    return redirect(url_for("portal.leave"))


@portal.get("/orders")
@personnel_required
def orders():
    records = AssignmentOrder.query.filter_by(
        service_number=g.identity["service_number"]
    ).all()
    return render_template("orders.html", orders=records)


@portal.get("/officer/leave")
@officer_required
def officer_leave():
    requests = LeaveRequest.query.order_by(LeaveRequest.created_at.desc()).all()
    return render_template("officer_leave.html", requests=requests)


@portal.post("/officer/leave/<int:leave_id>/decision")
@officer_required
def decide_leave(leave_id):
    try:
        leave_service().decide(
            leave_id,
            g.identity["service_number"],
            request.form.get("decision", ""),
            request.form.get("comment", ""),
        )
        db.session.commit()
        flash("Leave decision recorded", "success")
    except LeaveValidationError as error:
        db.session.rollback()
        abort(400, str(error))
    return redirect(url_for("portal.officer_leave"))


@portal.get("/administrator/architecture")
@administrator_required
def administrator_architecture():
    recent_actions = (
        AuditEvent.query.filter(AuditEvent.action.like("ADMIN_%"))
        .order_by(AuditEvent.occurred_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "administrator_architecture.html",
        sections=architecture_service().overview(),
        recent_actions=recent_actions,
    )


@portal.post("/administrator/architecture/<action>")
@administrator_required
def administrator_architecture_action(action):
    service = architecture_service()
    operations = {
        "start-pipeline": ("ADMIN_PIPELINE_STARTED", service.start_pipeline),
        "redeploy-service": ("ADMIN_SERVICE_REDEPLOYED", service.redeploy_service),
        "create-snapshot": (
            "ADMIN_RECOVERY_CHECKPOINT_CREATED",
            service.create_database_snapshot,
        ),
    }
    if action not in operations:
        abort(404)
    audit_action, operation = operations[action]
    try:
        result = operation()
        SqlAlchemyAuditLog().record(
            actor=g.identity["service_number"],
            action=audit_action,
            resource_type="ArchitectureControl",
            resource_id=result["resource_id"],
            details={"operation": action},
        )
        db.session.commit()
        flash(result["message"], "success")
    except ArchitectureOperationError as error:
        db.session.rollback()
        flash(f"Architecture operation failed: {error}", "error")
    return redirect(url_for("portal.administrator_architecture"))


@portal.get("/demo/login/<role>")
def demo_login(role):
    if not current_app.config["DEMO_AUTH_ENABLED"]:
        abort(404)
    normalised = role.lower()
    if normalised == "administrator":
        session["identity"] = {
            "service_number": "A0000001A",
            "display_name": "MAJ Sarah Chen",
            "role": "Administrator",
        }
    elif normalised == "officer":
        session["identity"] = {
            "service_number": "O7654321B",
            "display_name": "CPT Maya Lim",
            "role": "Officer",
        }
    elif normalised == "user":
        session["identity"] = {
            "service_number": "S1234567A",
            "display_name": "3SG Alex Tan",
            "role": "User",
        }
    else:
        abort(404)
    return redirect(url_for("portal.dashboard"))


@portal.post("/logout")
def logout():
    session.clear()
    destination = current_app.config.get("COGNITO_LOGOUT_URL") or url_for(
        "portal.index"
    )
    response = redirect(destination)
    for suffix in ("", "-0", "-1", "-2", "-3"):
        response.delete_cookie(
            f"AWSELBAuthSessionCookie{suffix}",
            path="/",
            secure=True,
            httponly=True,
            samesite="None",
        )
    return response

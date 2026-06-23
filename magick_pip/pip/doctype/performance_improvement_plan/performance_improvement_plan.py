# -*- coding: utf-8 -*-
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, get_url, nowdate

# review_period -> total PIP length in days. Monthly / Custom => end_date is manual.
PERIOD_DAYS = {"30 Days": 30, "60 Days": 60, "90 Days": 90, "30/60/90 Days": 90}


class PerformanceImprovementPlan(Document):
    # ------------------------------------------------------------------ #
    def validate(self):
        self.set_employee_context()
        self.set_line_manager_context()
        self.set_hr_context()
        self.set_end_date()
        self.validate_source()

    # --- auto-fetch from Employee records ------------------------------ #
    def set_employee_context(self):
        if not self.employee:
            return
        emp = frappe.get_cached_doc("Employee", self.employee)
        self.employee_name = emp.employee_name
        self.department = emp.department
        self.designation = emp.designation
        self.employee_email = emp.company_email or emp.user_id or emp.personal_email
        # default the line manager to the employee's "Reports To" (editable after)
        if not self.line_manager and emp.reports_to:
            self.line_manager = emp.reports_to

    def set_line_manager_context(self):
        """Pull the line manager's email from the 'Reports To' employee record."""
        if not self.line_manager:
            return
        mgr = frappe.get_cached_doc("Employee", self.line_manager)
        self.line_manager_name = mgr.employee_name
        self.line_manager_email = mgr.company_email or mgr.user_id or mgr.personal_email

    def set_hr_context(self):
        if not self.hr_representative:
            return
        hr = frappe.get_cached_doc("Employee", self.hr_representative)
        self.hr_representative_email = hr.company_email or hr.user_id or hr.personal_email

    def set_end_date(self):
        if self.review_period in PERIOD_DAYS and self.pip_start_date:
            self.end_date = add_days(self.pip_start_date, PERIOD_DAYS[self.review_period])

    def validate_source(self):
        if self.initiation_source == "Performance Evaluation" and not self.source_evaluation:
            frappe.throw(_("Please link the source Performance Evaluation."))

    # --- Google Workspace review meetings (DORMANT until enabled) ------ #
    def get_organizer_email(self, settings=None):
        settings = settings or frappe.get_cached_doc("PIP Settings")
        if settings.organizer_strategy == "Fixed Organizer" and settings.fixed_organizer_email:
            return settings.fixed_organizer_email
        return self.line_manager_email  # default: line manager hosts the discussion

    @frappe.whitelist()
    def schedule_review_meeting(self, start_datetime, duration_minutes=45, meeting_type="Review"):
        settings = frappe.get_cached_doc("PIP Settings")
        if not settings.enable_google_integration:
            frappe.throw(_("Google Workspace integration is disabled in PIP Settings."))

        organizer = self.get_organizer_email(settings)
        if not organizer:
            frappe.throw(_("No organizer email. Check the line manager's Employee record."))
        if not self.employee_email:
            frappe.throw(_("No employee email. Check the employee's Company Email."))

        frappe.enqueue(
            _create_meeting,
            queue="short",
            timeout=120,
            pip_name=self.name,
            start_datetime=str(start_datetime),
            duration_minutes=int(duration_minutes or settings.default_meeting_duration or 45),
            meeting_type=meeting_type,
            organizer=organizer,
        )
        frappe.msgprint(_("Creating the Google Meet review and sending invites…"))


# background job (only runs when integration is enabled and someone clicks the button)
def _create_meeting(pip_name, start_datetime, duration_minutes, meeting_type, organizer):
    from magick_pip.utils.google_workspace import create_meet_event

    pip = frappe.get_doc("Performance Improvement Plan", pip_name)
    settings = frappe.get_cached_doc("PIP Settings")

    attendees = [pip.employee_email, pip.line_manager_email]
    if pip.get("hr_representative_email"):
        attendees.append(pip.hr_representative_email)

    result = create_meet_event(
        organizer_email=organizer,
        attendee_emails=attendees,
        summary=f"PIP Review – {pip.employee_name}",
        description=(
            "Performance Improvement Plan review meeting.\n\n"
            f"Employee: {pip.employee_name}\n"
            f"Line Manager: {pip.line_manager_name or ''}\n"
            f"Record: {get_url('/app/performance-improvement-plan/' + pip.name)}"
        ),
        start_datetime=start_datetime,
        duration_minutes=duration_minutes,
        timezone=settings.default_timezone or "Asia/Jakarta",
    )

    pip.append("review_meetings", {
        "meeting_type": meeting_type,
        "scheduled_on": start_datetime,
        "meet_link": result["meet_link"],
        "calendar_event_id": result["event_id"],
        "calendar_event_url": result["html_link"],
        "status": "Scheduled",
    })
    pip.save(ignore_permissions=True)
    frappe.db.commit()
    frappe.publish_realtime("pip_meeting_created", {"pip": pip_name})


# ---------------------------------------------------------------------- #
# "From Performance Evaluation" entry point.
# Call from magick_performance when manager recommendation == "PIP".
# Map ev.employee (and the optional KRA loop) to your evaluation DocType.
# ---------------------------------------------------------------------- #
@frappe.whitelist()
def create_pip_from_evaluation(evaluation):
    settings = frappe.get_cached_doc("PIP Settings")
    src_dt = settings.source_evaluation_doctype or "Performance Evaluation"
    ev = frappe.get_doc(src_dt, evaluation)

    pip = frappe.new_doc("Performance Improvement Plan")
    pip.initiation_source = "Performance Evaluation"
    pip.source_evaluation_doctype = src_dt
    pip.source_evaluation = ev.name
    pip.employee = ev.employee  # <-- adjust fieldname if different
    pip.pip_start_date = nowdate()
    pip.review_period = "30/60/90 Days"

    # OPTIONAL: seed areas of concern from low-rated KRAs
    # threshold = 3
    # for row in ev.get("kra_ratings", []):
    #     if (row.rating or 0) < threshold:
    #         pip.append("areas_of_concern", {
    #             "area": row.kra,
    #             "observed_concern": f"Rated {row.rating} in the last evaluation.",
    #         })

    pip.insert(ignore_permissions=True)
    return pip.name

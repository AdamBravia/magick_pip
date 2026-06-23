# -*- coding: utf-8 -*-
"""
Google Workspace integration for the PIP module.

STATUS: DORMANT. This is only ever called when PIP Settings >
`enable_google_integration` is ON. It needs Google Workspace ADMIN access to
set up Domain-Wide Delegation, plus these libs in the BACKEND + WORKER
containers:
    pip install google-api-python-client google-auth

Until then you can ignore this file entirely; the rest of the module works
without it.

Auth model (when enabled): Service Account with Domain-Wide Delegation. The
service account impersonates the meeting organizer (default: the line manager)
so the Meet link lands on the organizer's primary calendar. The impersonated
user must be a licensed Workspace user with Meet enabled. Secondary-domain
users in the same Workspace are fine.
"""

import json
import uuid
from datetime import timedelta

import frappe
from frappe.utils import get_datetime

DEFAULT_SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _get_service_account_info():
    """Load the service-account JSON. Prefers a mounted secret over a stored field."""
    # Option A (recommended for Docker/k8s): path to a mounted secret file
    key_path = frappe.get_site_config().get("pip_google_sa_key_path")
    if key_path:
        with open(key_path, "r") as f:
            return json.load(f)

    # Option B: encrypted JSON stored on PIP Settings (Password field)
    settings = frappe.get_cached_doc("PIP Settings")
    raw = settings.get_password("service_account_json", raise_exception=False)
    if raw:
        return json.loads(raw)

    frappe.throw("Google service-account credentials are not configured (PIP Settings).")


def _get_calendar_service(impersonate_email):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    info = _get_service_account_info()
    credentials = service_account.Credentials.from_service_account_info(
        info, scopes=DEFAULT_SCOPES, subject=impersonate_email
    )
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def create_meet_event(
    organizer_email,
    attendee_emails,
    summary,
    description,
    start_datetime,
    duration_minutes=45,
    timezone="Asia/Jakarta",
):
    """
    Create a Calendar event WITH a Google Meet link on the organizer's primary
    calendar. Returns {meet_link, event_id, html_link}.

    start_datetime is treated as local time in `timezone` (no UTC conversion):
    Google interprets the naive datetime using the timeZone field.
    """
    start = get_datetime(start_datetime)
    end = start + timedelta(minutes=duration_minutes)

    attendees = [{"email": e} for e in dict.fromkeys([a for a in attendee_emails if a])]

    body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start.isoformat(), "timeZone": timezone},
        "end": {"dateTime": end.isoformat(), "timeZone": timezone},
        "attendees": attendees,
        "conferenceData": {
            "createRequest": {
                "requestId": str(uuid.uuid4()),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
        "reminders": {"useDefault": True},
    }

    service = _get_calendar_service(organizer_email)
    created = (
        service.events()
        .insert(
            calendarId="primary",
            body=body,
            conferenceDataVersion=1,  # REQUIRED to actually generate a Meet link
            sendUpdates="all",        # email invites to attendees
        )
        .execute()
    )

    return {
        "meet_link": created.get("hangoutLink"),
        "event_id": created.get("id"),
        "html_link": created.get("htmlLink"),
    }


def reschedule_meet_event(organizer_email, event_id, start_datetime,
                          duration_minutes=45, timezone="Asia/Jakarta"):
    """Move an existing event to a new time (keeps the same Meet link)."""
    start = get_datetime(start_datetime)
    end = start + timedelta(minutes=duration_minutes)

    service = _get_calendar_service(organizer_email)
    event = service.events().get(calendarId="primary", eventId=event_id).execute()
    event["start"] = {"dateTime": start.isoformat(), "timeZone": timezone}
    event["end"] = {"dateTime": end.isoformat(), "timeZone": timezone}

    return service.events().update(
        calendarId="primary", eventId=event_id, body=event,
        conferenceDataVersion=1, sendUpdates="all",
    ).execute()


def cancel_meet_event(organizer_email, event_id):
    """Cancel the calendar event and notify attendees."""
    service = _get_calendar_service(organizer_email)
    service.events().delete(
        calendarId="primary", eventId=event_id, sendUpdates="all"
    ).execute()

"""Installation snippets shown in Admin > Tracking & Pixels and the integration package."""
from __future__ import annotations

from ..config import get_settings

DEFAULT_EVENTS = [
    ("signup_completed", "New Signup",
     "A new Unstop account has been successfully created.",
     "Call after the account-creation API call succeeds (e.g. in the success callback that shows the "
     "'Welcome' state). Pass the new account's internal id as dedupe_key."),
    ("event_registration_completed", "Event Registration",
     "A user has successfully registered for an event.",
     "Call when the event registration request returns success. dedupe_key: registration id."),
    ("competition_registration_completed", "Competition Registration",
     "A user has successfully registered for a competition.",
     "Call when the competition registration (team or solo) is confirmed. dedupe_key: registration id."),
    ("application_submitted", "Application Submission",
     "A user has successfully submitted an application.",
     "Call when the application submission is accepted by the server. dedupe_key: application id."),
    ("payment_completed", "Payment Completion",
     "A payment has been successfully confirmed.",
     "Call only after the payment gateway confirmation is verified by Unstop (not on redirect alone). "
     "dedupe_key: order/payment id; value: amount in INR."),
]


def tracker_url(versioned: bool = True) -> str:
    s = get_settings()
    return f"{s.public_tracker_url}/v1/trusttrack.js" if versioned else f"{s.public_tracker_url}/trusttrack.js"


def global_snippet() -> str:
    s = get_settings()
    return (
        "<!-- TrustTrack: install once on every page, before </head> -->\n"
        "<script>\n"
        "  window.TrustTrackConfig = {\n"
        f"    endpoint: \"{s.public_tracker_url}\",\n"
        "    cookieDomain: \".unstop.com\",   // share attribution across Unstop subdomains\n"
        "    debug: false\n"
        "  };\n"
        "  window.TrustTrack = window.TrustTrack || { q: [], track: function () { this.q.push(arguments); } };\n"
        "</script>\n"
        f"<script src=\"{tracker_url()}\" async></script>"
    )


def event_snippet(key: str) -> str:
    extra = ', value: ORDER_AMOUNT_INR' if key == "payment_completed" else ""
    return (
        f"<!-- TrustTrack: {key} — run ONLY after Unstop confirms the action succeeded -->\n"
        "<script>\n"
        f"  TrustTrack.track(\"{key}\", {{ dedupe_key: \"<UNSTOP_RECORD_ID>\"{extra} }});\n"
        "</script>"
    )


def noscript_note() -> str:
    return ("A plain <img> pixel cannot read the Click ID from browser storage, so the event must be sent via "
            "TrustTrack.track(), which loads the pixel with the stored Click ID.")

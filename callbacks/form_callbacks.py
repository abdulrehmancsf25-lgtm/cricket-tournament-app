"""Generic Create / Browse / Load / Update / Reset / Cancel behaviour for every input form.

Fixes & enhancements:
- Item 01: Full Records Browser & real Update mode by stable PK in every data-entry module.
- Item 02: Preserves ALL entered and loaded values on Update, validation errors, and DB errors;
           never wipes inputs unexpectedly.
- Item 10: Distinguishes Created vs Updated vs Unchanged feedback with exact record IDs.
- Item 13/14: Clear numeric validation distinguishing missing, non-numeric, negative, zero,
              and out-of-range values without browser stepMismatch swallowing input.
- Item 11/12/25/44: Refreshes record browser dropdowns automatically after any DB write.
"""

import datetime
import re

from dash import Input, Output, State, callback_context, html, no_update

from components.form_components import INVALID_CAPABLE, field_cid
from components.icons import DANGER, SUCCESS, INFO, icon
from database import queries
from database.auth import can_write_form, get_current_user
from database.connection import DB_CONFIG

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
    r"\.[A-Za-z]{2,}$"
)
_PERSON_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z\s'.-]*$")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,40}$")
_PHONE_RE = re.compile(r"^\+?[\d(][0-9\-\s()]{5,24}$")
_DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_HM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")
_STRICT_UINT_RE = re.compile(r"^\d+$")
_STRICT_SINT_RE = re.compile(r"^-?\d+$")
_STRICT_NUM_RE = re.compile(r"^-?(?:\d+\.?\d*|\.\d+)$")
_CRICKET_OVERS_RE = re.compile(r"^\d+(?:\.[0-5])?$")

_INDIVIDUAL_AWARD_TYPES = {
    "player of the match", "man of the match",
    "player of the series", "man of the series",
    "best batsman", "best bowler", "best fielder", "emerging player",
}
_TEAM_AWARD_TYPES = {"tournament champions", "runners-up"}


def validate_email(value, label="Email"):
    """Return an error string if ``value`` is not a valid email address, else None."""
    text = str(value or "").strip()
    if not text:
        return '"{}" is required.'.format(label)
    local_part = text.split("@", 1)[0] if "@" in text else ""
    if (
        not _EMAIL_RE.match(text)
        or ".." in text
        or local_part.startswith(".")
        or local_part.endswith(".")
    ):
        return '"{}" must be a valid email address (e.g. name@domain.com).'.format(label)
    return None


def validate_person_name(value, label="Full Name"):
    """Return an error string if ``value`` is not a valid alphabetic person/place name, else None."""
    text = str(value or "").strip()
    if not text:
        return '"{}" is required.'.format(label)
    if any(ch.isdigit() for ch in text):
        return '"{}" cannot contain numeric digits (entered: "{}").'.format(label, text)
    if not _PERSON_NAME_RE.match(text) or sum(ch.isalpha() for ch in text) < 2:
        return '"{}" must be a valid name containing letters only (at least 2 letters).'.format(label)
    return None


def validate_entity_name(value, label="Name"):
    """Return an error string if an entity name (team, season, venue, etc.) is purely numeric or lacks letters."""
    text = str(value or "").strip()
    if not text:
        return '"{}" is required.'.format(label)
    if not any(ch.isalpha() for ch in text):
        if any(ch.isdigit() for ch in text):
            return '"{}" cannot be a purely numeric value (entered: "{}"). Please include letters in the name.'.format(
                label, text
            )
        return '"{}" must contain alphabetic letters (entered: "{}").'.format(label, text)
    return None


def validate_username(value, label="Username"):
    """Return an error string if ``value`` is not a valid username (must include at least one letter)."""
    text = str(value or "").strip()
    if not text:
        return '"{}" is required.'.format(label)
    if not any(ch.isalpha() for ch in text):
        return '"{}" cannot be purely numeric (entered: "{}"). Include at least one letter.'.format(label, text)
    if not _USERNAME_RE.match(text):
        return '"{}" must be 3–40 characters using only letters, digits, ".", "_", or "-" (no spaces).'.format(label)
    return None


def validate_date(value, label="Date", no_future=False):
    """Return an error string if ``value`` is not a valid ISO calendar date (or in future when forbidden)."""
    text = str(value or "").strip()
    if not text:
        return '"{}" is required.'.format(label)
    if not _DATE_ISO_RE.match(text):
        return '"{}" must be a valid date in YYYY-MM-DD format.'.format(label)
    try:
        parsed = datetime.date.fromisoformat(text)
    except ValueError:
        return '"{}" must be a valid calendar date (YYYY-MM-DD).'.format(label)
    if parsed.year < 1900 or parsed.year > 2100:
        return '"{}" must have a realistic year between 1900 and 2100.'.format(label)
    if no_future:
        today = datetime.date.today()
        if parsed > today:
            return '"{}" cannot be later than today ({}).'.format(label, today.isoformat())
    return None


def validate_date_of_birth(value, label="Date of Birth"):
    """Return an error string if ``value`` is invalid or later than today, else None."""
    return validate_date(value, label=label, no_future=True)


def validate_time(value, label="Start Time"):
    """Return an error string if ``value`` is not a valid HH:MM 24-hour time, else None."""
    text = str(value or "").strip()
    if not text:
        return None
    if not _TIME_HM_RE.match(text):
        return '"{}" must be a valid 24-hour time (HH:MM, e.g. 18:30).'.format(label)
    return None


def validate_phone(value, label="Phone"):
    """Return an error string if ``value`` is not a valid phone number, else None."""
    text = str(value or "").strip()
    if not text:
        return '"{}" is required.'.format(label)
    digits = [ch for ch in text if ch.isdigit()]
    if (
        not _PHONE_RE.match(text)
        or len(digits) < 7
        or len(digits) > 15
        or text.count("(") != text.count(")")
        or all(d == "0" for d in digits)
    ):
        return '"{}" must be a valid phone number (7–15 digits, no letters, e.g. +92 300 1234567).'.format(label)
    return None


def validate_cricket_overs(value, label="Overs", lo=None, hi=None):
    """Validate cricket overs notation (e.g. 19.2 where decimal balls are .0 to .5)."""
    text = str(value).strip()
    if text.startswith("-"):
        return '"{}" cannot be negative (entered: {}).'.format(label, text)
    if not _CRICKET_OVERS_RE.match(text):
        return '"{}" must use valid cricket overs notation (digits only with .0 to .5 balls, e.g. 19.2; entered: "{}").'.format(
            label, text
        )
    num = float(text)
    if lo is not None and num < lo:
        return '"{}" must be at least {} (entered: {}).'.format(label, lo, text)
    if hi is not None and num > hi:
        return '"{}" must not exceed {} (entered: {}).'.format(label, hi, text)
    return None


def validate_age_experience(dob_value, exp_value, exp_label="Experience (years)"):
    """Ensure years of experience do not exceed the person's age derived from Date of Birth."""
    dob_str = str(dob_value or "").strip()
    exp_str = str(exp_value if exp_value is not None else "").strip()
    if not dob_str or not exp_str or not _DATE_ISO_RE.match(dob_str) or not _STRICT_UINT_RE.match(exp_str):
        return None
    try:
        dob = datetime.date.fromisoformat(dob_str)
    except ValueError:
        return None
    today = datetime.date.today()
    if dob > today:
        return None
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    exp = int(exp_str)
    if exp > age:
        return '"{}" ({}) cannot exceed the person\'s age ({} years based on Date of Birth).'.format(
            exp_label, exp, age
        )
    return None

_DROPDOWN_CLASS = "form-dropdown"
_DROPDOWN_INVALID_CLASS = "form-dropdown dd-invalid"


def _is_empty(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _default_value(spec):
    """The value a field shows after a Reset/Cancel or New Record."""
    ftype = spec["type"]
    if ftype in ("text", "email", "password", "time", "date", "textarea"):
        return spec.get("default", "")
    if ftype == "number":
        d = spec.get("default", None)
        return "" if d is None else str(d)
    if ftype in ("select", "radio"):
        return spec.get("default", None)
    if ftype == "switch":
        return bool(spec.get("default", False))
    return None


def _validate(fields, checks, values, is_update=False, form_key=None):
    """Return (error messages, set of offending field ids)."""
    fields = [f for f in fields if f.get("type") != "section"]
    errors = []
    bad = set()
    field_map = {f["id"]: f for f in fields}

    # For penalties, ignore hidden conditional inputs that do not apply to the chosen penalty_type
    hidden_penalty_fields = set()
    if form_key == "penalties":
        ptype_cur = values.get("penalty_type")
        if ptype_cur != "Fine":
            hidden_penalty_fields.update(["fine_amount", "currency"])
        if ptype_cur != "Run Penalty":
            hidden_penalty_fields.update(["runs_penalized", "run_penalty_innings"])
        if ptype_cur not in ("Suspension", "Ban"):
            hidden_penalty_fields.update(["suspension_matches", "suspension_start_date", "suspension_end_date"])

    for f in fields:
        fid = f["id"]
        if fid in hidden_penalty_fields:
            continue
        value = values.get(fid)

        # On user update, blank password+confirm means "keep existing password";
        # if either is entered, both must be provided, >= 6 chars, and match.
        if is_update and form_key == "users" and fid in ("password", "confirm_password"):
            pw_a = values.get("password")
            pw_b = values.get("confirm_password")
            if _is_empty(pw_a) and _is_empty(pw_b):
                continue

        if f.get("required") and _is_empty(value):
            errors.append('"{}" is required.'.format(f["label"]))
            bad.add(fid)
            continue

        if not _is_empty(value) and f["type"] in ("text", "email", "password", "textarea"):
            str_val = str(value).strip()
            if f.get("maxlength") and len(str_val) > f["maxlength"]:
                errors.append('"{}" must not exceed {} characters.'.format(f["label"], f["maxlength"]))
                bad.add(fid)
            if f.get("minlength") and len(str_val) < f["minlength"]:
                errors.append('"{}" must be at least {} characters long.'.format(f["label"], f["minlength"]))
                bad.add(fid)

        if f["type"] == "email" and not _is_empty(value):
            email_err = validate_email(value, f["label"])
            if email_err:
                errors.append(email_err)
                bad.add(fid)

        if f.get("name_only") and not _is_empty(value):
            name_err = validate_person_name(value, f["label"])
            if name_err:
                errors.append(name_err)
                bad.add(fid)

        if f.get("entity_name") and not _is_empty(value):
            ent_err = validate_entity_name(value, f["label"])
            if ent_err:
                errors.append(ent_err)
                bad.add(fid)

        if f.get("username") and not _is_empty(value):
            uname_err = validate_username(value, f["label"])
            if uname_err:
                errors.append(uname_err)
                bad.add(fid)

        if f.get("phone") and not _is_empty(value):
            phone_err = validate_phone(value, f["label"])
            if phone_err:
                errors.append(phone_err)
                bad.add(fid)

        if f["type"] == "time" and not _is_empty(value):
            time_err = validate_time(value, f["label"])
            if time_err:
                errors.append(time_err)
                bad.add(fid)

        if f["type"] == "date" and not _is_empty(value):
            no_fut = bool(f.get("no_future_date") or fid == "date_of_birth")
            date_err = validate_date(value, f["label"], no_future=no_fut)
            if date_err:
                errors.append(date_err)
                bad.add(fid)

        if f["type"] == "number" and not _is_empty(value):
            raw_str = str(value).strip()
            lo, hi = f.get("min"), f.get("max")

            if f.get("cricket_overs"):
                ov_err = validate_cricket_overs(raw_str, f["label"], lo=lo, hi=hi)
                if ov_err:
                    errors.append(ov_err)
                    bad.add(fid)
                continue

            if f.get("integer_only"):
                int_re = _STRICT_SINT_RE if (lo is not None and lo < 0) else _STRICT_UINT_RE
                if not int_re.match(raw_str):
                    errors.append(
                        '"{}" must be a valid whole number using digits only (entered: "{}").'.format(
                            f["label"], raw_str
                        )
                    )
                    bad.add(fid)
                    continue
                num = int(raw_str)
            else:
                if not _STRICT_NUM_RE.match(raw_str):
                    errors.append(
                        '"{}" must be a valid numeric value (entered: "{}").'.format(f["label"], raw_str)
                    )
                    bad.add(fid)
                    continue
                try:
                    num = float(raw_str)
                except (TypeError, ValueError):
                    errors.append('"{}" must be a valid numeric value.'.format(f["label"]))
                    bad.add(fid)
                    continue

            if f.get("no_future_year"):
                cur_year = datetime.date.today().year
                if num > cur_year:
                    errors.append(
                        '"{}" cannot be in the future (entered: {}; current year is {}).'.format(
                            f["label"], num, cur_year
                        )
                    )
                    bad.add(fid)
                    continue

            if lo is not None and num < lo:
                if lo == 0 and num < 0:
                    errors.append('"{}" cannot be negative (entered: {}).'.format(f["label"], value))
                else:
                    errors.append('"{}" must be at least {} (entered: {}).'.format(f["label"], lo, value))
                bad.add(fid)
            elif hi is not None and num > hi:
                errors.append('"{}" must not exceed {} (entered: {}).'.format(f["label"], hi, value))
                bad.add(fid)

    # Coaches & Officials: Experience cannot exceed age from Date of Birth
    if form_key in ("coaches", "officials"):
        if "date_of_birth" not in bad and "experience_years" not in bad:
            exp_age_err = validate_age_experience(
                values.get("date_of_birth"), values.get("experience_years"), "Experience (years)"
            )
            if exp_age_err:
                errors.append(exp_age_err)
                bad.update(["date_of_birth", "experience_years"])

    # Penalty-specific crisp validation (Items 13 & 14)
    if form_key == "penalties":
        ptype = values.get("penalty_type")
        if ptype == "Fine":
            raw_fine = values.get("fine_amount")
            if _is_empty(raw_fine):
                errors.append('"Fine Amount" is required when "Penalty Type" is "Fine".')
                bad.add("fine_amount")
            elif "fine_amount" not in bad:
                try:
                    fval = float(str(raw_fine).strip())
                    if fval < 0:
                        errors.append('"Fine Amount" cannot be negative (entered: {}).'.format(raw_fine))
                        bad.add("fine_amount")
                    elif fval == 0:
                        errors.append('"Fine Amount" must be greater than 0 for a Fine penalty.')
                        bad.add("fine_amount")
                except (TypeError, ValueError):
                    errors.append('"Fine Amount" must be a valid numeric value.')
                    bad.add("fine_amount")
        elif ptype == "Run Penalty":
            raw_runs = values.get("runs_penalized")
            if _is_empty(raw_runs):
                errors.append('"Runs Penalized" is required when "Penalty Type" is "Run Penalty".')
                bad.add("runs_penalized")
            elif "runs_penalized" not in bad:
                try:
                    rval = float(str(raw_runs).strip())
                    if rval <= 0 or rval != int(rval):
                        errors.append('"Runs Penalized" must be a positive whole number (> 0).')
                        bad.add("runs_penalized")
                except (TypeError, ValueError):
                    errors.append('"Runs Penalized" must be a valid whole number.')
                    bad.add("runs_penalized")
        elif ptype in ("Suspension", "Ban"):
            s_start = values.get("suspension_start_date")
            s_end = values.get("suspension_end_date")
            s_cnt = values.get("suspension_matches")
            p_date = values.get("penalty_date")
            if ptype == "Suspension" and _is_empty(s_cnt) and _is_empty(s_end):
                errors.append('Provide "Suspension (matches)" or "Suspension End Date" for a Suspension penalty.')
                bad.add("suspension_matches")
            eff_start = s_start if not _is_empty(s_start) else p_date
            if not _is_empty(eff_start) and not _is_empty(s_end) and str(s_end) < str(eff_start):
                if not _is_empty(s_start):
                    errors.append('"Suspension End Date" must be on or after "Suspension Start Date".')
                    bad.update(["suspension_start_date", "suspension_end_date"])
                else:
                    errors.append('"Suspension End Date" must be on or after "Penalty Date".')
                    bad.update(["penalty_date", "suspension_end_date"])

    # Lineup Playing XI vs Reserve validation (Items 06 & 35)
    if form_key == "lineups":
        is_xi = bool(values.get("is_playing_xi", True))
        if is_xi and _is_empty(values.get("batting_order")):
            errors.append('"Batting Order" (1–11) is required for Playing XI selections.')
            bad.add("batting_order")
        if not is_xi:
            if values.get("is_captain"):
                errors.append("A Reserve / Substitute player cannot be designated Captain.")
                bad.add("is_captain")
            if values.get("is_wicket_keeper"):
                errors.append("A Reserve / Substitute player cannot be designated Wicket-Keeper.")
                bad.add("is_wicket_keeper")

    # Award recipient XOR, category alignment & match-award validation (Item 24)
    if form_key == "awards":
        has_player = not _is_empty(values.get("player"))
        has_team = not _is_empty(values.get("team"))
        if has_player == has_team:
            errors.append('Select either a "Player" OR a "Team" recipient (not both and not neither).')
            bad.update(["player", "team"])
        else:
            atype_raw = str(values.get("award_type") or "").strip()
            atype = atype_raw.lower()
            if atype in _INDIVIDUAL_AWARD_TYPES and not has_player:
                errors.append('"{}" is an individual award and must be assigned to a Player (not a Team).'.format(atype_raw))
                bad.update(["player", "team"])
            elif atype in _TEAM_AWARD_TYPES and not has_team:
                errors.append('"{}" is a team award and must be assigned to a Team (not a Player).'.format(atype_raw))
                bad.update(["player", "team"])
        atype_m = str(values.get("award_type") or "").strip().lower()
        if atype_m in ("player of the match", "man of the match") and _is_empty(values.get("match")):
            errors.append('"Match" is required for match-specific awards ("{}").'.format(values.get("award_type")))
            bad.add("match")

    # Match-specific toss, participants, status & winner validation (Items 04 & 17)
    if form_key == "matches":
        t1 = values.get("team_1")
        t2 = values.get("team_2")
        participants = {str(t) for t in (t1, t2) if not _is_empty(t)}
        tw = values.get("toss_winner")
        td = values.get("toss_decision")
        if not _is_empty(tw) and _is_empty(td):
            errors.append('"Toss Decision" ("Bat" or "Bowl") is required once a Toss Winner is selected.')
            bad.add("toss_decision")
        if _is_empty(tw) and not _is_empty(td):
            errors.append('"Toss Winner" must be selected before choosing a "Toss Decision".')
            bad.update(["toss_winner", "toss_decision"])
        if not _is_empty(tw) and participants and str(tw) not in participants:
            errors.append('"Toss Winner" must be either Team 1 or Team 2.')
            bad.add("toss_winner")

        st = values.get("status")
        rt = values.get("result_type")
        wt = values.get("winner_team")
        if not _is_empty(wt) and participants and str(wt) not in participants:
            errors.append('"Winner" must be either Team 1 or Team 2.')
            bad.add("winner_team")
        if st != "Completed" and not _is_empty(wt):
            errors.append('"Winner" can only be selected when Match Status is "Completed".')
            bad.add("winner_team")
        if st in ("Scheduled", "Live", "Postponed") and not _is_empty(rt) and rt != "Yet to Play":
            errors.append('"Result Type" must be "Yet to Play" while Match Status is "{}".'.format(st))
            bad.add("result_type")
        if st == "Abandoned" and not _is_empty(rt) and rt not in ("Abandoned", "No Result", "Yet to Play"):
            errors.append('"Result Type" must be "Abandoned" or "No Result" when Match Status is "Abandoned".')
            bad.add("result_type")
        if st == "Completed":
            if rt == "Yet to Play":
                errors.append('"Result Type" cannot be "Yet to Play" for a Completed match.')
                bad.add("result_type")
            if rt in ("Runs", "Wickets", "Super Over") and _is_empty(wt):
                errors.append('"Winner" is required for a decisive Completed match (Result Type: {}).'.format(rt))
                bad.add("winner_team")
            if rt in ("Tie", "Draw", "No Result", "Abandoned") and not _is_empty(wt):
                errors.append('"Winner" must be blank when Result Type is "{}".'.format(rt))
                bad.add("winner_team")

    # Scorecard / Batting / Bowling cross-field cricket consistency checks
    if form_key == "scorecards":
        if "total_runs" not in bad and "extras" not in bad:
            tr_raw = values.get("total_runs")
            ex_raw = values.get("extras")
            if not _is_empty(tr_raw) and not _is_empty(ex_raw):
                if int(str(tr_raw).strip()) < int(str(ex_raw).strip()):
                    errors.append('"Total Runs" ({}) cannot be less than "Extras" ({}).'.format(tr_raw, ex_raw))
                    bad.update(["total_runs", "extras"])

    if form_key == "batting":
        if not (bad & {"runs_scored", "balls_faced", "fours", "sixes"}):
            runs = int(str(values.get("runs_scored")).strip()) if not _is_empty(values.get("runs_scored")) else 0
            balls_empty = _is_empty(values.get("balls_faced"))
            balls = int(str(values.get("balls_faced")).strip()) if not balls_empty else 0
            fours = int(str(values.get("fours")).strip()) if not _is_empty(values.get("fours")) else 0
            sixes = int(str(values.get("sixes")).strip()) if not _is_empty(values.get("sixes")) else 0
            boundary_runs = (fours * 4) + (sixes * 6)
            if runs < boundary_runs:
                errors.append(
                    '"Runs Scored" ({}) cannot be less than boundary runs ({} fours + {} sixes = {}).'.format(
                        runs, fours, sixes, boundary_runs
                    )
                )
                bad.update(["runs_scored", "fours", "sixes"])
            if not balls_empty:
                if (fours + sixes) > balls:
                    errors.append(
                        'Total boundaries ({} fours + {} sixes = {}) cannot exceed "Balls Faced" ({}).'.format(
                            fours, sixes, fours + sixes, balls
                        )
                    )
                    bad.update(["balls_faced", "fours", "sixes"])
                elif runs > 0 and balls == 0:
                    errors.append('"Balls Faced" must be greater than 0 when "Runs Scored" is {}.'.format(runs))
                    bad.update(["runs_scored", "balls_faced"])

    if form_key == "bowling":
        if not (bad & {"overs_bowled", "maidens", "runs_conceded", "wickets", "wides", "no_balls"}):
            ov_raw = str(values.get("overs_bowled") or "0").strip()
            parts = ov_raw.split(".")
            comp_overs = int(parts[0]) if parts[0] else 0
            rem_balls = int(parts[1]) if len(parts) == 2 else 0
            total_balls = comp_overs * 6 + rem_balls
            maidens = int(str(values.get("maidens")).strip()) if not _is_empty(values.get("maidens")) else 0
            runs_c = int(str(values.get("runs_conceded")).strip()) if not _is_empty(values.get("runs_conceded")) else 0
            wkts = int(str(values.get("wickets")).strip()) if not _is_empty(values.get("wickets")) else 0
            wides = int(str(values.get("wides")).strip()) if not _is_empty(values.get("wides")) else 0
            nbs = int(str(values.get("no_balls")).strip()) if not _is_empty(values.get("no_balls")) else 0
            if maidens > comp_overs:
                errors.append('"Maidens" ({}) cannot exceed completed overs bowled ({}).'.format(maidens, comp_overs))
                bad.update(["maidens", "overs_bowled"])
            if runs_c < (wides + nbs) and not _is_empty(values.get("runs_conceded")):
                errors.append(
                    '"Runs Conceded" ({}) cannot be less than wides + no-balls ({} + {} = {}).'.format(
                        runs_c, wides, nbs, wides + nbs
                    )
                )
                bad.update(["runs_conceded", "wides", "no_balls"])
            if total_balls > 0 and rem_balls == 0 and maidens == comp_overs and runs_c > 0:
                errors.append(
                    '"Runs Conceded" must be 0 when every bowled over is a maiden ({} maidens in {} overs).'.format(
                        maidens, comp_overs
                    )
                )
                bad.update(["maidens", "runs_conceded"])
            if wkts > 0 and (total_balls + wides + nbs) == 0:
                errors.append('"Overs Bowled" must be greater than 0 when wickets taken is {}.'.format(wkts))
                bad.update(["overs_bowled", "wickets"])

    for check in checks:
        kind = check["type"]

        if kind == "date_order":
            start = values.get(check["start"])
            end = values.get(check["end"])
            if start and end and str(end) < str(start):
                errors.append(check.get(
                    "message", "The end date must be on or after the start date."
                ))
                bad.update([check["start"], check["end"]])

        elif kind == "not_equal":
            vals = [values.get(fid) for fid in check["fields"]]
            if all(v not in (None, "") for v in vals) and len(set(vals)) == 1:
                errors.append(check.get(
                    "message", "The selected values must be different."
                ))
                bad.update(check["fields"])

        elif kind == "match":
            a, b = [values.get(fid) for fid in check["fields"]]
            if not _is_empty(a) and not _is_empty(b) and a != b:
                errors.append(check.get("message", "Values do not match."))
                bad.update(check["fields"])

        elif kind == "require_when":
            if values.get(check["when"]) == check["equals"]:
                for required_id in check["require"]:
                    if _is_empty(values.get(required_id)):
                        target = field_map.get(required_id, {})
                        when = field_map.get(check["when"], {})
                        errors.append(
                            '"{}" is required when "{}" is "{}".'.format(
                                target.get("label", required_id),
                                when.get("label", check["when"]),
                                check["equals"],
                            )
                        )
                        bad.add(required_id)

    return errors, bad


def _form_record(form):
    record = form.get("record")
    if record:
        return record
    title = form.get("title", "")
    for prefix in ("Add New ", "Add "):
        if title.startswith(prefix):
            return title[len(prefix):]
    return title or "Record"


def _created_alert(record, record_id=None):
    id_suffix = " (ID #{})".format(record_id) if record_id else ""
    return html.Div(
        [
            html.Div(
                [icon("check", 16, SUCCESS),
                 html.Strong("{} created in MySQL{}.".format(record, id_suffix))],
                className="alert-line",
            ),
            html.Small(
                "New {} record inserted into '{}' and records browser refreshed.".format(
                    record.lower(), DB_CONFIG["database"]
                ),
                className="alert-note",
            ),
        ]
    )


def _updated_alert(record, record_id, changed=True):
    if changed:
        title = "{} #{} updated in MySQL.".format(record, record_id)
        note = "Changes have been saved. The record remains loaded with all your values preserved."
        ic_name, ic_col = "check", SUCCESS
    else:
        title = "{} #{} — no changes detected.".format(record, record_id)
        note = "Submitted values match the existing database record. All fields remain preserved."
        ic_name, ic_col = "info", INFO
    return html.Div(
        [
            html.Div([icon(ic_name, 16, ic_col), html.Strong(title)], className="alert-line"),
            html.Small(note, className="alert-note"),
        ]
    )


def _loaded_alert(record, record_id):
    return html.Div(
        [
            html.Div(
                [icon("edit", 16, INFO),
                 html.Strong("Editing {} #{}".format(record, record_id))],
                className="alert-line",
            ),
            html.Small(
                "Modify only the fields you want to change and click 'Update Loaded Record'. "
                "Click 'New Record' to return to Create mode.",
                className="alert-note",
            ),
        ]
    )


def _error_alert(errors):
    return html.Div(
        [
            html.Div(
                [icon("info", 16, "currentColor"),
                 html.Strong("Validation — {} issue{} found".format(
                     len(errors), "" if len(errors) == 1 else "s"))],
                className="alert-line",
            ),
            html.Ul([html.Li(e) for e in errors]),
        ]
    )


def _db_error_alert(exc, action="Save"):
    friendly = queries.format_db_error(exc)
    return html.Div(
        [
            html.Div(
                [icon("alert", 16, DANGER),
                 html.Strong("Could Not {} Record".format(action))],
                className="alert-line",
            ),
            html.Small(friendly, className="alert-note"),
        ]
    )


def _no_record_loaded_alert():
    return html.Div(
        [
            html.Div(
                [icon("info", 16, INFO),
                 html.Strong("No existing record loaded")],
                className="alert-line",
            ),
            html.Small(
                "Select a record from 'Load Existing Record to Edit' above before clicking Update, "
                "or click 'Save New Record' to create a new entry. Your entered values have been preserved.",
                className="alert-note",
            ),
        ]
    )


def _cancel_alert():
    return html.Div(
        [icon("refresh", 16, INFO),
         html.Span("Form cleared — switched back to Create New mode and restored defaults.")],
        className="alert-line",
    )


def _unsaved_warning_alert(action_label):
    return html.Div(
        [
            html.Div(
                [icon("alert", 16, "#B45309"),
                 html.Strong("Unsaved changes detected")],
                className="alert-line",
            ),
            html.Small(
                "Your entered values have been preserved. Click '{}' once more to confirm discarding your changes.".format(
                    action_label
                ),
                className="alert-note",
            ),
        ]
    )


def _norm_cmp(val):
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return s


def _is_form_dirty(fields, current_values, defaults, loaded_edit_id, form_key):
    cur_norm = [_norm_cmp(v) for v in current_values]
    if loaded_edit_id is not None:
        rec = queries.get_record(form_key, loaded_edit_id)
        if not rec:
            return cur_norm != [_norm_cmp(d) for d in defaults]
        loaded_norm = [_norm_cmp(rec.get(f["id"], _default_value(f))) for f in fields]
        return cur_norm != loaded_norm
    return cur_norm != [_norm_cmp(d) for d in defaults]


# ----------------------------------------------------------------------
# Callback factory
# ----------------------------------------------------------------------

def register_form_callbacks(app, forms):
    """Register CRUD + Record Browser callbacks for every form spec."""
    for form in forms:
        _register_one(app, form)


def _register_one(app, form):
    key = form["key"]
    fields = [f for f in form["fields"] if f.get("type") != "section"]
    checks = form.get("checks", [])
    cids = {f["id"]: field_cid(key, f["id"]) for f in fields}

    # Refresh the Records Browser options whenever db-refresh-signal updates
    if key != "roles":
        @app.callback(
            Output("edit-select-{}".format(key), "options"),
            Input("db-refresh-signal", "data"),
            prevent_initial_call=True,
        )
        def _refresh_picker(_sig, _k=key):
            return queries.list_records(_k)

        _refresh_picker.__name__ = "refresh_picker_{}".format(key.replace("-", "_"))

    value_outputs = [Output(cids[f["id"]], "value", allow_duplicate=True) for f in fields]
    invalid_outputs = [
        Output(cids[f["id"]], "invalid")
        for f in fields if f["type"] in INVALID_CAPABLE
    ]
    class_outputs = [
        Output(cids[f["id"]], "className")
        for f in fields if f["type"] == "select"
    ]
    alert_outputs = [
        Output("alert-{}".format(key), "children"),
        Output("alert-{}".format(key), "color"),
        Output("alert-{}".format(key), "is_open"),
    ]
    mode_outputs = [
        Output("edit-id-{}".format(key), "data"),
        Output("edit-select-{}".format(key), "value", allow_duplicate=True),
        Output("mode-badge-{}".format(key), "children"),
        Output("mode-badge-{}".format(key), "color"),
        Output("reset-armed-{}".format(key), "data"),
    ]
    signal_output = [Output("db-refresh-signal", "data", allow_duplicate=True)]
    outputs = value_outputs + invalid_outputs + class_outputs + alert_outputs + mode_outputs + signal_output

    inputs = [
        Input("save-{}".format(key), "n_clicks"),
        Input("update-{}".format(key), "n_clicks"),
        Input("reset-{}".format(key), "n_clicks"),
        Input("cancel-{}".format(key), "n_clicks"),
        Input("new-mode-{}".format(key), "n_clicks"),
        Input("edit-select-{}".format(key), "value"),
    ]
    states = [State(cids[f["id"]], "value") for f in fields] + [
        State("edit-id-{}".format(key), "data"),
        State("reset-armed-{}".format(key), "data"),
        State("db-refresh-signal", "data"),
    ]

    n_invalid = len(invalid_outputs)
    n_class = len(class_outputs)
    invalid_ok = [False] * n_invalid
    class_ok = [_DROPDOWN_CLASS] * n_class
    alert_closed = ["", "secondary", False]

    @app.callback(
        outputs,
        inputs,
        states,
        running=[
            (Output("save-{}".format(key), "disabled"), True, False),
            (Output("update-{}".format(key), "disabled"), True, False),
        ],
        prevent_initial_call=True,
    )
    def handler(_save, _update, _reset, _cancel, _new_mode, selected_edit_id, *state_args):
        if not callback_context.triggered:
            return [no_update] * len(outputs)
        trig_entry = callback_context.triggered[0]
        triggered = trig_entry["prop_id"].split(".")[0]
        if triggered != "edit-select-{}".format(key) and not trig_entry.get("value"):
            return [no_update] * len(outputs)

        values = state_args[:-3]
        loaded_edit_id = state_args[-3]
        reset_armed = bool(state_args[-2])
        refresh_count = state_args[-1]
        current_values = list(values)
        defaults = [_default_value(f) for f in fields]
        record_name = _form_record(form)

        def pack(vals, invalids, classes, alert, edit_id=no_update, picker_val=no_update,
                 badge_txt=no_update, badge_col=no_update, armed=False, signal=no_update):
            return (
                vals + invalids + classes + list(alert)
                + [edit_id, picker_val, badge_txt, badge_col, armed, signal]
            )

        # ---------------- Record Browser selection: Load existing record into Edit mode ---
        if triggered == "edit-select-{}".format(key):
            if not selected_edit_id:
                # Cleared picker -> return to Create mode without wiping unsaved edits unexpectedly
                return pack(
                    [no_update] * len(fields), invalid_ok, class_ok, alert_closed,
                    edit_id=None, picker_val=no_update,
                    badge_txt="Create New", badge_col="success",
                )
            rec = queries.get_record(key, selected_edit_id)
            if not rec:
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_error_alert(["Selected {} record (#{}) could not be found.".format(record_name, selected_edit_id)]), "warning", True],
                    edit_id=None, picker_val=None,
                    badge_txt="Create New", badge_col="success",
                )
            loaded_vals = []
            for f in fields:
                raw_v = rec.get(f["id"], _default_value(f))
                if f["type"] == "number":
                    loaded_vals.append("" if raw_v is None else str(raw_v))
                else:
                    loaded_vals.append(raw_v)
            return pack(
                loaded_vals, invalid_ok, class_ok,
                [_loaded_alert(record_name, selected_edit_id), "info", True],
                edit_id=int(selected_edit_id), picker_val=no_update,
                badge_txt="Editing #{}".format(selected_edit_id), badge_col="warning",
            )

        # ---------------- New Record button: explicit switch to Create mode ---
        if triggered == "new-mode-{}".format(key):
            return pack(
                defaults, invalid_ok, class_ok, alert_closed,
                edit_id=None, picker_val=None,
                badge_txt="Create New", badge_col="success",
            )

        # ---------------- Save New Record: validate + RBAC + INSERT ---
        if triggered == "save-{}".format(key):
            current_user = get_current_user()
            if not current_user or not can_write_form(current_user.get("role"), key):
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_error_alert(["Permission denied: your role cannot create records in '{}'.".format(key)]), "danger", True],
                )

            if loaded_edit_id is not None:
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_error_alert([
                        "Record #{} is currently loaded in Edit mode. Click 'Update Loaded Record' to save changes to it, "
                        "or click 'New Record' first to create a separate entry.".format(loaded_edit_id)
                    ]), "warning", True],
                )

            value_map = {f["id"]: values[i] for i, f in enumerate(fields)}
            errors, bad = _validate(fields, checks, value_map, is_update=False, form_key=key)
            invalids = [f["id"] in bad for f in fields if f["type"] in INVALID_CAPABLE]
            classes = [
                _DROPDOWN_INVALID_CLASS if f["id"] in bad else _DROPDOWN_CLASS
                for f in fields if f["type"] == "select"
            ]
            if errors:
                return pack(current_values, invalids, classes, [_error_alert(errors), "danger", True])

            try:
                record_id = queries.insert_record(key, value_map, current_user=current_user)
            except Exception as exc:
                return pack(current_values, invalid_ok, class_ok, [_db_error_alert(exc, "Save"), "danger", True])

            # For lineups, keep Match and Team selected so adding players 1..11 is smooth!
            if key == "lineups":
                next_vals = list(defaults)
                for i, f in enumerate(fields):
                    if f["id"] in ("match", "team"):
                        next_vals[i] = current_values[i]
                    elif f["id"] == "batting_order" and current_values[i] not in (None, ""):
                        try:
                            nxt = int(str(current_values[i]).strip()) + 1
                            next_vals[i] = str(nxt) if nxt <= 11 else ""
                        except (TypeError, ValueError):
                            pass
            else:
                next_vals = defaults

            return pack(
                next_vals, invalid_ok, class_ok,
                [_created_alert(record_name, record_id), "success", True],
                edit_id=None, picker_val=None,
                badge_txt="Create New", badge_col="success",
                signal=(refresh_count or 0) + 1,
            )

        # ---------------- Update Loaded Record: preserve values + real UPDATE ---
        if triggered == "update-{}".format(key):
            current_user = get_current_user()
            if not current_user or not can_write_form(current_user.get("role"), key):
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_error_alert(["Permission denied: your role cannot update records in '{}'.".format(key)]), "danger", True],
                )

            if loaded_edit_id is None:
                # Item 02: NEVER clear entered values when Update is clicked with no loaded record!
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_no_record_loaded_alert(), "info", True],
                )

            value_map = {f["id"]: values[i] for i, f in enumerate(fields)}
            errors, bad = _validate(fields, checks, value_map, is_update=True, form_key=key)
            invalids = [f["id"] in bad for f in fields if f["type"] in INVALID_CAPABLE]
            classes = [
                _DROPDOWN_INVALID_CLASS if f["id"] in bad else _DROPDOWN_CLASS
                for f in fields if f["type"] == "select"
            ]
            if errors:
                return pack(current_values, invalids, classes, [_error_alert(errors), "danger", True])

            try:
                res = queries.update_record(key, loaded_edit_id, value_map, current_user=current_user)
            except Exception as exc:
                return pack(current_values, invalid_ok, class_ok, [_db_error_alert(exc, "Update"), "danger", True])

            changed = bool(res.get("changed"))
            # Item 02 & 10: Keep record selected & preserve ALL values after successful update!
            return pack(
                current_values, invalid_ok, class_ok,
                [_updated_alert(record_name, loaded_edit_id, changed=changed), "success" if changed else "info", True],
                edit_id=loaded_edit_id, picker_val=loaded_edit_id,
                badge_txt="Editing #{}".format(loaded_edit_id), badge_col="warning",
                signal=(refresh_count or 0) + 1,
            )

        # ---------------- Reset: explicit restore defaults (with unsaved-change guard, Item 02) ---
        if triggered == "reset-{}".format(key):
            if not reset_armed and _is_form_dirty(fields, current_values, defaults, loaded_edit_id, key):
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_unsaved_warning_alert("Reset"), "warning", True],
                    armed=True,
                )
            return pack(
                defaults, invalid_ok, class_ok, alert_closed,
                edit_id=None, picker_val=None,
                badge_txt="Create New", badge_col="success",
                armed=False,
            )

        # ---------------- Cancel: explicit clear + notice (with unsaved-change guard, Item 02) ---
        if triggered == "cancel-{}".format(key):
            if not reset_armed and _is_form_dirty(fields, current_values, defaults, loaded_edit_id, key):
                return pack(
                    current_values, invalid_ok, class_ok,
                    [_unsaved_warning_alert("Cancel"), "warning", True],
                    armed=True,
                )
            return pack(
                defaults, invalid_ok, class_ok,
                [_cancel_alert(), "info", True],
                edit_id=None, picker_val=None,
                badge_txt="Create New", badge_col="success",
                armed=False,
            )

        return [no_update] * len(outputs)

    handler.__name__ = "handle_{}_form".format(key.replace("-", "_"))

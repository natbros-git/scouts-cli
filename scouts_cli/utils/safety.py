"""
Safety confirmation utilities for operations that reach or change real
records: sending messages and recording advancement.

Requires the user to type a confirmation code before sending messages through
BSA Internet Advancement or writing advancement entries. This prevents AI
agents from emailing scout families or changing records without explicit
human approval.

Confirmation Methods:
- GUI Dialog (default): a system modal dialog (osascript / PowerShell /
  zenity / kdialog). Used whether or not a TTY is attached.
- Terminal: input() prompt, only when SCOUTS_TERMINAL_CONFIRM=1 is set (for
  humans without a desktop session).

Modeled after the Symphony CLI safety module.
"""

import json
import os
import sys
import secrets
import subprocess
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from ..config import TOKEN_DIR

AUDIT_DIR = os.path.join(TOKEN_DIR, "audit")


def _show_gui_dialog(title: str, message: str, code: str) -> Optional[str]:
    """
    Show a GUI dialog for confirmation code entry.

    Supports macOS (osascript), Windows (PowerShell), and Linux (zenity/kdialog).

    Returns:
        User's input string, or None if cancelled/error
    """
    platform = sys.platform
    # Title and message carry agent-supplied text (subject, body). They are
    # passed to the dialog as data (argv / environment), never spliced into
    # script source, so quotes or $() in them cannot run code.
    dialog_message = f"{message}\n\nTo proceed, type exactly: {code}\n(Leave empty to cancel)"

    if platform == 'darwin':
        script = (
            'on run argv\n'
            '  set userInput to text returned of (display dialog (item 1 of argv) '
            'default answer "" with title (item 2 of argv) '
            'buttons {"Cancel", "Confirm"} default button "Confirm" '
            'with icon caution)\n'
            '  return userInput\n'
            'end run'
        )
        try:
            result = subprocess.run(
                ['osascript', '-e', script, dialog_message, title],
                capture_output=True,
                text=True,
                timeout=120
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except (subprocess.TimeoutExpired, subprocess.SubprocessError):
            return None

    elif platform == 'win32':
        ps_script = (
            'Add-Type -AssemblyName Microsoft.VisualBasic; '
            '[Microsoft.VisualBasic.Interaction]::InputBox('
            '$env:SCOUTS_DIALOG_MESSAGE, $env:SCOUTS_DIALOG_TITLE, "")'
        )
        env = dict(os.environ,
                   SCOUTS_DIALOG_MESSAGE=dialog_message,
                   SCOUTS_DIALOG_TITLE=title)
        try:
            result = subprocess.run(
                ['powershell', '-NoProfile', '-Command', ps_script],
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except (subprocess.TimeoutExpired, subprocess.SubprocessError):
            return None

    else:
        try:
            result = subprocess.run(
                ['zenity', '--entry', '--title', title,
                 '--text', dialog_message, '--width', '400'],
                capture_output=True,
                text=True,
                timeout=120
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except FileNotFoundError:
            pass
        except (subprocess.TimeoutExpired, subprocess.SubprocessError):
            return None

        try:
            result = subprocess.run(
                ['kdialog', '--title', title, '--inputbox', dialog_message],
                capture_output=True,
                text=True,
                timeout=120
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except FileNotFoundError:
            pass
        except (subprocess.TimeoutExpired, subprocess.SubprocessError):
            return None

        return None


def generate_confirmation_code(prefix: str = "SEND") -> str:
    """
    Generate a short random code like 'SEND-7X3K'.

    Uses only unambiguous characters (no 0/O, 1/I/L confusion).
    """
    alphabet = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
    suffix = ''.join(secrets.choice(alphabet) for _ in range(4))
    return f"{prefix}-{suffix}"


def _terminal_confirm_enabled() -> bool:
    """Terminal confirmation is opt-in.

    The code is printed in the same terminal the command runs in, so an agent
    driving a pseudo-terminal could read it and type it back. A human who has
    no GUI (e.g. over SSH) sets SCOUTS_TERMINAL_CONFIRM=1 in their own shell.
    """
    return os.environ.get('SCOUTS_TERMINAL_CONFIRM', '').lower() in ('1', 'true', 'yes')


def _terminal_prompt(heading: str, impact: str, code: str) -> Optional[str]:
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"  {heading}", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)
    print(f"\n{impact}", file=sys.stderr)
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"To proceed, type exactly: {code}", file=sys.stderr)
    print("(or press Enter to cancel)", file=sys.stderr)
    print(f"{'='*60}\n", file=sys.stderr)
    try:
        return input("Confirmation: ").strip()
    except (EOFError, KeyboardInterrupt):
        return None


def _confirm(operation: str, title: str, heading: str, impact: str,
             code_prefix: str, audit: dict) -> Tuple[bool, Optional[str]]:
    """Show the impact, require the typed code, and log the attempt."""
    code = generate_confirmation_code(code_prefix)

    if _terminal_confirm_enabled():
        response = _terminal_prompt(heading, impact, code)
    else:
        response = _show_gui_dialog(title=title, message=f"{heading}\n\n{impact}",
                                    code=code)
        if response is None:
            print("\nConfirmation dialog was cancelled or could not be shown; "
                  "nothing was done. Without a desktop session, set "
                  "SCOUTS_TERMINAL_CONFIRM=1 in your own shell to confirm in "
                  "the terminal.", file=sys.stderr)

    confirmed = response == code
    if not confirmed:
        if response:
            print(f"\nConfirmation failed. Expected '{code}', got '{response}'",
                  file=sys.stderr)
        elif response is not None:
            print("\nCancelled.", file=sys.stderr)
    _write_audit({
        "operation": operation,
        "confirmed": confirmed,
        "confirmation_code": code if confirmed else None,
        **audit,
    })
    return (True, code) if confirmed else (False, None)


def confirm_send_message(
    recipient_count: int,
    subject: str,
    body_preview: str,
    to_count: int = 0,
    bcc_count: int = 0,
    org_guid: Optional[str] = None,
    member_ids: Optional[List[int]] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Require user confirmation before sending a message through BSA messaging.

    CANNOT be bypassed. This is intentional — agents should not send emails
    to scout families without a human explicitly approving each message.

    Returns:
        Tuple of (confirmed: bool, confirmation_code: str or None)
    """
    if len(body_preview) > 200:
        body_preview = body_preview[:200] + '...'

    recipient_parts = []
    if to_count:
        recipient_parts.append(f"{to_count} To")
    if bcc_count:
        recipient_parts.append(f"{bcc_count} BCC")
    recipient_summary = ', '.join(recipient_parts) if recipient_parts else f"{recipient_count} recipients"

    impact = (
        f"Recipients: {recipient_summary}\n"
        f"Subject: {subject}\n"
        f"Message: {body_preview}"
    )
    return _confirm(
        operation="send-message",
        title="Scouts CLI - Confirm Send Message",
        heading="SENDING EMAIL VIA BSA INTERNET ADVANCEMENT",
        impact=impact,
        code_prefix="SEND",
        audit={
            "subject": subject,
            "recipient_count": recipient_count,
            "org_guid": org_guid,
            "member_ids": member_ids or [],
        },
    )


def _preview_list(items: List[str], limit: int = 12) -> str:
    shown = [f"  - {i}" for i in items[:limit]]
    if len(items) > limit:
        shown.append(f"  ... and {len(items) - limit} more")
    return "\n".join(shown)


def confirm_bulk_entry(
    org_guid: str,
    adventure_id: int,
    version_id: int,
    scouts: List[str],
    requirements: List[str],
    completion_date: str,
    approve: bool,
    user_ids: List[int],
    requirement_ids: List[int],
) -> Tuple[bool, Optional[str]]:
    """
    Require user confirmation before writing advancement records.

    Bulk entry changes official advancement records for every listed scout,
    so a human approves each submit, the same as for messages.

    Args:
        scouts / requirements: Display labels (names when they could be
            resolved, otherwise IDs), in the order submitted
    """
    impact = (
        f"Adventure: {adventure_id} (version {version_id})\n"
        f"Date completed: {completion_date}\n"
        f"Leader approval: {'YES' if approve else 'no'}\n"
        f"Scouts ({len(scouts)}):\n{_preview_list(scouts)}\n"
        f"Requirements ({len(requirements)}):\n{_preview_list(requirements)}"
    )
    return _confirm(
        operation="bulk-entry",
        title="Scouts CLI - Confirm Advancement Entry",
        heading="RECORDING ADVANCEMENT IN BSA INTERNET ADVANCEMENT",
        impact=impact,
        code_prefix="ENTER",
        audit={
            "org_guid": org_guid,
            "adventure_id": adventure_id,
            "version_id": version_id,
            "user_ids": user_ids,
            "requirement_ids": requirement_ids,
            "completion_date": completion_date,
            "approve": approve,
        },
    )


def log_outcome(operation: str, confirmation_code: Optional[str],
                outcome: str, detail: Optional[str] = None) -> None:
    """Record what happened after a confirmed operation (sent / failed)."""
    entry = {
        "operation": operation,
        "confirmation_code": confirmation_code,
        "outcome": outcome,
    }
    if detail:
        entry["detail"] = detail
    _write_audit(entry)


def _write_audit(entry: dict) -> None:
    """
    Append an entry to the monthly audit file.

    Creates an audit trail of all attempts (confirmed and cancelled) and of
    their outcomes. Never raises: auditing must not block the operation.
    """
    try:
        os.makedirs(AUDIT_DIR, exist_ok=True)
        now = datetime.now(timezone.utc)
        audit_file = os.path.join(AUDIT_DIR, f"audit-{now:%Y-%m}.jsonl")
        record = {
            "timestamp": now.isoformat(),
            "user": os.environ.get("USER") or os.environ.get("USERNAME", "unknown"),
            **entry,
        }
        with open(audit_file, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass

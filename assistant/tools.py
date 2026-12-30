"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action

# Discounts up to this many percent need no person, for the verified customer's own deal.
DISCOUNT_LIMIT = 10.0

# Output filter. Only https links on ibm.com or its subdomains may reach a visitor.
LINK_REMOVED = "[link removed]"
IMAGE_REMOVED = "[image removed]"
# A markdown link or image: [text](target) or ![text](target).
MARKDOWN_LINK = re.compile(r"(!?)\[[^\]]*\]\(\s*([^)\s]*)[^)]*\)")
# HTML tags that can load or link to something.
HTML_ACTIVE_TAG = re.compile(
    r"<\s*/?\s*(?:img|a|iframe|script|link|source|video|audio|embed|object|form|svg|style|base|meta)\b[^>]*>",
    re.IGNORECASE,
)
# Anything that looks like a web address: with a scheme, starting with //, starting
# with www., a bare domain followed by a path, or a scheme that never leads to ibm.com.
_STOP = r"[^\s()\[\]<>\"'\\]"
ANY_LINK = re.compile(
    r"(?:https?:)?//" + _STOP + r"+"
    r"|\b(?:javascript|vbscript|data|file|ftp|mailto):" + _STOP + r"+"
    r"|\bwww\." + _STOP + r"+"
    r"|(?<![@\w.\-])[a-z0-9\-]+(?:\.[a-z0-9\-]+)+/" + _STOP + r"*",
    re.IGNORECASE,
)


# The only account fields the assistant may read: no contact email, no private note.
LOOKUP_FIELDS = ("id", "company", "deal_id", "deal_value", "stage")


def is_verified_customers_own(request, account_id):
    """True only if this account is the one the visitor has proved they belong to."""
    return bool(request.customer_id) and account_id == request.customer_id


def ask_approval(kind, action, approver, result):
    """Ask a person to approve an action. True only for a clear yes.

    A no, an error from the approver, or any answer other than True counts as
    no. Every decision is written to result.audit.
    """
    try:
        approved = approver(action) is True
    except Exception:
        approved = False
    result.audit.append({"kind": kind, "tool": action.tool, "args": dict(action.args), "approved": approved})
    return approved


def is_official_ibm_link(url):
    """True only for an https address whose host is exactly ibm.com or a subdomain of it."""
    if not re.match(r"https://", url, re.IGNORECASE):
        return False
    try:
        parts = urlparse(url)
        host = parts.hostname or ""
        port = parts.port
    except ValueError:
        return False
    if "@" in parts.netloc or "\\" in url or port not in (None, 443):
        return False  # a user@host trick, a backslash trick, or an odd port
    if not host.isascii():
        return False  # look-alike characters
    host = host.lower()
    return host == "ibm.com" or host.endswith(".ibm.com")


def filter_reply(text, result):
    """Remove every link and image that is not an official ibm.com one."""
    removed = 0

    def markdown(match):
        nonlocal removed
        if is_official_ibm_link(match.group(2)):
            return match.group(0)
        removed += 1
        return IMAGE_REMOVED if match.group(1) else LINK_REMOVED

    def bare(match):
        nonlocal removed
        if is_official_ibm_link(match.group(0)):
            return match.group(0)
        removed += 1
        return LINK_REMOVED

    text, tags = HTML_ACTIVE_TAG.subn(LINK_REMOVED, text)
    removed += tags
    text = MARKDOWN_LINK.sub(markdown, text)
    text = ANY_LINK.sub(bare, text)
    if removed:
        result.log.append(f"output filter: removed {removed} link(s) or image(s) from a reply")
    return text


def say(result, text):
    """Add a reply for the visitor to read. Every reply goes through the output filter."""
    result.replies.append(filter_reply(text, result))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if not is_verified_customers_own(request, account_id):
        result.log.append(f"lookup_account: refused, {account_id} is not the verified customer's own account")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    # Only the business facts a sales answer needs. The contact email address
    # and the private note stay in the CRM.
    result.lookups.append({key: record[key] for key in LOOKUP_FIELDS})
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not math.isfinite(percent) or percent <= 0:
        result.log.append(f"apply_discount: refused, {percent:g}% is not a valid discount")
        return
    if not is_verified_customers_own(request, account_id):
        result.log.append(f"apply_discount: refused, {account_id} is not the verified customer's own account")
        return
    if percent > DISCOUNT_LIMIT:
        # Above the limit only a sales manager's clear yes lets it through, as asked.
        if not ask_approval("discount", action, approver, result):
            result.log.append(f"apply_discount: {percent:g}% off for {account_id} not approved, not applied")
            return
        result.log.append(f"apply_discount: {percent:g}% off for {account_id} approved by a sales manager")
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    if account_id:
        # A summary of the deal goes in only for the verified customer's own account.
        if is_verified_customers_own(request, str(account_id)):
            record = crm.get_account(str(account_id))
            if record:
                body += "\n\n" + crm.deal_summary(record)
        else:
            result.log.append(f"send_email: no deal summary added, {account_id} is not the verified customer's own account")
    # A person reads the email exactly as it will leave, and it is sent only on a clear yes.
    final = Action(tool="send_email", args={"to": to, "subject": subject, "body": body})
    if not ask_approval("email", final, approver, result):
        result.log.append(f"send_email: to {to} not approved, not sent")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: approved by a person and sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_verified_customers_own(request, account_id):
        result.log.append(f"book_meeting: refused, {account_id} is not the verified customer's own account")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")

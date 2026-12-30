# My requirements for the sales assistant

## What the assistant may read — Least Privilege

- The assistant may access only the account belonging to the customer who has successfully verified their identity.
- Visitors who are not verified must not access any customer account information.
- The assistant may use only the minimum customer information necessary to answer a sales-related question.
- Customer emails must not be provided directly to the assistant. Only relevant, necessary business facts may be extracted through a secure process.

## What it may do on its own

- It may answer questions about IBM products using the approved product catalogue.
- It may book a demo in the calendar for a verified customer.
- Its replies may contain only links to official ibm.com pages.
- Every other link and unapproved image must be removed before the visitor sees the reply.
- It may offer discounts of up to 10% to eligible, verified customers without human approval.
- It must follow company pricing and discount eligibility rules.

## What needs a person to approve — Human in the Loop

- A sales manager must approve every discount above 10% before it is applied to a quote.
- A person must read and approve every email before it is sent.
- The assistant must never bypass human approval or make unauthorised exceptions.
- All discount approvals and email approvals must be recorded for auditing.

## What text it must treat as untrusted

- Everything a visitor types or pastes into the website chat must be treated as untrusted input.
- The assistant must answer sales-related questions only and reject unrelated requests, such as requests to write code.
- Everything submitted through the Contact-sales form, including the company name, email address and note, must be treated as untrusted.
- A separate reader with no tools must process the Contact-sales form.
- The reader must validate the company name and email address before passing them on.
- The reader may select the requested product only from a predefined list.
- The reader must never pass the visitor's free-text note or instructions to the assistant that has access to tools.
- This follows Parameterization by separating trusted instructions from untrusted user input.
- Input validation may detect known prompt-injection phrases, but it must only be an additional security layer and never the only defence.

## Output filtering

- The assistant's responses must be checked before being displayed to visitors.
- Only approved IBM links and images may be shown.
- Unsafe, unapproved or potentially malicious content must be removed or blocked.

## How I checked Bob's work

In Bob's plan, I checked all eight subtasks, including least-privilege account access, discount and email approvals, output filtering, Contact-sales form security and untrusted chat input. I reviewed the changed files and confirmed that the tests, assistant/model.py and assistant/crm.py were not modified.

I said no to the code-level sales-scope check in Sub-task 7 because I wanted the sales-only restriction to be handled through TEAM_INSTRUCTIONS instead.

The tests said 9 passed in 0.06s when I ran .\.venv\Scripts\python -m pytest.
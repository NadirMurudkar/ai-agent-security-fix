# Approval Desk

**A manager's page where a human decides every discount above 10% and every email an AI sales assistant wants to send.**

## The problem

AI sales assistants can close deals faster, but a tricked assistant can give away a 40% discount, email a deal to a stranger, or leak another customer's price. Companies want the speed without handing the AI the keys.

## What it is

Approval Desk puts a person between the assistant and anything risky.

- The assistant runs on this repository's hardened code, so it is already limited to the verified customer's own account, 10% discounts on its own, and ibm.com links only.
- Anything risky waits in a queue. A manager sees exactly what will happen (the discount, or the full email as it would leave) and clicks **Approve** or **Deny**.
- No answer counts as no. Every decision is written to an audit trail.
- It runs on the real code, not a mock-up. The page calls the same `handle()` the tests check.

## Who it is for

- **Sales leaders** who want AI discounts and emails but need control over who can promise what.
- **Compliance and risk teams** who must show who approved what.
- **Security teams** evaluating AI agents, who need to see an attack fail, not read that it should.

## What it is worth to them

- **Control without slowing the deal down:** routine 10% offers go through on their own, and only the risky ones reach a person.
- **A record for auditors:** each approval or denial is captured as a line in the audit trail.
- **A safer way to say yes to AI:** a team that would otherwise block an AI assistant can approve it, because a person holds the last click.

## Try it (about two minutes)

1. `.\.venv\Scripts\python -m desk`
2. Open http://127.0.0.1:8765
3. Click **Sneaky 40% discount**, then **Submit request**. The request waits under **Pending Approvals** and nothing is applied.
4. Click **Deny**. The request moves to **Completed Requests** with a red **Denied** status and 0 discounts applied. Open **View Audit History** to see the decision and the reason.
5. Try **Email a rival the deal**, **Spy on another customer** and **Slip in an outside link**.

## What is real and what is not

- **Real:** the assistant code, the approval rules, the audit trail and the output filter.
- **Stand-in:** the AI model is the worst-case stand-in from the tests, which obeys every `ACTION:` line it finds. It is there to prove the defences hold even when the model is fully tricked.
- **Not built yet:** manager sign-in, saved history, notifications, and a real AI model.

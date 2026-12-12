# Continuous Agent Synchronisation — ExportSarthi

## What this does
Frontend and backend agents work in separate local clones of the same GitHub repository and the same remote branch: `origin/Working-branch`.

They share code only after one agent commits and pushes. The other agent then fetches and pulls/rebases. Markdown status files create a persistent handoff record; they are not live messaging and do not transfer uncommitted changes.

## VS Code auto-fetch
Repository settings under `.vscode/settings.json` enable:

- `git.autofetch: true`
- `git.autofetchPeriod: 120` (seconds)

This refreshes remote-tracking references periodically. It does **not** update local working files. Explicit pull/rebase is still required.

## Continuous refresh checkpoints
Each agent must refresh:
1. Before starting a task or phase.
2. After the peer marks a handoff READY.
3. Before modifying a shared schema, config or API contract.
4. Before every push.
5. Whenever waiting for a dependency the peer may have completed.

## Exact safe commands (PowerShell)

Inspect local state:
```powershell
git status --short --branch
git branch --show-current
git fetch origin
git log --oneline --left-right HEAD...origin/Working-branch
```

If working tree is clean and incoming commits exist:
```powershell
git pull --rebase origin Working-branch
```

After completing and testing a coherent slice:
```powershell
git add <only-your-owned-files>
git commit -m "feat: implement <small vertical slice>"
git fetch origin
git rebase origin/Working-branch
git push origin Working-branch
```

If push is rejected, fetch and rebase your own commit, then push again. Never force-push.

## Do not
- Do not pull while uncommitted edits would be overwritten.
- Do not run blind periodic auto-pull loops.
- Do not reset hard, clean the worktree or force-push.
- Do not edit the peer's owned files or status log.
- Do not commit every keystroke or push a knowingly broken contract.

## Handoff
Sender pushes a tested slice and writes in its own status log:
- `HANDOFF: READY` or `HANDOFF: BLOCKED`
- commit SHA
- capability/files made available
- tests actually run
- API contract version
- exact next task requested from peer

Receiver pulls that SHA, inspects code and test results, then records `ACKNOWLEDGED` and its next action in its own log.

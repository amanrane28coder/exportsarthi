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


## Automatic local update watcher

The repository includes `scripts/sync-working-branch.ps1` and a VS Code task named **ExportSarthi: Auto-sync Working-branch**.

Run it separately in each teammate's local clone using **Terminal → Run Task → ExportSarthi: Auto-sync Working-branch**. It fetches every 30 seconds and automatically fast-forwards local files when:
- the current branch is exactly `Working-branch`;
- the local working tree is clean (no saved edits or untracked files);
- the local branch is behind the remote and has no unpushed local commits;
- the remote can be applied as a fast-forward.

A pushed frontend commit is then downloaded into the backend agent's local repository; a pushed backend commit is downloaded into the frontend agent's local repository. Each local clone contains the complete repository.

**Safety:** if there are local edits, untracked files, unpushed commits, divergence or a pause sentinel, the watcher fetches but does not overwrite local files. Once the agent commits/pushes its own slice and the tree is clean, incoming peer commits can be fast-forwarded.

Pause auto-pull before editing shared files:
```powershell
$pause = git rev-parse --git-path exportsarthi-sync.pause
New-Item -ItemType File -Path $pause -Force
```

Resume:
```powershell
$pause = git rev-parse --git-path exportsarthi-sync.pause
Remove-Item -LiteralPath $pause -ErrorAction SilentlyContinue
```

The pause file is inside Git metadata and is never committed.

Run one sync check:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\\scripts\\sync-working-branch.ps1 -Once
```

Stop the continuous watcher with Ctrl+C in its dedicated task terminal.

Automatic pull updates files on disk but cannot refresh the AI agent's model context or force it to inspect files. Re-read the peer's status log and inspect the updated commit at phase boundaries. Never run both agents in the same local clone.

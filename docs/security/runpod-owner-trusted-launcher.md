# RunPod credential-owner launcher

The files `runpod_local_owner_bootstrap.py` and `runpod_v2_account_owner_entry.py` are
libraries, not owner commands. Never execute either file from a checkout. A checkout may
have been prepared or modified by a worker before an owner process starts, so an
in-process source hash cannot establish trust in the code that is already running.

## Required installation boundary

Install a reviewed copy of `orchestrator/runpod_owner_trusted_launcher.py` in a private
owner runtime directory that is outside every repository and outside every path writable
by workers or contributors. Apply an owner-only ACL to the launcher and its directory.
The worker sandbox must deny that runtime directory, the approval files, and the approved
Python executable. Do not copy or refresh the launcher from a worker-controlled checkout
as part of an enrollment or account-read command; installation is a separate owner action
from an immutable, provenance-checked revision.

The launcher rejects a repository-relative or symlinked installation, a symlinked source,
a repository path present on `sys.path`, a preloaded `orchestrator` module, an unapproved
package child, a changed approval, and a source or interpreter hash mismatch. It captures
all approved source bytes before compiling any of them. Its dedicated importer compiles
only that captured snapshot, never `.pyc` files or a later version of a repository path.

## Owner commands

Run the externally installed launcher with the approved Python executable, isolated mode,
site initialization disabled, and an absolute repository path:

```text
<approved-python> -I -S <owner-launcher> --repo <absolute-repo> --preflight
<approved-python> -I -S <owner-launcher> --repo <absolute-repo> --owner-enroll
<approved-python> -I -S <owner-launcher> --repo <absolute-repo> --account-read
```

The enrollment approval remains `runpod-local-enrollment-approval.local.json`, and the
account-read approval remains `runpod-v2-account-read-approval.local.json`, each beside
the repository. Their existing exact pin sets now describe every repository module the
trusted launcher captures. Approval, SID, expiry, replay, TTY, status-only output, and
fixed credential-target behavior remain enforced by the captured entry libraries.

Reinstall the trusted launcher through the same owner-only provenance process whenever
its reviewed source changes. A checkout update changes source pins but must never update
or replace the independently protected launcher.

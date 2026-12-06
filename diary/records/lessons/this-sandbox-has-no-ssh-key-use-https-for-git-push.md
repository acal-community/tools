---
{
  "date": "2026-07",
  "id": "this-sandbox-has-no-ssh-key-use-https-for-git-push",
  "kind": "lesson",
  "level": "principle"
}
---
## this-sandbox-has-no-ssh-key-use-https-for-git-push (July 2026)

**Rule**: `git push`/`git fetch` against an `ssh://git@github.com` remote fail in this sandbox
with `Permission denied (publickey)` — there is no SSH key. `gh` itself is authenticated
(`gh auth status` shows a valid token) and its stored credential works fine for HTTPS git
operations via the `osxkeychain` credential helper, so the fix is to push over HTTPS, not to
try to fix SSH. Temporarily `git remote set-url origin https://github.com/<org>/<repo>.git`,
push, then restore the original `ssh://` URL — don't leave the remote pointed at HTTPS
permanently, since that's a config change outside the scope of "push this branch."

**Why**: Hit this pushing a branch to an SSH-remote repo; an earlier session hit the identical
failure *fetching* from one and used the same HTTPS-instead-of-SSH workaround. Two separate sessions
independently rediscovering this suggests it's a standing property of this sandbox, not a
one-off — check for an SSH failure first rather than assuming a transient network issue.

One more gotcha layered on top: `gh pr create` requires the branch's tracked upstream to be the
*named* remote `origin`, not a bare URL. `git push -u https://github.com/...` succeeds but sets
tracking to that literal URL string, and `gh pr create` then refuses with "you must first push
the current branch to a remote" even though the push worked. Push with `origin`'s URL swapped
to HTTPS (as above) rather than pushing to a raw URL, so the upstream tracking stays keyed to
`origin` and `gh pr create` resolves it correctly. `gh issue create`/`gh pr create` themselves
go over the API and are unaffected by any of this — only raw `git push`/`git fetch` need the
workaround.
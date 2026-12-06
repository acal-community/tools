---
{
  "date": "2026-07",
  "id": "gh-issue-body-heredoc-backtick-corruption",
  "kind": "lesson",
  "level": "principle"
}
---
## gh-issue-body-heredoc-backtick-corruption (July 2026)

**Rule:** Never build a `gh issue create`/`gh issue edit --body` string via `--body "$(cat <<'EOF' ... EOF)"` when the markdown contains inline single-backtick code spans. Write the body to a file (e.g. with the Write tool) and pass `--body-file <path>` instead.

**Why:** A heredoc body containing markdown like `` `--strict` `` and `` `namespace.name` `` was silently corrupted mid-command — those two inline-code phrases were dropped, and a stray `EOF` `)` was appended to the issue body — even though the heredoc delimiter was quoted (`<<'EOF'`), which should have suppressed all expansion. The corruption had to be caught by viewing the issue back (`gh issue view N --json body`) and repaired with `gh issue edit --body-file`. Writing the body to a file up front avoids the shell entirely and is the safer default any time a `gh` body contains backticks, quotes, or other shell-meaningful characters.
---
{
  "date": "2026-12-17",
  "id": "assistant-configuration-stays-local",
  "index": "AI assistant configuration (.claude/, CLAUDE.md, .grok/, AGENTS.md and the like) is per-contributor and never tracked; the repository tracks only what builds, tests and documents the code, plus the diary records",
  "kind": "decision",
  "level": "principle"
}
---
## assistant-configuration-stays-local (December 17, 2026)

The repository tracks what builds, tests and documents the code, and the diary's decision and
lesson records. It does not track any AI assistant's configuration or working files: instruction
files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`), settings, skills, commands, and working
directories (`.claude/`, `.grok/`, `.cursor/` and others). `.gitignore` lists them.

- **No exception for this project's own procedures.** A procedure contributors need goes into
  the READMEs, `CONTRIBUTING.md` or `docs/design/`, written for people; an assistant can read it
  from there.
- **The diary stays as it is.** Its records are the project's public design log and are written
  for people; only its generated local views and working state are private (hybrid mode).
- **Tooling is installed per contributor.** A contributor who wants an assistant's plugin or
  skill installs it in their own setup; the repository does not enable one for everyone.

**Why:** contributors use different assistants, or none. Tracking one assistant's files makes
the repository carry configuration most contributors cannot use, and sets a precedent for every
other assistant's working files to follow. Keeping them local keeps the repository the same for
everyone.

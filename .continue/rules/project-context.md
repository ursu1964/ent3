---
name: ENT3 Project Context
alwaysApply: true
---

# ENT3 Project Rules

- Project name: ENT3.
- Project root: /home/user/projects/ent3.
- Git repository: git@github.com:ursu1964/ent3.git.
- The current VS Code workspace is the authoritative project root.
- All development must take place within this workspace.
- Never create, modify or execute files in the SF3 project.
- Never use /home/user/projects/sf3/sf3.
- Do not create unnecessary nested project directories.
- Use relative paths whenever possible.
- Verify the working directory before executing commands.
- Do not modify files outside the workspace without explicit permission.
- Report any conflicting project paths before proceeding.

## Git and task execution rules

- Respect the configured RTK command-prefix requirements.
- Never bypass, disable or weaken Git hooks.
- Never use `--no-verify` or `core.hooksPath=/dev/null`.
- Never commit or push without explicit user authorization.
- If a commit requires interactive confirmation unavailable to the agent, stop and provide the
  exact command for the user to execute in the VS Code terminal.
- Review staged changes for credentials, secrets and unintended files before requesting a commit.
- Preserve all deferred acceptance obligations.
- Never classify unverified or deferred requirements as PASS.

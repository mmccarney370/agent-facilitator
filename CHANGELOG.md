# Changelog

Notable changes to this project are listed here.

## Unreleased

- Set up the repository.
- Add an ACP client that drives an agent under time limits and a permission policy.
- Add a credential proxy that keeps the API key away from the agent.
- Add a sandbox image and its container command.
- Run the M0 spike on the host and in the sandbox, with the real Claude adapter and a
  scripted model.
- Support Codex as a second agent.
- Run the Claude agent on a local model, and grade its work with hidden tests.
- Record whether each run claimed success, and save its transcript.
- Add a first verification core, and test it on 29 labelled runs.
- Add incident reports and discoveries.
- Show that an agent can work with a key it never holds, using only local models.

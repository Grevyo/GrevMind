# Multi-user release requirement

GrevMind is intended to support other accounts when the agent integration is complete. Administrator-only agent access is a temporary staging policy, not the product's final access model. Existing ordinary accounts and signup settings must remain intact during staging.

The setup permits multiple ordinary users and one administrator. Before connecting the staged provider it registers an owner-only agent model, with no sharing grants, and exercises the installed Open WebUI model-access function for every existing account. It requires the administrator to be allowed and all other accounts to be denied. Existing model-access bypass or provider passthrough settings cause staging to stop. This is an installed-code access test, not a completed browser/API penetration test; verify direct API requests and picker visibility before release.

Before enabling agent access for other users:
- Derive identity from authenticated server-side user IDs, never model-supplied names or arbitrary client headers.
- Provision isolated Hermes profiles or equivalently verified per-user memory stores, sessions, credentials and workspaces.
- Do not share the primary user's single Hermes profile by merely granting model access.
- Keep tool approvals, task history, uploads, memory correction/deletion and backup/restore scoped to the authenticated owner.
- Make shared projects and shared knowledge an explicit opt-in with access checks.
- Test two accounts with distinct synthetic private memories: cross-account retrieval, session IDs, direct API requests, tools and backups must not expose the other user's data.
- Test administrator policy separately; disclose administrative visibility rather than promising privacy against the host administrator.

Full multi-user memory routing is not implemented by the staging script.

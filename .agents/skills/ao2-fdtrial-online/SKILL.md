---
name: ao2-fdtrial-online
description: >-
  How ao2-fdtrial runs on Amplifier Online (services web; resources postgres).
  Use it when changing what this project runs, what it stores, who can reach it,
  or how it's deployed, and before adding a service, database, secret or scheduled job.
---

# ao2-fdtrial on Amplifier Online

This project is designed to run on Amplifier Online. The design and the advice
the platform gave are in `.amplifier-online/advice.md`; the project file is
`amplifier-online.yaml`.

- Services: web. Resources: postgres.
- Follow `.amplifier-online/advice.md` for how the code must work here (sign-in,
  keyless connections, `/health`, configuration from the environment).
- Before changing what the project runs, ask the platform:
  `amplifier-online advise --continue "<the change>"`. It answers from this
  project's history (`.amplifier-online/session.json`).
- After every change: `amplifier-online manifest validate`, then commit and
  push, `amplifier-online up` (when the manifest changed) and
  `amplifier-online deploy`.
- Everything else: `amplifier-online --help`.

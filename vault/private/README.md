# private/ (never committed)

Everything in this folder except this README is gitignored. Put facts here that your
**local** AI tools may use but that must never be public: contact info, location,
account IDs, family, finances, health. Example files: `CONTACT.md`, `ACCOUNTS.md`.

`lifeos build` includes private/*.md only in the local compiled context
(`~/.lifeos/LIFEOS.md`) when you run `lifeos build --include-private`. It is never
included in the short chat-app blocks, which you paste into third-party apps.

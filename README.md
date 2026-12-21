# Project Bootstrap

Project Bootstrap is an installable, skills-only plugin for durable project setup, coordination, and bounded execution across ChatGPT and Codex.

**Public beta 0.2.4 · 21 December 2026.** This release brings the internal 0.2.2 and 0.2.3 work to users of 0.2.1. It includes four project roles and an independent Transfer Skill.

- **Manager** works with the owner on strategy, architecture and priorities in ChatGPT or Codex. The owner delivers assignments.
- **Master** leads execution, verification, correction and integration for coordinated work.
- **Task** performs a bounded assignment and returns findings to the designated reviewer.
- **[State](plugins/project-bootstrap/skills/project-bootstrap-state/SKILL.md)** optionally reconciles accepted project knowledge and prepares working conversations. A legacy Master snapshot can stay in use.

Configure model advice for the actual environment and adjust reasoning effort to the current work. Keep an appropriate model in a valuable persistent conversation. The owner chooses settings and delivers assignments to persistent recipients.

The fifth Skill, `project-bootstrap-transfer`, independently preserves accessible conversation history and creates a standalone REFERENCE and HANDOFF pair. The pair defaults to English unless a document-language override applies. User communication keeps its established language. HISTORY remains untranslated and private by default. Manual RU and EN Cloud Context Transfer instructions are also available. The package contains no MCP server, app, OAuth flow, backend or hooks.

## Upgrading from 0.2.1

Update the existing **Project Bootstrap** plugin and start a fresh chat in the intended project. Keep the existing project files, decisions and Master snapshots. State is optional. The four previous Skill identifiers still work as entry points. Transfer now keeps the private archive separate and returns the two continuation documents by default.

For ChatGPT, replace the uploaded Cloud Manager file with the [0.2.4 document](plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md). The short Project Instructions block is unchanged from 0.2.1. For details see the [release notes](plugins/project-bootstrap/CHANGELOG.md), [update guide](docs/MARKETPLACE_INSTALL_RU.md#обновление) and [tested scope and known limits](docs/TESTING.md#public-release-024).


## Documentation

Use the available Skills in a Plugin-capable environment and describe the project or task in natural language.

- [Russian quick-start guide](plugins/project-bootstrap/docs/QUICK_START_RU.md)
- [Detailed Russian user guide](plugins/project-bootstrap/docs/USER_GUIDE_RU.md)
- [Generated ChatGPT Cloud Manager artifact](plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md)
- [Transfer Skill](plugins/project-bootstrap/skills/project-bootstrap-transfer/SKILL.md)
- [Russian Cloud Context Transfer instruction](plugins/project-bootstrap/docs/CHATGPT_CONTEXT_TRANSFER_RU.md)
- [English Cloud Context Transfer instruction](plugins/project-bootstrap/docs/CHATGPT_CONTEXT_TRANSFER_EN.md)

Cloud-first one-off setup:

1. Download [CHATGPT_CLOUD_MANAGER.md](plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md).
2. Attach it to one ChatGPT conversation and ask the chat to use it as the Manager contract.

Cloud-first ongoing Project setup:

1. Create a ChatGPT Project.
2. Download [CHATGPT_CLOUD_MANAGER.md](plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md).
3. Add that file as a Project source.
4. Copy only its short activation stub into Project Instructions.
5. Start describing the project in natural language.

Do not copy the full artifact into Project Instructions. Neither Cloud method is universally mandatory: attachment suits one-off/testing work, while a Project source suits several cloud chats. For Codex-first use, keep using the installed Plugin Skills directly. When Project Bootstrap is updated, replace the uploaded artifact with the new released file.

## Install from the GitHub marketplace

Workspace admins can import the repository marketplace with:

- Source: `https://github.com/gipsy-teapsy/project-bootstrap`
- Git ref: `main`
- Path: leave blank

See [docs/MARKETPLACE_INSTALL_RU.md](docs/MARKETPLACE_INSTALL_RU.md) for the exact ChatGPT UI flow and the separate ChatGPT Project setup. After repository updates, use **Admin → Plugins → Marketplaces → Sync now** for the marketplace installation.

## Package layout

The plugin uses a portable Agent Plugins 1.0 root manifest and retains the supported `.codex-plugin/plugin.json` compatibility fallback. The repo marketplace is at `.agents/plugins/marketplace.json`.

`CHATGPT_CLOUD_MANAGER.md` contains the Manager instructions assembled from the canonical skills, shared references, and templates bundled with the plugin. The public repository ships the ready-to-use file.

## Validation

From the public repository root, install the test dependency and run the shipped package checks:

```powershell
python -m pip install -r tests/requirements.txt
python -B -m unittest discover -s tests -p "test_package.py" -v
```

The public tests include full validation of the portable manifest against the bundled official Agent Plugins 1.0.0 schema. They run using the files shipped in this repository. These package checks are separate from work on your own project and are not required to use the installed plugin.

Static validation cannot prove marketplace import or runtime behavior. See [docs/TESTING.md](docs/TESTING.md).

No license has been selected for this beta.

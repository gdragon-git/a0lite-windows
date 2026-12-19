# Security policy

## Supported release

Use v0.2.6 with A0 Lite 0.16.x on Windows. This plugin checks the terminal follow, session answer and optional ACP input interfaces at startup. It replaces those functions in memory for Windows compatibility. Review new A0 Lite versions before upgrading.

## Trust boundary

The agent can run arbitrary commands with your account's permissions and read files that you can read. Use a separate low-privilege account or disposable VM for untrusted work. Do not run elevated. Shell job cleanup and environment filtering do not isolate the agent.

- Shell pre-warming can start a program before a terminal request. Use trusted system and user installations, PATH entries and overrides. Shell paths must be absolute and resolve outside the current working tree. Path checks do not verify software signatures.
- Both terminal backends and the optional WinGet process omit environment variables referenced by configured provider keys, including default provider key names. Other variables, including developer tokens, remain available unless used as a provider key. Files, credential helpers and other processes can still expose secrets.
- Setup opens [Git for Windows](https://git-scm.com/install/windows) on request. WinGet installation requires a second confirmation and runs the fixed Git.Git package from the winget source. The installer may request Windows approval. Remove the windows-skip-git-setup marker in A0LITE_HOME to restore prompts.
- Session metadata lives under sessions in the A0 Lite home. Local TCP connections use loopback and mutual authentication with a Windows user-scope DPAPI-protected session.key. Keep that home private. Other processes running as the same Windows user are within the trust boundary. Do not publish home folders, keys, session metadata or transcripts.

## Reporting

Use [GitHub private vulnerability reporting](https://github.com/gdragon-git/a0lite-windows/security/advisories/new) for security issues. Include the plugin and host versions, shell choice, observed behavior and a minimal sanitized example. Omit live credentials and personal data. Avoid posting sensitive details in public issues.

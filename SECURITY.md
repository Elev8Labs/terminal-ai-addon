# Security Policy

## Supported Versions

Currently, only the latest version of Owl is supported with security updates.

## Reporting a Vulnerability

If you discover a security vulnerability, please report it responsibly:

1. **Do not** create a public issue
2. Send an email to the maintainers with details of the vulnerability
3. Include steps to reproduce if possible
4. Allow time for the issue to be addressed before disclosing publicly

## Security Principles

Owl is designed with security and privacy as core principles:

### Data Privacy
- All terminal command history stays local
- No telemetry or analytics
- No remote API calls except to local Ollama (127.0.0.1)
- Raw terminal-capture logs are stored in private temporary directories (mode 700) and deleted when Owl stops
- If data-directory access is granted, a plain-text conversation archive is saved on clean close under the local Owl data directory (`conversations`, mode 700; files mode 600 on Unix). It contains chat, captured terminal activity, and the names of workspace files Owl read.
- Workspace file reads are restricted to regular, non-symlink files directly inside Owl's launch directory, from an explicit source/text extension allowlist. Owl never scans parent or child folders.

### Network Security
- Only communicates with local Ollama at 127.0.0.1:11434
- HTTP proxy settings are ignored for Ollama traffic
- No outbound connections to external servers
- Model download requires explicit user permission

### File System Security
- Config and data directories are created with restricted permissions (mode 700)
- Config files are mode 600 (read/write for owner only)
- No secrets are stored in git-tracked files
- User data directories are gitignored

### Code Execution
- Terminal input/output tracking starts off and is controlled by the Owl window toggle
- When tracking is off, Owl ignores terminal events; on PowerShell, the host's transcript remains in the private temporary session folder and is deleted on close
- AI suggestions are never executed automatically
- Each suggested command requires a separate user confirmation that displays its exact text and working directory
- Suggestions are limited to one command per approval; command chains, pipes, and redirection are rejected
- Approved commands run once in a separate local non-interactive shell; Owl does not inject commands into the user's interactive shell
- Shell hooks are clearly marked and can be easily removed

### Installation Security
- Installer asks for permission before every change
- No system-wide changes without user consent
- All changes are recorded for clean uninstall
- Virtual environment isolates dependencies

## Security Considerations for Contributors

When contributing to Owl, keep these security principles in mind:

1. **Never add telemetry** - Owl should never send data to remote servers
2. **Respect user privacy** - All data should stay local by default
3. **Bypass proxies for local traffic** - Ensure HTTP(S)_PROXY is ignored for 127.0.0.1
4. **Validate all inputs** - Sanitize user inputs to prevent injection attacks
5. **Use secure defaults** - Files should have restrictive permissions by default
6. **Document data flows** - Clearly explain what data goes where
7. **Test for vulnerabilities** - Consider common security issues in your changes

## Known Limitations

1. **Ollama Dependency**: Owl requires Ollama to be running locally. If Ollama has vulnerabilities, Owl may be affected.
2. **Model Trust**: Owl uses the `elev8labshq/owl` model. Users should only use models they trust.
3. **Terminal History**: While Owl keeps terminal history local, the terminal itself may log commands to shell history files.
4. **Session Directory**: Session directories are in temp folders. On shared systems, ensure temp directories have proper permissions.

## Best Practices for Users

1. **Keep Owl Updated**: Install security updates when available
2. **Use Trusted Models**: Only use Ollama models from trusted sources
3. **Review Permissions**: The installer asks for permissions - review them carefully
4. **Secure Your System**: Keep your OS and Python installation updated
5. **Run as Regular User**: Don't run Owl with elevated privileges unless necessary
6. **Review Shell History**: Be aware that your shell may log commands independently of Owl
7. **Secure Temp Directories**: On shared systems, ensure your temp directory has proper permissions

## Security Updates

Security updates will be released as patch versions (e.g., 1.0.1, 1.0.2).

Users are encouraged to:
- Watch the repository for new releases
- Review CHANGELOG.md for security updates
- Update to the latest version promptly when security issues are fixed

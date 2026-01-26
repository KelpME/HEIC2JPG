# Security Policy

## Supported Versions

We release patches for security vulnerabilities. Currently supported versions:

| Version | Supported          |
| ------- | ------------------ |
| Latest  | :white_check_mark: |
| < Latest| :x:                |

## Reporting a Vulnerability

We take the security of HEIC to JPEG Converter seriously. If you believe you have found a security vulnerability, please report it to us as described below.

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them via:
- **Email**: Create a private security advisory on GitHub (preferred)
- **GitHub Security Advisory**: Go to the Security tab → Advisories → New draft security advisory

### What to Include

Please include the following information in your report:
- Type of issue (e.g., buffer overflow, SQL injection, cross-site scripting, etc.)
- Full paths of source file(s) related to the manifestation of the issue
- The location of the affected source code (tag/branch/commit or direct URL)
- Any special configuration required to reproduce the issue
- Step-by-step instructions to reproduce the issue
- Proof-of-concept or exploit code (if possible)
- Impact of the issue, including how an attacker might exploit it

### Response Timeline

- We will acknowledge your report within **48 hours**
- We will provide a more detailed response within **7 days** indicating the next steps
- We will keep you informed of the progress towards a fix
- We may ask for additional information or guidance

## Security Best Practices for Users

When using HEIC to JPEG Converter:
1. **Download only from official sources**: GitHub releases page
2. **Verify checksums**: Compare file hashes if provided
3. **Keep updated**: Always use the latest version
4. **Review permissions**: The app only needs read/write access to your selected files
5. **Scan downloads**: Use antivirus software on downloaded executables

## Security Measures in Place

- **Automated dependency scanning** via Dependabot
- **Code scanning** via CodeQL for vulnerability detection
- **Branch protection** on main branches
- **Required code reviews** before merging
- **Signed releases** for authenticity verification

## Disclosure Policy

When we receive a security bug report, we will:
1. Confirm the problem and determine affected versions
2. Audit code to find similar problems
3. Prepare fixes for all supported versions
4. Release patches as soon as possible

Thank you for helping keep HEIC to JPEG Converter and its users safe!

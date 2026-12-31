<p align="center">
  <a href="https://www.youtube.com/watch?v=8l2zLbxgTm0"><img src=".github/screenshots/trailer.jpg" alt="reNgine 3.0 trailer" width="720" /></a>
</p>

<h3 align="center">reNgine: Open Source Attack Surface Management</h3>

<p align="center">
  <a href="https://github.com/yogeshojha/rengine/releases"><img src="https://img.shields.io/badge/version-v3.1.0-informational?&logo=none" alt="Latest version" /></a>&nbsp;
  <a href="https://www.gnu.org/licenses/gpl-3.0"><img src="https://img.shields.io/badge/License-GPLv3-red.svg?&logo=none" alt="GPLv3" /></a>&nbsp;
  <a href="https://github.com/yogeshojha/rengine/actions/workflows/build.yml"><img src="https://github.com/yogeshojha/rengine/actions/workflows/build.yml/badge.svg" alt="Build" /></a>&nbsp;
  <a href="https://github.com/yogeshojha/rengine/actions/workflows/codeql-analysis.yml"><img src="https://github.com/yogeshojha/rengine/actions/workflows/codeql-analysis.yml/badge.svg" alt="CodeQL" /></a>
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=Xk_YH83IQgg"><img src="https://img.shields.io/badge/BlackHat--Arsenal--Asia-2023-blue.svg?logo=none" alt="" /></a>&nbsp;
  <a href="https://www.youtube.com/watch?v=Xk_YH83IQgg"><img src="https://img.shields.io/badge/BlackHat--Arsenal--USA-2022-blue.svg?logo=none" alt="" /></a>&nbsp;
  <a href="https://www.youtube.com/watch?v=Xk_YH83IQgg"><img src="https://img.shields.io/badge/Open--Source--Summit-2022-blue.svg?logo=none" alt="" /></a>&nbsp;
  <a href="https://cyberweek.ae/2021/hitb-armory/"><img src="https://img.shields.io/badge/HITB--Armory-2021-blue.svg?logo=none" alt="" /></a>&nbsp;
  <a href="https://www.youtube.com/watch?v=7uvP6MaQOX0"><img src="https://img.shields.io/badge/BlackHat--Arsenal--USA-2021-blue.svg?logo=none" alt="" /></a>&nbsp;
  <a href="https://drive.google.com/file/d/1Bh8lbf-Dztt5ViHJVACyrXMiglyICPQ2/view?usp=sharing"><img src="https://img.shields.io/badge/Defcon--Demolabs--29-2021-blue.svg?logo=none" alt="" /></a>&nbsp;
  <a href="https://www.youtube.com/watch?v=A1oNOIc0h5A"><img src="https://img.shields.io/badge/BlackHat--Arsenal--Europe-2020-blue.svg?&logo=none" alt="" /></a>
</p>

<p align="center">
  <a href=".github/screenshots/dashboard.png"><img src=".github/screenshots/dashboard.png" alt="reNgine dashboard showing the daily briefing, asset trends, findings awaiting review and IP geography" width="100%" /></a>
</p>

<h4>reNgine 3.0 Sirius is released</h4>
<p>
  reNgine 3.0 Sirius is a complete rewrite of reNgine as an attack surface management platform. It brings a seven-dimension attack surface model, a query language across all results, Ask for questions in plain words answered as counted rows, AI verification of findings, tripwires, timelines across runs, correlation of assets across targets, exploit intelligence from EPSS and KEV, software CVE inference, secret mining, detection of leaked logins, lookalike domains, exposed AI services and open cloud buckets, run comparison, program watches for bug bounty scopes, an MCP server, remote control over Telegram, issue filing into Jira, GitHub and GitLab, and a Burp Suite connector.
  <b>Read <a href="https://rengine.wiki/whats-new/3_0_0/">What's new in reNgine 3.0</a>.</b>
</p>

<h4>What is reNgine?</h4>
<p>
  reNgine is a self-hosted open source attack surface management platform for security teams, penetration testers and bug bounty hunters. It maps the external attack surface of an organisation, finds subdomains, IP addresses, open ports, endpoints and running software, scans them for vulnerabilities, and keeps the results in one place. Scans are built from configurable engines, results are searched with a query language, and every scan can be scheduled, compared with the previous one and reported on.
</p>
<p>
  It runs on a Linux server with Docker Compose and works with subfinder, httpx, naabu, katana, ffuf, nuclei and dalfox.
</p>

## Your recon, connected to your AI

Ask reNgine **“Which critical findings still need review?”** Then follow up with **“Which of those are new this week?”**

Your AI writes the query. reNgine runs it against your scan results and shows you the records behind each count.

<p align="center">
  <a href=".github/screenshots/ask.png"><img src=".github/screenshots/ask.png" alt="Ask reNgine with a question about critical findings, suggested questions with match counts, and recent conversations in a sample project" width="100%" /></a>
</p>

## Documentation

Detailed documentation is available at [rengine.wiki](https://rengine.wiki).

## Table of Contents

* [About reNgine](#about-rengine)
* [Features](#features)
* [Quick Installation](#quick-installation)
* [Updating](#updating)
* [Upgrading from reNgine 2.x](#upgrading-from-rengine-2x)
* [What's new in reNgine](https://github.com/yogeshojha/rengine/releases)
* [Community Integrations](#community-integrations)
* [Contributing](#contributing)
* [reNgine Support](#rengine-support)
* [Support and Sponsoring](#support-and-sponsoring)
* [Reporting Security Vulnerabilities](#reporting-security-vulnerabilities)
* [Acknowledgements](#acknowledgements)
* [License](#license)

## About reNgine

**Attack surface, not a subdomain list.** Every scan produces seven kinds of result: web assets, endpoints, services, IP addresses, vulnerabilities, software CVEs and secrets. Each kind has its own page across all targets in a project and its own tab on every scan. A target can be a domain, an IP address, an IP range, an ASN or a URL.

**Scan engines.** A scan engine is a saved set of stages: subdomain discovery, host discovery, port scanning, HTTP probing, screenshots, URL discovery, content discovery, vulnerability scanning, DAST fuzzing, secret mining and more. Each stage has its own settings, every engine can run at passive, normal or aggressive intensity, and a scan context supplies authentication headers, scope exclusions, proxies and rate limits for the target. Any stage can be overridden for a single run, and a focused rescan runs selected stages against selected assets.

**Query language.** All results are searchable with the same query syntax. `is:live tech:nginx` finds live nginx web assets, `severity:critical is:new` finds critical findings not seen in any earlier scan of the target, `port:22` finds SSH services and `cve:CVE-2024-3400` finds every asset affected by one CVE. Queries drive filters, saved rules, dashboard counts, exports and notifications.

**Correlation.** Web assets that share an IP address, certificate, page title, favicon, body hash, JARM fingerprint, technology or CDN are grouped and drawn as a graph. Links are drawn across targets in a project, and targets are related to each other by certificate, registrant, network and nameserver. Provider infrastructure such as CDN edges and shared platform hostnames is recognised and not drawn as a relation.

**Prioritisation.** Findings carry CVSS, EPSS and CISA KEV data, refreshed nightly from the feeds without a rescan. Software CVEs are inferred from fingerprinted versions against a local NVD corpus and shown as their own dimension. Every finding sits on one evidence ladder, from inferred to proven, and triage decisions carry across scans.

**Ask and Investigate.** Ask answers questions in plain words about a finding, a web asset or the whole attack surface. The model writes queries and the database counts the rows, so every number in an answer opens the rows behind it. Investigate verifies a finding with an AI agent, proposes a replay that a person approves, and saves a verdict that is searchable. Anthropic, OpenAI, Google and OpenAI-compatible servers such as Ollama are supported, with one usage ledger.

**Detections.** Beyond the vulnerability scan, reNgine reports exposed AI services and the models they list, origin servers that answer directly past a CDN, cloud storage buckets anyone can list or read, broken link hijacking, lookalike domains with a verdict for each, leaked employee and user logins from infostealer logs, subdomain takeover, zone transfer, hostname ownership, web hygiene and domain posture. Candidate targets, the domains a target links to through redirects, certificates, DNS records and leaked logins, are listed for review.

**Continuous monitoring.** Scans run once, on an interval, daily at a fixed time or on a cron expression. Tripwires are saved queries that send a notification or start a focused scan when a run produces matching rows. What's new lists everything found since the last visit, grouped by run, and Compare runs shows the difference between any two scans of a target, including what changed in the configuration between them. Timeline views show every web asset, screenshot, service and finding across the last 10, 25 or 50 runs. Monitored targets are tested daily against checks newly added to the library. Notifications go to Slack, Telegram, Microsoft Teams, email, webhooks and Apprise URLs.

**Bug bounty mode.** An instance runs in bug bounty mode or corporate mode. Bounty Hub syncs programs and scopes from HackerOne and Intigriti, imports the public program feed for Bugcrowd, Intigriti and YesWeHack, and lists the account's HackerOne reports and earnings. A program watch turns a program's scope into targets, a scan context and a schedule, then follows certificate transparency logs and probes each new in-scope name as its certificate appears.

**Integrations.** An MCP server exposes reNgine's data and scan controls to AI agents with scoped service tokens. Remote control pairs a Telegram chat with the instance for scans, findings and progress from a phone. The Burp Suite connector feeds proxy traffic into the endpoint inventory and sends findings and stored requests to Repeater, Intruder, Organizer or the site map. Findings are filed as issues in Jira Cloud, Jira Data Center, GitHub and GitLab, and the issue status is read back.

**Teams.** Each person signs in with their own account. Administrators set the projects and features of each standard user. Two-factor authentication protects sign-in, and access keys let scripts use the HTTP API.

**Reports.** PDF reports are assembled from sections such as executive summary, risk summary, findings, web assets, services, hosting, domain posture and remediation plan, styled with themes. Any result set exports as CSV, JSON or text.

## Features

* Reconnaissance
  * Subdomain discovery from passive sources, certificate transparency, wordlists and permutations
  * IP address, ASN and country enrichment without an API key
  * Netblock sweeps and reverse DNS for ASN and IP range targets
  * Port scanning with service fingerprinting and banner grabbing
  * Open ports from Shodan without a port scan
  * HTTP probing with technology, web server, TLS, CDN, WAF and favicon detection
  * URL discovery from crawling, archives and sitemaps
  * Content discovery with calibrated fuzzing
  * Virtual host discovery, zone transfer checks and subdomain takeover detection
  * Screenshot gallery with clustering of pages that look alike
  * Candidate targets from redirects, certificates, DNS records and leaked logins
* Vulnerability assessment
  * Vulnerability scanning with nuclei, planned per origin: web assets that serve one backend are scanned once and findings are confirmed on each by replay
  * Fuzzing with nuclei and dalfox
  * Out-of-band checks through a self-hosted or public interactsh server
  * Daily runs against checks newly added to the library
  * Investigate: AI verification of a finding, with a replay a person approves
  * Software CVE inference against a local NVD corpus
  * Secret mining across stored responses
  * Web hygiene checks on headers, cookies, CSP and CORS
  * Domain posture checks on SPF, DMARC, DKIM, MTA-STS, DNSSEC and CAA
  * EPSS and CISA KEV exploit intelligence, refreshed nightly
  * Evidence ladder and triage carried across scans
* Detections
  * Exposed AI services such as Ollama and LiteLLM, and the models they list
  * Origin servers that answer directly past a CDN
  * Cloud storage buckets anyone can list or read
  * Broken link hijacking
  * Lookalike domains with a verdict for each
  * Infostealer infections from Hudson Rock
  * Mobile apps declared by a target's hosts, from Apple and Google
  * Hostname ownership checks
* Attack surface management
  * Seven result dimensions across targets and per scan
  * Query language with autocomplete and saved rules
  * Ask: questions in plain words, answered as counted rows
  * Project dashboard scoped by target, organization and tag
  * Correlation graph and cross-target links
  * Exposures from keywords, saved rules, correlation and an AI judgement
  * What's new since the last visit
  * Compare any two runs of a target
  * Timeline views across the last 10, 25 or 50 runs
  * Tripwires that notify or start a focused scan when results match
  * Recon notes anchored to assets
  * Bulk triage, selection and export
* Scanning
  * Scan engines built from stages, with a built-in engine per project
  * Passive, normal and aggressive intensity
  * Scan contexts for authentication, scope, proxies and rate limits
  * Single-run overrides and focused rescans
  * Pause, resume and cancel
  * One-off, interval, daily and cron schedules
  * Projects for separating engagements
* Bug bounty
  * Bug bounty and corporate instance modes
  * Bounty Hub with HackerOne and Intigriti sync and the public program feed
  * HackerOne reports and earnings
  * Program watches with certificate transparency monitoring
* Integrations
  * MCP server for AI agents
  * Remote control over Telegram
  * Burp Suite connector: browsed traffic in, findings and requests out
  * Issue filing into Jira Cloud, Jira Data Center, GitHub and GitLab
  * OpenAI, Anthropic, Google and OpenAI-compatible AI providers
  * Notifications on Slack, Telegram, Microsoft Teams, email, webhooks and Apprise URLs
* Reporting
  * PDF reports from configurable sections and themes
  * CSV, JSON and text exports
* Toolbox for one-off lookups: WHOIS, DNS, subdomains, HTTP probe, IP intelligence, CVE and domains by organization
* Arsenal for nuclei templates, wordlists and threat intelligence feeds
* Users and administrators with per-user project access and features
* Two-factor authentication, access keys for the HTTP API and encrypted API keys

## Quick Installation

reNgine installs on a Linux host, local or VPS, with one script. It checks for Docker and Docker Compose v2, sizes the database for the machine, generates the secrets and starts the stack behind a Caddy reverse proxy that terminates HTTPS.

```bash
curl -fsSL https://github.com/yogeshojha/rengine/releases/latest/download/install.sh -o install.sh
sudo bash install.sh
```

The guided setup asks where the instance is reached: a public domain with a Let's Encrypt certificate, a server address with a self-signed certificate, this machine only, or a domain or server address with its own certificate. It then asks for the UI port, whether the API is also published over plain HTTP on 127.0.0.1, and the administrator credentials. Everything else is generated. The UI, agents and connectors all reach the API at `/api` on the same origin, so no other port needs to be open.

For an unattended install, pass the answers as flags:

```bash
sudo bash install.sh --domain asm.example.com
sudo bash install.sh --local --ui-port 8080
sudo bash install.sh --domain rengine.corp.example --tls-cert fullchain.pem --tls-key key.pem
```

With `--tls-cert` and `--tls-key`, `--domain` or `--ip` names the host and Let's Encrypt is not used. The certificate file holds the certificate followed by its chain, and the key is RSA, Ed25519 or ECDSA P-256, P-384 or P-521 with no passphrase. The installer refuses a key that does not match or a certificate that has expired, and copies both into `tls/` in the install directory. `sudo rengine tls set <cert> <key>` replaces them later and restarts Caddy alone, and `rengine tls show` prints the names and the days left. When the certificate is issued by a private CA, a client that verifies certificates, such as the Burp extension or an MCP client, needs that CA in its trust store. Backups do not hold the certificate or its key.

The administrator password comes from the prompt, from stdin with `--admin-password-stdin` or from `RENGINE_ADMIN_PASSWORD`, and is generated when none is given. `install.sh --help` lists every option. 4 GB of memory and 10 GB of disk are the minimum. 8 GB of memory and 25 GB of disk are recommended for regular scanning.

Images are published for amd64 and arm64 on Docker Hub and on the GitHub Container Registry. `--image ghcr.io/yogeshojha/rengine` installs from the second, and `--image` also takes the prefix of a private mirror.

After the install, the `rengine` command manages the instance:

```bash
sudo rengine status      # services and API health
sudo rengine logs api    # follow one service
sudo rengine backup      # archive the database, scan media and settings
sudo rengine update      # move to the latest release
```

A backup holds the instance key. Run from a terminal, `rengine backup` asks for a passphrase and encrypts the archive with it.

To regain access to an account, `sudo rengine reset-password <username>` asks for a new password and signs the account out everywhere. `--remove-2fa` also removes two-factor authentication. A password piped to stdin skips the prompt.

### From source

A checkout installs the same way with images built locally instead of pulled. Cloning needs `git`:

```bash
git clone https://github.com/yogeshojha/rengine && cd rengine
sudo bash install.sh --build
```

For development with hot reload, copy `.env.example` to `.env`, set a secret key and the credentials, then `docker compose up -d --build` and `make migrate`. The development UI serves at `http://127.0.0.1:5173`.

## Updating

```bash
sudo rengine update
```

The update pulls the new images, saves a database snapshot to `backups/`, stops the services, applies the migrations and starts the new release. Running scans resume afterwards and repeat the stages that were in flight. `rengine update --no-backup` skips the snapshot.

`rengine update` leaves the Caddyfile as written. To pick up a release's proxy settings, run that release's `install.sh` and choose Keep the settings and redeploy. The Caddyfile is written again from the stored mode, own certificate included, and Caddy is restarted alone.

To return to the earlier release, run `rengine update v<earlier> --no-backup`. If the database was already migrated, follow it with `rengine restore backups/<snapshot>`.

A source install updates with `git pull`, then `install.sh --build`.

## Upgrading from reNgine 2.x

reNgine 3.0 is a complete rewrite, built from scratch. It is not backward compatible with 2.x: a 2.x database, scan engine, API client or configuration does not work with 3.0. Moving to 3.0 means a new instance from the installer, with the targets added again.

reNgine 2.x and earlier receive no further fixes or security updates. Security fixes go to 3.0.x.

## Community Integrations

These projects are built and maintained by members of the reNgine community. Visit each project's repository for documentation, setup instructions and support.

* [reNgine 3 Mobile](https://github.com/whiterabb17/rengine3-mobile) is a mobile companion for reNgine 3 by [@whiterabb17](https://github.com/whiterabb17).

## Contributing

Contributions of all sizes are welcome: code, documentation, bug reports, feature proposals and interface work.

1. Read the [Contributing Guide](.github/CONTRIBUTING.md)
2. Pick an [open issue](https://github.com/yogeshojha/rengine/issues) or propose a new one
3. Fork the repository and create a branch
4. Make the change, run `make lint` and `make test`, and open a pull request

Development setup and commands are in [dev-README.md](dev-README.md). First-time open source contributors are welcome.

## reNgine Support

Read the [documentation](https://rengine.wiki) before asking for help. Most questions are answered there.

* Do not use GitHub issues for support requests.
* Open a GitHub issue for confirmed bugs and feature requests.

## Support and Sponsoring

Ways to support the project:

* Adding a [GitHub Star](https://github.com/yogeshojha/rengine)
* Writing or posting about reNgine
* Nominating the author for [GitHub Stars](https://stars.github.com/nominate/)
* Sponsoring through the links in [FUNDING.yml](.github/FUNDING.yml)

## Reporting Security Vulnerabilities

1. Do not disclose the vulnerability in a public issue or forum.
2. Open the [Security tab](https://github.com/yogeshojha/rengine/security) and choose "Report a vulnerability".
3. Include steps to reproduce, the impact and any suggested fix.

Reports are usually answered within 72 hours. Responsible disclosure is credited after the fix is released, unless the reporter prefers to stay anonymous. See [SECURITY.md](.github/SECURITY.md).

## Acknowledgements

reNgine 3.0 was built with [Claude Code](https://claude.com/product/claude-code). Thanks to Anthropic for supporting reNgine through [Claude for Open Source](https://claude.com/contact-sales/claude-for-oss).

## License

Distributed under the GNU GPL v3 License. See [LICENSE](LICENSE) for more information.

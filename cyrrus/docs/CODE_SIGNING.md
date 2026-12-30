# Code signing research (M5.1)

Goal: kill SmartScreen/antivirus warnings on the Windows installer and any
future binaries. Researched 2026-12-29; prices/policies change — re-verify
before applying.

## Options

### 1. SignPath Foundation — free, OSS-only (recommended if eligible)

- Free code-signing certificate for OSI-licensed open-source projects,
  issued to the SignPath Foundation (they vouch for the build).
- Private key lives on their HSM; signing happens inside SignPath.io CI —
  requires the build to be fully automated in CI (GitHub Actions etc.)
  and signed artifacts to come straight from the repo.
- Conditions (signpath.org/terms): OSI-approved license, **no commercial
  dual-licensing**, no proprietary components, actively maintained,
  already released, documented.
- **Conflict to resolve:** the project roadmap keeps dual licensing open
  for later. SignPath's terms exclude "commercial dual-licensing" — if
  that stays a real possibility, SignPath Foundation is off the table
  unless the plan changes. Decide before applying; the application is
  cheap, the policy is not.

### 2. Certum Open Source Code Signing — cheap, paid

- Certum sells discounted code-signing certificates for OSS projects
  (roughly tens of USD/year historically — verify current price).
- Standard OV/IV cert: requires identity validation of a person or org;
  for a hobby org this means validating "Breezy" as an entity or an
  individual maintainer.
- Works with any signing pipeline (signtool, osslsigncode on Linux CI).

### 3. Azure Trusted Signing / SSL.com eSigner — paid services

- Azure Trusted Signing: ~$10/month, needs an Azure subscription and org
  validation — overkill for a hobby release but the smoothest UX if the
  project ever earns revenue.
- SSL.com eSigner: subscription-based cloud signing, similar tradeoffs.

### 4. Self-signed — status quo

- Free, zero friction to produce, but SmartScreen still warns (worse:
  unknown publisher warnings persist). Only honest option for local dev
  builds, not releases.

## Recommendation

1. **Short term (0.4.0):** ship unsigned with documented warnings and
   published SHA-256 checksums — already the plan.
2. **Before 1.0:** decide the dual-licensing question first. If dual
   licensing is still live → Certum OSS cert (paid, compatible).
   If single-license AGPL → apply to SignPath Foundation once the
   release pipeline is CI-automated (it largely is: GitHub workflows
   already build releases).
3. **Either way:** the signing step slots into the existing release
   workflow after the installer build — the artifacts are deterministic
   per tag.

## What signing does NOT fix

- Antivirus heuristics flagging brand-new unsigned-ish binaries can lag
  even valid signatures by days — publish early, expect a quiet period.
- Linux/macOS artifacts: Windows Authenticode only covers Windows; macOS
  notarization and Linux distro packaging are separate tracks (both are
  "on demand" per the roadmap anyway).

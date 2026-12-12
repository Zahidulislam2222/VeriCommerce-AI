# Documentation

VeriCommerce AI is developed and operated by **Zahidul Islam**. These documents describe implemented behavior, observed release evidence and clearly marked future targets. Every measured result states where and when it was measured; targets and plans are labelled as such. Generated product records used for testing are not customers, orders or business outcomes.

Start with the [project README](../README.md). Clients usually read the product, trust and legal documents; developers continue with setup, architecture and the API.

## Product and roadmap

| Document | What it covers |
|---|---|
| [Roadmap](ROADMAP.md) | Staged path to 1M+ simultaneous users, the availability track, merchant-production and product work |
| [AI assistant](AI-ASSISTANT.md) | How answers are produced and checked, safety controls, cost limits and evaluation results |
| [Public website](PUBLIC-WEBSITE.md) | Page inventory and maintained content |
| [Build plan](BUILD-PLAN.md) | The ten engineering phases, their acceptance criteria and execution ledger |

## Trust, security and law

| Document | What it covers |
|---|---|
| [Security policy](../SECURITY.md) | Reporting, response targets, supported releases and implemented controls |
| [Threat model](THREAT-MODEL.md) | Assets, threats, mitigations and residual risks |
| [Privacy and law](PRIVACY-AND-LEGAL.md) | Data handling, retention, rights, and EU/US applicability (GDPR, AI Act, accessibility, FTC, state laws, Shopify terms) |
| [Accessibility](ACCESSIBILITY.md) | WCAG 2.2 AA target, implemented interaction requirements and remaining review |
| [Release readiness](RELEASE-READINESS.md) | Every requirement's state, evidence, owner and merchant-production blockers |

## Operations and scale

| Document | What it covers |
|---|---|
| [Operations](OPERATIONS.md) | 99% availability objective, error budget, backups, recovery objectives, incident response and runbooks |
| [Scalability and cost](SCALABILITY-AND-COST.md) | Workload model toward 1M+ simultaneous users, staged architecture, measured results and cost arithmetic |
| [Deployment and CI](DEPLOYMENT-CI.md) | Local-first releases, parity checks and supply-chain gates |
| [Release evidence](RELEASE-VERIFICATION.md) | Observed release results and their scope, newest first |

## Build and integrate

| Document | What it covers |
|---|---|
| [Setup](SETUP.md) | Frontend, PostgreSQL, API, worker and checks |
| [Architecture](CORE-ARCHITECTURE.md) | Components, trust boundaries, evidence lifecycle and design decisions |
| [API](CORE-API.md) | Accounts and roles, ingestion, search and answers, drafts, Shopify, publishing and operations endpoints |
| [Configuration](CONFIGURATION.md) | Typed settings, public build inputs and protected secrets |
| [Data, models and evaluation](DATA-MODELS-EVALUATION.md) | Data provenance, model card, licenses and what evaluations establish |
| [Frontend design](FRONTEND-DESIGN.md) | Visual system, tokens, media provenance and motion |

Narrative overview of the October 2026 release (version 0.2.0): [technical overview](../my-project-view/technical-overview.md) and its [PDF](../my-project-view/VeriCommerce%20AI%20%E2%80%94%20Comprehensive%20Technical%20Overview.pdf). Contributors: [contributing](../CONTRIBUTING.md), [code of conduct](../CODE_OF_CONDUCT.md), [change history](../CHANGELOG.md). Infrastructure: [overview](../infra/README.md), [core runtime](../infra/core/README.md), [cloud adapters](../infra/cloud/README.md). Backend: [backend](../backend/README.md). Model lab: [lab](../lab/README.md).

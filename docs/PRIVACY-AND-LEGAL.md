# Privacy, data governance and US/EU applicability

Operator: **Zahidul Islam**. Contact [muhammadzahidulislam2222@gmail.com](mailto:muhammadzahidulislam2222@gmail.com). This document describes engineering facts and required legal assessment; it is not a certification or individualized legal opinion. The website's [privacy notice](https://vericommerce.zahidul-islam.com/privacy), [terms](https://vericommerce.zahidul-islam.com/terms) and [cookies information](https://vericommerce.zahidul-islam.com/cookies) govern visitor-facing explanations.

## Current data handling

The live application includes the account, upload, read-only connector, development-store publishing and optional answer-check
handling below. External integration, recovery and release-specific checks are
recorded separately in [release evidence](RELEASE-VERIFICATION.md).

| Data | Purpose / current treatment |
|---|---|
| Opaque access cookie and server token hash | Select temporary isolated workspace; configured12h expiry |
| Account email, scrypt password hash, memberships, opaque session hash, encrypted second-factor secret and one-time recovery codes | Persistent workspace access with owner/reviewer/editor/viewer permissions; email verification and password recovery by single-use tokens; own-data export and account deletion |
| Product/source/passages/revisions | Ingestion, current-evidence retrieval, lineage and changed-source invalidation |
| Drafts, citations, job/evaluation state | Durable work, approval/export and measured regression |
| Private uploaded bytes and parsed document text | Bounded CSV/JSON/PDF/static-raster processing; validated images served only to the authorized workspace |
| Shopify app credentials and encrypted store token | Catalog connection: `read_products` only, no customer or order access. Separate publishing connection: approved product-description writes to an allowlisted development store only |
| Answer-check request (when enabled) | The question and up to six passages with their product names go to OpenRouter and the provider it routes to (Anthropic or a cloud host of the same Claude model); the application keeps only daily counts and cost, not the text |
| Audit metadata | Action/entity/time; application audit excludes raw source/query text and cookie tokens |
| Rate-limit keys | Abuse bounds; hashed identifiers do not automatically become anonymous data |
| Browser storage | Browser workspace approvals; clearing it does not clear server state |
| Contact email | Visitor's mail application sends to operator; no hidden automatic form submission |

Search questions are processed to retrieve passages and are not stored as query text in application audit records. Source/imported text and resulting drafts are stored until cleanup. Technical edge/hosting logs may contain addresses and request metadata. The application has no configured advertising or behavioral-analytics integration; infrastructure-provider practices require their own review.

The candidate Ask interface keeps at most six recent question texts and their visible product IDs in browser-page memory, without saving old answers or citations as chat history. Restart, reload, identity/workspace change and leaving the workspace clear that local context; these controls do not delete server evidence, logs or backups. Each search still sends its question to the project server for authorized local extractive retrieval. No external language-model provider receives these questions through this path. Keep sensitive data out of questions and imports; final deployment status is recorded in [release evidence](RELEASE-VERIFICATION.md).

The worker purges expired temporary workspace records and dependent live data. Persistent account data remains after session expiry/logout. Source deletion purges its original uploaded bytes, retains historical extracted revisions, and tombstones current evidence while invalidating dependent approvals. Historical text and backups are not automatically erased by a source deletion. Expiry is not an immediate erasure guarantee across logs/backups. Log/backup retention periods and automated deletion across restored backups are not fully verified. Do not claim end-to-end encryption, fixed backup erasure deadlines or indefinite durable storage.

### Retention and deletion decisions

| Data class | Current lifecycle | Operational decision still needed |
|---|---|---|
| Temporary workspace | Configured 12-hour access expiry; worker purges expired workspace data | Verify cleanup timeliness and all external log/backup copies |
| Account and persistent workspace | Session expiry/logout ends access without deleting stored work; the account holder can export their data and delete the account; the erasure log is re-applied by the documented restore procedure | Set a retention period for inactive accounts and document legal holds |
| Source/upload | Source deletion removes original bytes and current eligibility; extracted revision history remains | Separate evidence retirement from an applicable erasure request and reconcile dependent records |
| Shopify connection/import | Disconnect removes local credentials; imported evidence retirement excludes active records while historical provenance may remain | Review remote app removal, vendor retention and the applicable distribution/compliance path |
| Exports and backups | Exported files can leave operator control; dated encrypted recovery copies are retained | Set expiry, key recovery, restore-time deletion replay and recipient responsibilities |
| Logs, rate keys and audit | Security/operational metadata; raw audit question/source text is excluded | Set purpose-specific duration, access review, deletion checks and incident evidence holds |

Maintain a private processing register with purpose, controller/processor role, data categories, users/recipients, processing and support regions, vendor/subprocessor terms, lawful basis where required, retention trigger, deletion owner and proof. Review it before accepting a new data class, adding a region/vendor, enabling optional tracking, or changing model use. Restoration must reapply accepted deletion records before exposing data; keeping every historical source forever is not a default answer to a valid erasure obligation.

Use generated or explicitly permitted non-sensitive inputs. Do not upload customer records, health data, payment details, credentials or confidential merchant material. Temporary access has no recovery; loss of the cookie can prevent retrieval. Account holders can recover access by email and can export or delete their data. Export needed content separately.

The current permitted-store connection imports product catalog data only. Account
email and access metadata remain personal data even when product examples are
synthetic. Before real merchant use, establish user/processing/support locations,
controller/processor roles, vendor agreements and subprocessors, transfer basis,
retention and rights-request procedures. These contractual and operational checks
are pending. Workspace owners use authenticator two-step sign-in; provider-account MFA and
disk encryption have not been verified. Encrypted tokens and tested encrypted
backups do not establish encryption of every stored record or complete legal
compliance. [EDPB small-business guidance](https://www.edpb.europa.eu/sme_en).

## Permissions, rights and takedown

Before importing or redistributing product descriptions, manuals, images, reviews or training rows, record ownership/license, permitted purposes, retention and any third-party restrictions. Public availability is not permission to republish or train. Generated imagery must not be used as evidence of real product characteristics or certifications.

Send privacy, access, correction, deletion or rights/takedown requests to the contact above. Include the affected page/source and enough non-secret context to locate it; never send session tokens or identity documents unsolicited. The operator must assess identity proportionately, applicable rights, legal holds, recipients and removal impact. No automated rights-request portal or guaranteed response deadline is currently implemented.

Future deletion must remove/invalidate source descendants across passages, vector indexes, graphs, caches, drafts, exports where controlled and training lineage. Maintain deletion tombstones for recovery. Removing a training row does not remove its influence from weights; retrain/discard affected adapters when required rather than claiming unverified unlearning.

## European Union assessment

GDPR applicability depends on processing and territorial scope, including relevant EU establishments and certain offering/monitoring involving people in the EU. Free access does not by itself establish an exemption. Assess actual targeting, roles and data flows rather than assuming that a foreign operator or small project is outside scope. [European Commission applicability](https://commission.europa.eu/law/law-topic/data-protection/information-business-and-organisations/application-gdpr_en), [EDPB territorial-scope guidelines](https://www.edpb.europa.eu/documents/guideline/guidelines-32018-on-the-territorial-scope-of-the-gdpr-article-3-version-adopted_en).

For a merchant service, determine controller/processor responsibilities per processing purpose; document lawful basis, notices, minimization, retention, rights handling and security. Where processing for a merchant requires it, establish an Article 28 agreement, subprocessor terms and instructions. [European Commission controller/processor clauses](https://commission.europa.eu/publications/standard-contractual-clauses-controllers-and-processors-eueea_en). Assess international transfers, an appropriate transfer mechanism and supplementary measures; hosting abroad alone does not settle compliance.

Assess DPIA/DPO/representative duties where applicable. Review electronic communications/cookie rules before optional tracking or storage is introduced. Essential session storage and future analytics have different purposes; do not deploy a consent banner as a substitute for lawful processing or accurate notices.

Personal-data incidents require a documented risk assessment and jurisdiction-specific notification decision. GDPR Article 33 generally requires supervisory-authority notification where applicable within 72 hours of awareness unless unlikely to risk rights/freedoms, with reasons for delay; high-risk affected-person notification has its own test. Obtain competent legal support and do not wait for technical restoration before assessing notification. [EDPB breach guidance](https://www.edpb.europa.eu/sme/assess-the-risks/data-breaches_en).

## United States assessment

The US has federal sector-specific and state privacy/security rules, not one universal website privacy certification. The FTC emphasizes truthful privacy promises, data minimization and appropriate security. Review product/marketing claims, endorsements and any sensitive-data use against the actual service. [FTC privacy/security guidance](https://www.ftc.gov/business-guidance/privacy-security).

California obligations depend on applicable business definitions/thresholds and processing, not merely a website being reachable there. Assess rights/notices, sale/sharing and sensitive information against the current law; other states require separate analysis. Do not claim all US privacy requirements are met because the application has a privacy page. [California Attorney General CCPA guidance](https://oag.ca.gov/privacy/ccpa).

HIPAA assessment is relevant only if the service's actual role and data bring it into covered-entity/business-associate processing. Health-related product copy alone does not establish that classification. The current application is not approved for protected health information. A future regulated workflow needs an eligible service configuration, applicable business-associate agreements, subcontractor/region review, risk analysis and operational safeguards before data is sent; encryption or a cloud provider's certificate is insufficient. [HHS cloud-computing guidance](https://www.hhs.gov/hipaa/for-professionals/special-topics/health-information-technology/cloud-computing/index.html).

Assess children's-data rules if a service is directed to children or has relevant actual knowledge. The current interface is intended for business/product information and does not provide a children's-data consent system. [FTC COPPA guidance](https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions).

## Other laws and platform terms

This summary records which further rules were considered and how they apply to the service as it operates today. It is engineering assessment, not legal advice.

| Rule | Applies today? | Current treatment |
|---|---|---|
| EU AI Act, Regulation (EU) 2024/1689 ([text](https://eur-lex.europa.eu/eli/reg/2024/1689/oj)) | Likely, for transparency | Article 50 requires people to be told when they interact with an AI system; its transparency duties apply from 2 August 2026 under the adopted timetable (check the current consolidated text, as amendments were proposed in 2025). The Article 4 AI-literacy duty has applied since 2 February 2025 under the same timetable. Both assistants state that they are automated; the workspace assistant also says that an outside model may choose quotations, and public help says it uses no AI model. Product Q&A and drafting are not listed high-risk uses; reassess before adding profiling, recommendations that affect people's access to services, or generated content |
| European Accessibility Act, Directive (EU) 2019/882 ([text](https://eur-lex.europa.eu/eli/dir/2019/882/oj)) | Assess before selling to EU consumers | Applies from 28 June 2025 to e-commerce services offered to consumers; microenterprises offering services are exempt. The interface targets WCAG 2.2 AA; see [accessibility](ACCESSIBILITY.md) |
| EU ePrivacy rules on device storage ([Directive 2002/58/EC](https://eur-lex.europa.eu/eli/dir/2002/58/oj)) | Yes | Only strictly necessary storage (session cookie, local approvals) is used, so no consent banner is needed; any future analytics needs prior consent |
| EU Digital Services Act ([Regulation (EU) 2022/2065](https://eur-lex.europa.eu/eli/reg/2022/2065/oj)) | Assess if offered to EU users | Storing user uploads at the user's request makes the service a hosting service, which carries notice-and-action and related hosting duties (Articles 11–18; transparency reporting under Article 15 does not apply to micro and small enterprises). Workspaces are private and nothing is publicly disseminated, so the additional online-platform duties do not apply today |
| FTC Act Section 5, including AI claims ([FTC AI guidance](https://www.ftc.gov/industry/technology/artificial-intelligence)) | Yes | Marketing and documentation state measured results with their scope (for example, that an evaluation ran on a generated catalog and was written by an AI agent) and keep targets separate from facts; no general accuracy or revenue claims are made |
| CAN-SPAM Act ([FTC guide](https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business)) | Limited | Only transactional account emails (verification, recovery) are sent; no marketing email. Add opt-out handling before any marketing email |
| Americans with Disabilities Act ([DOJ web guidance](https://www.ada.gov/resources/web-guidance/)) | Assess for US commercial use | No specific web regulation for private businesses; WCAG is the common benchmark and is the project's target |
| US state privacy laws (for example [California](https://cppa.ca.gov/)) | Not at current scale | Most apply above thresholds of consumers or revenue that the service does not reach; reassess when merchant or customer data is accepted |
| Colorado AI Act ([SB 24-205](https://leg.colorado.gov/bills/sb24-205)) and similar state AI laws | Not for current uses | Aimed at high-risk AI in consequential decisions (employment, credit, housing and similar), which the service does not make |
| Shopify API License and Terms ([terms](https://www.shopify.com/legal/api-terms)) | Yes | Requests only the scopes it needs (`read_products`; `write_products` for development-store publishing); no customer data, so Shopify's protected customer data requirements are not triggered |
| PCI DSS ([PCI SSC](https://www.pcisecuritystandards.org/)) | No | The service never receives, stores or transmits payment card data |

## Release requirements before handling merchant/customer personal data

Complete a data map and retention schedule, contractual role/DPA and subprocessor review, rights/takedown workflow, transfer assessment, credential encryption/key management, incident notification process and independently tested deletion/restoration controls. Publish accurate operator disclosures where legally required; do not invent an office, registration, certification or governing jurisdiction.

The accountable operator should approve a readiness record for the actual countries, data and business model, supported by qualified legal review for unresolved applicability. Record a decision for access/correction/deletion/objection requests, applicable opt-out signals, children/sensitive data, breach notification, advertising claims and accessibility obligations. Technical changes and legal/contractual acceptance are separate checklist items; a clean scanner result cannot close the latter.

The current source-grounded design supports provenance and human approval, but those controls alone do not establish privacy, advertising, accessibility or AI-regulatory compliance. Reassess obligations as generative models, recommendations, profiling, advertising or automated decisions are introduced.

## AI governance and product claims

Assess the current retrieval assistant's purpose, users, data flows, AI identification, quoted-source limitations and human contact path now, alongside any future generative functionality. Local extractive retrieval and visible transparency controls do not determine a legal risk category or establish compliance. Before adding generative chat, learned recommendations or training/distribution of adapted models, assess the changed purpose, EU AI Act role and risk category. Obligations differ for system providers, deployers and general-purpose model providers; using an embedding model does not by itself settle that assessment. Review applicable transparency, generated-content disclosure, literacy, documentation and monitoring duties against the current implementation timeline. No exemption or risk classification is asserted here. [European Commission AI Act guidance](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai).

Keep model/dataset provenance, intended use, limitations and human approval visible. Never claim an image proves medical suitability, certification or performance, and never advertise accuracy or conversion gains from generated regression data. Permission to use a model is separate from permission to reuse its training material or a merchant’s content. Reassess obligations before introducing sensitive profiling or consequential automated decisions.

## Outside answer check (2026-12-12)

When enabled (`VC_VERIFIER_ENABLED`), a workspace question the strict rule declines may be sent with up to six short passages from that workspace, with their product names, to OpenRouter, which routes them to a provider hosting Anthropic's Claude Haiku 5.5 (Anthropic or a cloud host of the same model). Each request declines training-data collection. No account data (email, names, IDs) is sent. Temporary workspaces hold generated data. An owner workspace connected to a real store sends that store's catalog text. Before real customer data is used, the operator must confirm OpenRouter's and Anthropic's processing terms, data locations and retention for that use. That review has not been done; it is a legal/contract gap, not a verified control. The public privacy page states this flow.

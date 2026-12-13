# PermitSignal — Product Vision & Strategic North Star

**Status:** Product direction approved for planning; implementation must still be validated against the existing codebase.  
**Last updated:** 2026-12-10  
**Repository:** `mycomind4-arch/permitsignal`  
**Working branch for this documentation update:** `hardening/production-readiness-2026-12-08`

## 1. The North Star

**PermitSignal sees opportunity before it becomes obvious. From first proposal to finished project.**

PermitSignal is a construction-development intelligence platform. It monitors fragmented municipal and other approved public information, turns it into traceable project intelligence, identifies which businesses may benefit, and alerts them when useful opportunities emerge.

The initial commercial wedge is deliberately focused: **help contractors find relevant work earlier and with less research effort.** The long-term platform can serve suppliers, distributors, developers, investors, design firms, and other organizations that need reliable construction-market intelligence.

Do not turn the broad vision into an excuse to build everything at once. Build the smallest reliable workflow that proves customer value, then expand from evidence.

## 2. Target Customer and Initial Market

### Initial customer
Independent and small-to-mid-sized contractors who need a dependable pipeline of relevant local projects. Start with one or a few clearly defined trades and learn what makes a lead actionable for them.

### Initial geography
**Humboldt County, California, as the pilot market, with a deliberate path to broader California coverage.** Do not attempt nationwide coverage at the outset.

### Expansion sequence
1. Prove source collection, extraction, matching, and alert usefulness in Humboldt County.
2. Add nearby or additional California jurisdictions only when source onboarding is repeatable and quality is measured.
3. Expand statewide once coverage and operating costs are understood.
4. Consider nationwide coverage only after the California model is reliable and commercially validated.

## 3. Product Promise and Core Workflow

The product should make three things immediately clear:
1. **Discover:** What new or changing development opportunities appeared?
2. **Understand:** What is happening, what evidence supports it, and what is still unknown?
3. **Connect:** Which opportunities fit this customer's trades, territory, and business preferences?

The core loop:

1. Monitor approved official public sources and record source health.
2. Detect new documents and changes without repeatedly processing unchanged content.
3. Extract structured project facts with evidence and provenance.
4. Normalize and deduplicate records across sources.
5. Classify project stage, relevant trades, geography, and likely fit.
6. Rank opportunities using transparent, explainable signals.
7. Deliver useful alerts and let the customer save, investigate, and track opportunities.
8. Capture feedback and outcomes to improve matching.

Every opportunity must link back to its source evidence. Never invent a project, fact, contact, deadline, project value, or status.

## 4. Opportunity Lifecycle Coverage

The key differentiator is to discover projects as early as reliable public evidence allows, not merely list issued building permits.

Prioritize monitoring these stages where official sources make the information available:

- Early planning proposals and pre-application notices
- Planning commission and city/county agenda packets
- Zoning applications, variances, and conditional-use applications
- Subdivision and site-development applications
- Environmental review and public notices
- Development and building permit applications
- Approved and issued permits
- Public works, infrastructure, and procurement/bid notices
- Later project updates and verified construction milestones

Represent the stage as a sourced status with an observed date. Do not imply that a planning proposal is approved, funded, permitted, awarded, or under construction unless the source supports that claim.

## 5. Product Capability Map

These capabilities describe the intended product. They are not claims that every feature currently exists.

### A. Opportunity Radar
A prioritized feed of newly discovered and changed projects, including early-stage planning signals. Filters should include geography, trade, project type, stage, date, and source.

### B. Development Intelligence Map
A map of evidence-backed project locations and development activity. Each pin opens a project record with location quality, stage, timeline, source links, and confidence/unknowns. Never map an unverified address as exact.

### C. Contractor and Trade Matching
Customers define their trades, service territory, preferred project types, minimum/maximum project size where appropriate, and exclusions. Explain why a project matches and what evidence supports the match.

### D. Project Investigator
Generate a concise, structured project brief:
- What the public record says is proposed or happening
- Current documented stage and observed dates
- Site address/location and location precision
- Owner, applicant, developer, architect, engineer, or contractor only when supported by source evidence
- Project size/value only when explicitly sourced or clearly labeled as an estimate with method and uncertainty
- Trades that may be relevant, with reasoning
- Missing information and verification questions
- Original source documents, URLs, excerpts, and retrieval dates

### E. Alerts and Briefings
Start with reliable daily email digests and high-priority in-product alerts. Later consider instant notifications and SMS only after alert quality, consent, and delivery costs are validated. Include what changed, why it matters, and the evidence link.

### F. Project Timeline and Change Detection
Connect records and source events into a project history from proposal through documented approvals and permits to later verified milestones. Preserve source-specific facts and conflicting records rather than silently overwriting them.

### G. Company and Market Intelligence
Over time, connect developers, property owners, design professionals, general contractors, subcontractors, agencies, and suppliers when relationships are supported by public evidence. Show provenance and distinguish confirmed relationships from inferred associations.

### H. Contractor Opportunity Pipeline
Allow customers to save and manage leads through stages such as New, Interested, Contacted, Estimating, Bid Submitted, Won, and Lost. Support notes, follow-up dates, and outcomes. Keep the first version lightweight; do not build a full CRM prematurely.

### I. Natural-Language Research Assistant
Allow questions such as:
- What new commercial development proposals appeared in my territory?
- Which recent projects may need electrical, roofing, concrete, or HVAC work?
- What changed in the last seven days?
- Show projects that are still in planning and have not yet reached a documented building-permit stage.

Answers must be grounded in the collected records, show clickable evidence, state uncertainty, and avoid fabricating missing information.

## 6. Differentiators to Build Toward

1. **Earlier discovery:** Surface useful, sourced planning and development signals before the ordinary permit stage when possible.
2. **Two separate scores:** Keep customer-fit/match separate from evidence quality/confidence. Never present heuristic confidence as a calibrated probability.
3. **Explainable missed-opportunity detection:** Identify relevant projects even when source terminology does not explicitly name the customer's trade. Explain the inference and label it as inferred.
4. **Project relationship graph:** Connect organizations and project participants only when evidence supports the relationship; preserve source and confidence.
5. **Useful change intelligence:** Alert on meaningful status or document changes, not noisy repeated crawls.
6. **Market trend analysis:** Summarize activity by geography, stage, project type, and trade only when the underlying sample is adequate and limitations are disclosed.

These are strategic differentiators, not permission to add speculative AI features before the core data pipeline is trustworthy.

## 7. Experience and Interface Principles

The interface should feel like a professional construction-intelligence terminal, not a generic admin template.

- Dark charcoal/black foundation with restrained purple and blue accents.
- Clear typography, compact information density, and low-friction navigation.
- Home/Command Center answers: What is new? What deserves attention? What changed?
- Primary areas: Command Center, Opportunity Radar, Live Map, Projects/Permits, Planning Watch, Project Intelligence, Companies, Market Intelligence, My Pipeline, and Alerts.
- Prioritize fast search, filters, saved views, and evidence access over decorative charts.
- Empty states must be honest and useful. Never display fabricated sample opportunities as real leads.
- Make the source and evidence trail visible without overwhelming the main workflow.

## 8. Business Model Hypothesis

Test paid access to actionable intelligence, not merely access to a raw database. Initial pricing is a hypothesis to validate, not a commitment:

- Explorer: free, limited discovery experience
- Professional: approximately $39/month
- Business: approximately $89/month
- Enterprise: custom pricing

Potential paid value: more territories, saved searches, timely alerts, richer project reports, company monitoring, team access, exports, and integrations.

Do not build billing complexity until customer interviews and pilot usage establish willingness to pay. A small number of contractors who repeatedly act on useful leads is stronger evidence than a large volume of unqualified signups.

## 9. Phased Roadmap and Release Gates

### Phase 1 — Prove the useful local workflow
- [ ] Inspect and preserve the existing application, database, extractors, CLI, API, dashboard, tests, and source manifests.
- [ ] Verify the Humboldt County source inventory and record source access, freshness, and failure states.
- [ ] Add or prioritize early planning/agenda/public-notice sources where legally and technically appropriate.
- [ ] Normalize and deduplicate records across sources.
- [ ] Ensure every result carries source URL, excerpt/evidence, retrieval/observed date, and extraction provenance.
- [ ] Implement a simple, explainable trade-and-territory match.
- [ ] Deliver a useful daily digest.
- [ ] Manually review at least 25 real opportunities against original sources.
- [ ] Interview/recruit three local contractors in one focused segment and validate whether the leads are earlier or easier to act on than their current process.

**Phase 1 exit gate:** No expansion until source reliability, extraction quality, and real contractor usefulness are demonstrated with recorded evidence.

### Phase 2 — Make the intelligence useful
- [ ] Project summaries grounded in source text
- [ ] Separate match and evidence-quality scores
- [ ] Project timelines and meaningful change detection
- [ ] Search, filters, saved searches, and watchlists
- [ ] Interactive map with location precision
- [ ] Natural-language search over verified records

### Phase 3 — Make it commercially ready
- [ ] Secure user and organization authentication/authorization
- [ ] Tenant isolation and per-customer preferences
- [ ] Customer profiles, service territories, and team access
- [ ] Lightweight opportunity pipeline
- [ ] Consent-based alert preferences and delivery controls
- [ ] Billing only after demand validation
- [ ] Backups, restore drills, monitoring, rate limits, retention, deletion, and incident procedures
- [ ] Production security and browser-level regression review

### Phase 4 — Expand the intelligence network
- [ ] Repeatable onboarding for additional California jurisdictions
- [ ] Statewide coverage
- [ ] Evidence-backed company/project relationship graph
- [ ] Supplier demand intelligence
- [ ] Development trend/forecasting research with clear uncertainty
- [ ] API and MCP integrations
- [ ] Nationwide expansion only after repeatability, quality, and unit economics are proven

## 10. Non-Negotiable Product Integrity Rules

- Public-source facts, extracted facts, and AI inferences must be visibly distinguishable.
- Every consequential fact must be traceable to a source and preferably a document excerpt.
- Preserve original source documents or stable hashes and retrieval timestamps where permitted.
- Never fabricate leads, companies, contact details, project values, bid dates, status, or source links.
- Treat confidence as a heuristic unless it has been calibrated and validated against labeled data.
- Do not turn inferred trade demand into a claim that a trade is formally solicited.
- Show conflicts, missing data, stale sources, and crawl failures honestly.
- Respect source terms, access controls, privacy, retention, and applicable laws.
- Require human verification before consequential outreach or business decisions.
- Do not imply legal, financial, permitting, or procurement advice.

## 11. Development Guardrails — How We Stay on Track

These rules govern future product and engineering work:

1. **Preserve before changing.** Inspect the current repository and working branch before modifying code. Do not rebuild from scratch or discard existing working components.
2. **One validated capability at a time.** Choose the smallest end-to-end improvement that advances Phase 1. Avoid speculative feature piles.
3. **Evidence over claims.** Report exact files changed, tests run, outcomes, and anything not verified. Never claim a feature, crawl, deployment, or integration works without evidence.
4. **No premature scale.** Keep the pilot focused on Humboldt County and one contractor segment until the Phase 1 exit gate passes.
5. **Keep scope honest.** The roadmap is a direction, not a promise that features already exist. Update status only after implementation and validation.
6. **Reuse existing infrastructure.** Prefer the existing Python/FastAPI, SQLite, extraction, source-manifest, CLI, Docker, and test foundations where they remain fit for purpose. Add dependencies or services only for a demonstrated need.
7. **Protect production and user data.** Keep secrets out of Git, preserve backups, maintain tenant boundaries, and do not deploy unapproved changes.
8. **Separate product strategy from release readiness.** A compelling vision does not mean the current application is production-ready. Continue to honor `PRODUCTION_READINESS.md` and its release blockers.
9. **Keep documentation synchronized.** When scope, implementation, or release status changes, update this document and the relevant technical docs. Mark proposed, in-progress, implemented, and verified capabilities distinctly.
10. **When uncertain, stop and inspect.** Do not guess at architecture, data quality, source permissions, or customer needs.

## 12. Immediate Next Work

The next work should be a repository-grounded Phase 1 assessment, not a broad redesign:

1. Inspect the existing Humboldt source manifest, source adapters/extractors, data model, opportunity schema, API, dashboard, and tests.
2. Map current capabilities against Phase 1 requirements in a concise gap table.
3. Identify the smallest high-value improvement and its acceptance tests.
4. Implement and validate that one improvement before selecting the next.

**Decision rule:** If a proposed feature does not improve early discovery, evidence quality, contractor relevance, or pilot learning, defer it.

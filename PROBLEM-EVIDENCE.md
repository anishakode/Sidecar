# Problem evidence: phone hold, IVR menus, and forced phone access

Research date: 2026-12-17  
Scope: consumer/business problems with hold music, IVR/phone menus, long waits, and phone-only workflows.  
Product (locked after this research): **Sidecar** — consumer phone helper for Track 1. This file remains problem validation only; it is not a product pitch.

## Core problem (evidence-backed)

People still must use the phone for high-stakes tasks (benefits, banking, healthcare, utilities). On that channel they face:

1. Long / uncertain waits and hold music  
2. Confusing IVR / interactive menus  
3. Hard-to-reach humans despite automation  
4. Uneven burden on older adults, people with disabilities, LEP speakers, and people who cannot spare long waits  

Strongest evidence is for **waits, abandonment, access barriers, and human preference**. Weakest evidence is for **hold music as a measured causal factor**, **telephobia prevalence in general populations**, and **exact lost-worker-hour totals**.

---

## A. Wait times and abandonment (strong)

| Finding | Figure | Source quality | Link |
|---|---|---|---|
| UK mobile: avg wait ~1m52s; 6% abandoned before adviser | 2024 | Regulator (Ofcom) | [Comparing customer service 2025](https://www.ofcom.org.uk/siteassets/resources/documents/phones-telecoms-and-internet/comparing-service-quality/2025/comparing-customer-service-report-2025.pdf) |
| UK broadband/landline: avg wait ~2m01s | 2024 | Regulator | same |
| MA unemployment (DUA): of 735,750 calls, 52% took ≥30 min; 24% >60 min; monthly abandonment 5–30% | 2024–2025 | State audit | [Mass.gov DUA Finding 1](https://www.mass.gov/info-details/department-of-unemployment-assistance-finding-1) |
| VA clinical contact centers: scheduling abandonment ~11%; pharmacy ~6%; local queues ~10% vs 5% standard | FY2024 | VA OIG | [VAOIG-25-00228-214](https://www.vaoig.gov/sites/default/files/reports/2025-11/vaoig-25-00228-214_final.pdf) |
| IRS answered only 49% of ~98.9M calls in FY2024 | FY2020–24 | Taxpayer Advocate | [ARC24 telephone service](https://www.taxpayeradvocate.irs.gov/wp-content/uploads/2024/12/ARC24_RR_Research_2.pdf) |
| 988 Lifeline: ~44% abandoned before local routing; IVR/music change improved routing +1.0pp | ~1.8M calls / 4 months | GSA OES | [OES 988 abandonment](https://oes.gsa.gov/results/decreasing-abandonment-of-calls-to-988/) |
| Companies claimed ~58s avg hold; consumers rarely reported that; 46.4% said holds unacceptable | North America survey | Vendor-sponsored (Metrigy/RingCentral) | [Wait times report](https://assets.ringcentral.com/us/report/wait-times-and-customer-service.pdf) |
| ContactBabel UK: mean abandonment ~8.4%, median ~6.0% (n=225 centers) | 2024 | Industry survey (secondary summary) | cited via [Ainora summary](https://ainora.lt/blog/customer-hold-time-statistics-abandonment-2026) |
| Nextiva: 54% hang up within 8 min; 31% wait ≤5 min; 75% prefer callback | n=400, Nov 2025 | Vendor survey | [Nextiva patience study](https://www.nextiva.com/blog/customer-patience-data-study.html) |
| Genesys guidance: keep abandon ~4–8% | Industry blog | Vendor | [Genesys abandon rate](https://www.genesys.com/blog/post/determining-your-acceptable-abandon-rate) |

**Inference (labeled):** Abandonment is not a niche edge case; it is a measured operational failure mode across telecom, government benefits, healthcare access, and crisis lines.

---

## B. Human preference vs automation (strong–medium)

| Finding | Figure | Caveat | Link |
|---|---|---|---|
| Prefer companies not use AI for customer service | 64% (Gartner, n=5,728) | AI ≠ IVR; still shows fear of losing humans | [Gartner PR](https://www.gartner.com/en/newsroom/press-releases/2024-07-09-gartner-survey-finds-64-percent-of-customers-would-prefer-that-companies-didnt-use-ai-for-customer-service) |
| Would consider switching if company uses AI CS | 53% (Gartner) | same | same |
| Live call preferred as quickest/easiest: Gen Z 71% vs age 59+ **94%** | McKinsey n=3,500 | Geography lightly disclosed | [McKinsey contact center](https://www.mckinsey.com/capabilities/operations/our-insights/the-contact-center-crossroads-finding-the-right-mix-of-humans-and-ai) |
| Prefer talking to a real human | 75% (Five9/TEAM LEWIS, US+UK n=4,000) | Vendor-sponsored | [Five9 release](https://www.five9.com/news/news-releases/new-five9-study-finds-75-consumers-prefer-talking-human-customer-service) |
| Frustrated by chatbots / distrust AI CS bots | 56% / 48% (Five9) | Vendor-sponsored | same |
| Prefer scheduled callback over hold | 75% (Nextiva) | Vendor survey, small n | [Nextiva](https://www.nextiva.com/blog/customer-patience-data-study.html) |

---

## C. Regulatory / government recognition (strong)

1. **CFPB** explicitly solicited stories about long wait times, chatbots/automated responses, and barriers to human help at banks/credit unions (2022 RFI).  
   - [CFPB blog (archived)](https://www.consumerfinance.gov/archive/blog/long-hold-times-or-excellent-care-tell-us-about-the-customer-service-at-your-bank-or-credit-union/)  
   - [Federal Register RFI](https://www.federalregister.gov/documents/2022/06/21/2022-13207/request-for-information-regarding-relationship-banking-and-customer-service)

2. **CFPB Consumer Response Annual Report (2024 data)** notes consumers complained about extended hold times reaching credit-card customer service by phone.  
   - [PDF](https://files.consumerfinance.gov/f/documents/cfpb_cr-annual-report_2025-05.pdf)

3. **CFPB v. Comerica (Direct Express)** — federal benefits cardholders (seniors, veterans, people with disabilities) allegedly faced waits as long as ~2.5 hours; many hang up; June 2019 alone: 274 complaints about inability to reach a vendor.  
   - [Amended complaint PDF](https://files.consumerfinance.gov/f/documents/cfpb_comerica-amended-complaint_2025-03.pdf)

4. **FCC 47 CFR Part 7** — interactive menu / voicemail services must be accessible to people with disabilities if readily achievable (operable without vision, hearing, fine motor control, time-dependent controls, etc.).  
   - [eCFR Part 7](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-7)

5. **UK GOV accessibility guidance** — telephone is not accessible for all disabled people; lists BSL, video relay, SMS, web chat as alternatives.  
   - [Accessible communication formats](https://www.gov.uk/government/publications/inclusive-communication/accessible-communication-formats)

6. **VA OIG** — VHA standard: ≤5% abandonment; scheduling missed it badly (~11%); after-hours pharmacy at two centers: ~55,900 unanswered; local queues abandoned ~222k of 2.3M calls (~10%).  
   - [VAOIG report](https://www.vaoig.gov/sites/default/files/reports/2025-11/vaoig-25-00228-214_final.pdf)

---

## D. Who is harmed most (medium–strong)

| Audience | Evidence | Link |
|---|---|---|
| Older adults | 94% of 59+ prefer live calls (McKinsey); Social Security phone access still critical for many applicants (CBPP) | [McKinsey](https://www.mckinsey.com/capabilities/operations/our-insights/the-contact-center-crossroads-finding-the-right-mix-of-humans-and-ai), [CBPP SSA phone](https://www.cbpp.org/research/social-security/abruptly-eliminating-social-security-phone-services-threatens-access-to) |
| People with disabilities | Phone not universally accessible (UK GOV); FCC Part 7 exists because interactive menus exclude | [UK GOV](https://www.gov.uk/government/publications/inclusive-communication/accessible-communication-formats), [47 CFR Part 7](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-7) |
| Limited English proficiency | Scoping review: communication-failure adverse events 52.4% LEP vs 35.9% English-proficient (healthcare) | [PMC10855368](https://pmc.ncbi.nlm.nih.gov/articles/PMC10855368/) |
| Busy workers / caregivers | Multi-hour waits (MA DUA; Comerica allegations) impose opportunity cost | [Mass DUA](https://www.mass.gov/info-details/department-of-unemployment-assistance-finding-1) |
| Phone-anxious / telephobia | Academic: telephobia ~42% mild–severe in one medical-student sample (India); telephone anxiety studied as communication apprehension | [PMC11213418](https://pmc.ncbi.nlm.nih.gov/articles/PMC11213418/), ResearchGate telephone anxiety paper |
| Older adults + IVR UX | Peer-reviewed work on improving older adults’ IVR experience (Miller et al., 2011) | PMID 21631386 |

**Note:** Telephobia evidence is real but **not** a large general-population US prevalence study. Do not overclaim.

---

## E. Why phone still matters (why the problem isn’t “just use an app”)

- High-stakes authentication, benefits, healthcare triage still run on voice ([VA Health Connect](https://www.vaoig.gov/sites/default/files/reports/2025-11/vaoig-25-00228-214_final.pdf), [IRS phone volumes](https://www.taxpayeradvocate.irs.gov/wp-content/uploads/2024/12/ARC24_RR_Research_2.pdf)).  
- Older users and digitally excluded users rely on phone ([McKinsey](https://www.mckinsey.com/capabilities/operations/our-insights/the-contact-center-crossroads-finding-the-right-mix-of-humans-and-ai), [CBPP](https://www.cbpp.org/research/social-security/abruptly-eliminating-social-security-phone-services-threatens-access-to)).  
- Crisis / urgent care needs synchronous voice ([988 OES](https://oes.gsa.gov/results/decreasing-abandonment-of-calls-to-988/), [Griffith et al. VHA](https://pmc.ncbi.nlm.nih.gov/articles/PMC8177735/)).  
- Removing phone without alternatives creates travel/access burdens ([CBPP](https://www.cbpp.org/research/social-security/abruptly-eliminating-social-security-phone-services-threatens-access-to)).

---

## F. Weak / marketing claims — do not lean on these alone

- “$856B cost of bad CX” style aggregates (modeled, not IVR-specific).  
- “83% avoid company after bad IVR” style blog claims without primary methods.  
- Hold-music genre myths as universal retention levers (except specific 988 IVR experiment).  
- Vendor blogs equating all AI with all IVR pain.  
- Exact “lost work hours from hold” — not found as a clean primary statistic in this pass.

---

## G. Problem statement candidates (for later product work)

Use only after locking a track/concept:

1. **Access bottleneck:** High-stakes services still require phone, but waits/IVR make access unreliable (gov + healthcare evidence).  
2. **Human-access gap:** Automation is rising while people—especially older adults—still want humans (Gartner/McKinsey/Five9).  
3. **Equity gap:** Phone menus and long holds disproportionately exclude disabled, LEP, and time-poor callers (FCC Part 7, UK accessibility, LEP review, DUA waits).  
4. **Trust gap:** Bad phone experience drives channel-hopping, abandonment, and churn risk (Nextiva; Gartner switching).

---

## H. Evidence gaps still open

1. Clean CFPB complaint narrative sample (API search polluted by company name “HoldCo”).  
2. Independent large US consumer survey focused specifically on IVR menu frustration (not vendor).  
3. Quantified phone anxiety / telephobia in general adult US population.  
4. Measured productivity loss from hold time.  
5. Sector comparison: utilities vs banks vs healthcare vs government with same methodology.

---

## Source index (primary-first)

### Government / regulator
- Ofcom Comparing customer service 2025  
- Massachusetts DUA audit Finding 1  
- VA OIG Clinical Contact Centers (Oct 2025)  
- IRS Taxpayer Advocate ARC24 telephone research  
- GSA OES 988 abandonment evaluation  
- CFPB RFI + blog on bank customer service holds  
- CFPB Consumer Response Annual Report 2025  
- CFPB Comerica amended complaint  
- 47 CFR Part 7 (interactive menus accessibility)  
- UK GOV accessible communication formats  

### Academic / peer-reviewed
- Griffith et al., JGIM / PMC8177735 (VHA call center → perceived access)  
- LEP healthcare scoping review PMC10855368  
- Telephobia medical students PMC11213418  
- Miller et al. older adults + IVR (PMID 21631386)  

### Surveys (use with sponsor caveat)
- Gartner AI CS preference (2024)  
- McKinsey contact center crossroads  
- Five9/TEAM LEWIS human preference  
- Nextiva Customer Patience Benchmark  
- Metrigy/RingCentral wait times  

Saved for hackathon problem validation. Not a product brief.

---

## I. FINAL HARD AUDIT (2026-12-17 evening pass)

### Verdict
Problem is **validated**. Research is now **strong enough to stop** for hackathon problem-definition. It is **not** literally complete (nothing ever is). New pass found material that **changes uniqueness claims**, not the existence of the pain.

### Newly confirmed / added this pass

| Finding | Quality | Implication |
|---|---|---|
| **Consumer Reports (n=1,016, 2015):** highly annoyed — can’t get live person **75%**, long hold **66%**, many phone-menu steps **66%**, poor voice recognition **61%**; **57%** hung up without resolution | Independent consumer survey (older) | Best non-vendor US “IVR/menu hate” table we had been missing |
| **ASU/CCMC National Customer Rage (2023, n=1,000):** **74%** had a product/service problem; **56%** said it wasted time (**avg 1–2 days**); **43%** money loss (avg **$1,261**); phone **no longer** primary complaint channel (**digital 50%**) | University-affiliated survey | Pain is huge; nuance: consumers often complain digitally even when problem started on phone |
| **TRAI Telecom Consumers Complaint Redressal (Fourth Amendment) Regulations, 2026** (notified **2 Nov 2026**): complaint centres **round the clock**; may use humans / automated / **AI agents**; humans required **≥16 hours daily** | Primary Indian regulation PDF | India explicitly regulating AI in phone complaint handling — problem is policy-live here |
| **Ofcom 2025 PDF** (primary scrape): abandonment still varies widely; mobile ~**6%** abandoned in summarized provider data | Regulator primary | Confirms earlier secondary cite |
| **Sierra AI** (Aug 2026): commercial agents navigate “janky IVRs” (DTMF, silence, person-detection); claims pass rate **57%→85%** with IVR nav | Vendor product blog | **Critical:** outbound IVR-navigation is an **existing B2B product category**, not a virgin idea |
| **Retell AI** markets “IVR Navigation” as a platform feature | Vendor | Same category exists |

### What this means for “unique + real pain”
- **Real pain:** still yes (CR + Ofcom + VA + IRS + TRAI + Comerica).  
- **Unique in the world:** **no** if you claim “first AI to navigate IVRs.” Sierra/Retell already sell that to businesses.  
- **Unique enough for Twilio hackathon crowd:** **still plausible**, if angled as **consumer-facing relief** + Twilio Conversation Relay craft + bulletproof demo — most hackathon teams will still ship inbound FAQ bots.  
- Do **not** pitch as “nobody does this.” Pitch as “phone hell is proven; most Twilio entries won’t attack it this way.”

### Gaps that remain after final pass
1. Clean CFPB public *narratives* about hold (API polluted) — still incomplete  
2. Fresh Consumer Reports / Pew **2024–2026** IVR-specific survey — CR table is strong but **2015**  
3. US general-population telephobia prevalence — still thin  
4. Non-vendor causal study of **hold music** alone — still weak  
5. Firecrawl deep-agent job was still running at write time; manual primary scrapes above are the authority for this audit  

### Hard stop recommendation
**Stop expanding problem research.** Move to concept differentiation vs Sierra-class B2B IVR nav, then build.

### Updated must-cite pack for Devpost “Inspiration”
1. Consumer Reports top irritants (live person / hold / menus)  
2. Ofcom Comparing customer service 2025  
3. VA OIG or IRS TAS (public-sector abandonment)  
4. CFPB Comerica / CFPB hold RFI  
5. TRAI Fourth Amendment 2026 (if India angle)  
6. ASU Customer Rage (time wasted) — with caveat it’s complaint-handling broadly, not IVR-only  
7. Honestly acknowledge Sierra-class IVR nav exists; your wedge is consumer + Twilio Voice AI demo reliability

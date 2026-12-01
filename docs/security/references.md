# References: Verified Framework and Regulation Links

Each link was opened on **2026-11-04 (America/Chicago)** and returned the expected page. Some hhs.gov and cisa.gov pages block automated clients, so they were confirmed by fetching the page content instead. Citations in these documents point **only** to these sources. Anything labeled "recommended" or "DRAFT standard" is RGH's own proposal, not a legal requirement.

## Healthcare-specific (HHS / 405(d))
| Source | URL | Used for |
|---|---|---|
| HHS 405(d) Program: HICP 2023 Edition, main document (*Health Industry Cybersecurity Practices: Managing Threats and Protecting Patients*) | https://405d.hhs.gov/Documents/HICP-Main-508.pdf | Five threats (social engineering, ransomware, loss/theft, insider, attacks on medical devices); zero-trust and defense-in-depth sections |
| 405(d) Cornerstone publications (HICP + Technical Volumes 1 and 2) | https://405d.hhs.gov/cornerstone | Technical practices for medium/large organizations |
| HHS Cyber Gateway: HPH Cybersecurity Performance Goals (voluntary) | https://hhscyber.hhs.gov/cybersecurity-performance-goals.html | MFA, encryption, revoking credentials for departing workforce, incident planning |

## HIPAA (45 CFR Part 164) — binding for covered entities and business associates handling ePHI
| Source | URL | Used for |
|---|---|---|
| 45 CFR 164.308 Administrative safeguards | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C/section-164.308 | Risk analysis (a)(1); workforce security and termination (a)(3); information access management (a)(4); incident procedures (a)(6); contingency plan (a)(7); evaluation (a)(8) |
| 45 CFR 164.310 Physical safeguards | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C/section-164.310 | Facility access controls (CCTV/physical security context) |
| 45 CFR 164.312 Technical safeguards | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C/section-164.312 | (a) access control: unique user ID and emergency access procedure (required), automatic logoff and encryption (addressable); (b) audit controls; (c) integrity; (d) person or entity authentication; (e) transmission security |
| 45 CFR 164.316 Policies, procedures, and documentation | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C/section-164.316 | Keep documentation 6 years; review periodically |
| 45 CFR Part 164 Subpart D: Breach Notification (164.400–414) | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-D | Breach definition and risk assessment (164.402), individuals (164.404), media (164.406), Secretary (164.408), business associates (164.410), law-enforcement delay (164.412), burden of proof (164.414) |
| 45 CFR 164.402 Definitions | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-D/section-164.402 | "Breach", four-factor risk assessment, exceptions |
| 45 CFR 164.404 Notification to individuals | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-D/section-164.404 | 60-day outer limit; when a breach counts as discovered |
| 45 CFR 164.530 Administrative requirements (Privacy Rule) | https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-E/section-164.530 | Sanctions, mitigation, documentation retention |
| HHS: Breach Notification Rule overview | https://www.hhs.gov/hipaa/for-professionals/breach-notification/index.html | Plain-language summary of notice timing, the 500-person thresholds, substitute notice, burden of proof |
| HHS OCR breach reporting portal | https://ocrportal.hhs.gov/ocr/breach/ | Submitting breach reports to the Secretary |
| HHS: HIPAA Security Rule overview | https://www.hhs.gov/hipaa/for-professionals/security/index.html | Background (also cited in `modules/README.md`) |
| **Proposed** HIPAA Security Rule NPRM, 90 FR 898 (6 Jan 2025) — **not final** | https://www.federalregister.gov/documents/2025/01/06/2024-30983/hipaa-security-rule-to-strengthen-the-cybersecurity-of-electronic-protected-health-information | Watch item only |
| Regulatory agenda entry RIN 0945-AA22 (Long-Term Actions; final action listed 07/2027) | https://www.reginfo.gov/public/do/eAgendaViewRule?RIN=0945-AA22&pubId=202510 | Rulemaking status |

## NIST
| Source | URL | Used for |
|---|---|---|
| NIST Cybersecurity Framework (CSF) 2.0 hub | https://www.nist.gov/cyberframework | Govern / Identify / Protect / Detect / Respond / Recover structure |
| NIST CSWP 29: The NIST Cybersecurity Framework 2.0 (PDF) | https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf | Framework text |
| SP 800-207 Zero Trust Architecture | https://csrc.nist.gov/pubs/sp/800/207/final | Zero-trust principles, policy enforcement points |
| SP 800-66 Rev. 2 Implementing the HIPAA Security Rule | https://csrc.nist.gov/pubs/sp/800/66/r2/final | Mapping HIPAA safeguards to practice |
| SP 800-63B-4 Digital Identity: Authentication | https://csrc.nist.gov/pubs/sp/800/63/b/4/final | MFA, phishing resistance, passwords |
| SP 800-52 Rev. 2 TLS guidelines | https://csrc.nist.gov/pubs/sp/800/52/r2/final | TLS versions and cipher configuration |
| SP 800-61 Rev. 3 Incident Response Recommendations | https://csrc.nist.gov/pubs/sp/800/61/r3/final | Incident response (SOP-05) |
| SP 800-92 Guide to Computer Security Log Management | https://csrc.nist.gov/pubs/sp/800/92/final | Logging and SIEM |
| SP 800-34 Rev. 1 Contingency Planning Guide | https://csrc.nist.gov/pubs/sp/800/34/r1/upd1/final | Downtime and business continuity (SOP-07) |
| SP 800-53 Rev. 5 Security and Privacy Controls | https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final | CM-3/CM-4 change control (SOP-08), AC-2 account management (SOP-04) |

## CISA
| Source | URL | Used for |
|---|---|---|
| CISA Healthcare and Public Health Sector page | https://www.cisa.gov/topics/critical-infrastructure-security-and-resilience/critical-infrastructure-sectors/healthcare-and-public-health-sector | Sector context; HHS as the Sector Risk Management Agency |
| CISA/FBI/NSA/MS-ISAC #StopRansomware Guide | https://www.cisa.gov/stopransomware/ransomware-guide | Offline encrypted backups, segmentation, MFA on VPN, SMB/RDP blocking, log retention, response checklist |
| CISA Zero Trust Maturity Model v2.0 | https://www.cisa.gov/zero-trust-maturity-model | Maturity roadmap (five pillars) |

## Other
| Source | URL | Used for |
|---|---|---|
| FDA: Cybersecurity (medical devices) | https://www.fda.gov/medical-devices/digital-health-center-excellence/cybersecurity | Medical device cybersecurity context |
| 42 CFR 482.15 (CMS Conditions of Participation: Emergency preparedness, hospitals) | https://www.ecfr.gov/current/title-42/chapter-IV/subchapter-G/part-482/subpart-B/section-482.15 | Emergency plan, communication plan, training and testing (SOP-01, SOP-07) |
| OWASP Application Security Verification Standard | https://owasp.org/www-project-application-security-verification-standard/ | App-layer verification checklist |
| FBI Internet Crime Complaint Center (IC3) | https://www.ic3.gov/ | Reporting cybercrime (SOP-05) |

State breach-notification and video/audio-recording laws differ by state. RGH legal counsel must confirm which apply (`[PLACEHOLDER: state]`). No state law is cited here.

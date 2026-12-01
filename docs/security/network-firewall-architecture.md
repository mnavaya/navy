# RGH Network & Firewall Architecture (Zero-Trust Segmentation)

> **Status: DRAFT for organizational review — not approved for implementation.**
> Version 0.1 · Prepared 2026-11-04 · Document owner: `[PLACEHOLDER: CISO / IT Security Lead name]` · Approver: `[PLACEHOLDER: CIO name]` · Next review: `[PLACEHOLDER: date]`
>
> Morut is a **synthetic 350-bed hospital**. The Morut Ops Console currently runs on **synthetic, de-identified data**. This architecture is written so the same design holds if the platform is ever connected to real systems that hold electronic protected health information (ePHI). VLAN IDs, subnets, product names, and port lists are **illustrative**. Network engineering must confirm them against real vendor documentation before building anything.

Companion documents: [firewall-ruleset.md](firewall-ruleset.md) (default-deny rules table) · [app-security-controls.md](app-security-controls.md) (Ops Console hardening and gaps found in the code) · [references.md](references.md) (verified framework links).

---

## 1. Design principles

| Principle | What it means at RGH | Framework anchor |
|---|---|---|
| Assume breach / zero trust | No zone is trusted because of where it sits on the network. Every flow is authenticated, authorized, and logged at a policy enforcement point (PEP). | NIST SP 800-207; CISA Zero Trust Maturity Model v2.0; HICP 2023 ("The Zero Trust Strategy" section) |
| Default deny | Inter-zone traffic is denied unless it matches an explicit allow rule that has a documented business owner and purpose. | CISA #StopRansomware Guide (segmentation, CPG 2.F); HPH CPGs |
| Least privilege | Users, services, and devices reach only the destinations and ports they need. App roles follow `scripts/access_control.py` + `modules/permissions_ext.py`. | HIPAA 45 CFR 164.308(a)(4), 164.312(a)(1) |
| Strong identity | SSO with phishing-resistant MFA for all remote and privileged access. | HPH CPG "Multifactor Authentication"; CISA #StopRansomware (CPG 2.H); NIST SP 800-63B-4 |
| Encrypt in transit | TLS 1.2+ (1.3 preferred) on every flow that crosses a zone boundary. | HIPAA 164.312(e)(1) (transmission security, addressable); NIST SP 800-52 Rev. 2 |
| Log everything that matters | Firewall, proxy/WAF, IdP, app audit log, and VPN/ZTNA logs go to the SIEM. | HIPAA 164.312(b) (audit controls); NIST SP 800-92 |
| Recoverable | Offline/immutable, encrypted, tested backups. Clinical operations can continue on downtime procedures. | HIPAA 164.308(a)(7) (contingency plan); CISA #StopRansomware (CPG 2.R) |
| Patient safety first | Medical device and life-safety traffic is never blocked by a change until clinical engineering has signed off. | HICP threat: "Attacks Against Network Connected Medical Devices"; FDA medical device cybersecurity |

NIST CSF 2.0 mapping: **Govern** (policy, roles, review cycles: §10), **Identify** (asset/zone inventory: §2), **Protect** (segmentation, identity, TLS, WAF: §3–6), **Detect** (SIEM: §7), **Respond** (SOP-05), **Recover** (backups: §8, SOP-07).

## 2. Security zones / VLANs

The VLAN IDs and CIDRs below are **placeholders** that show the intended structure. Real allocation goes in the IPAM (`[PLACEHOLDER: IPAM system]`).

| Zone | Example VLAN / CIDR | What lives here | Trust level | Internet egress |
|---|---|---|---|---|
| **Z1 Clinical / EHR** | VLAN 110 · 10.10.0.0/16 | EHR application and DB servers, clinical workstations, interface engine (HL7/FHIR), PACS | High-value, restricted | None direct; vendor updates via proxy allow-list only |
| **Z2 Medical IoT / Biomed** | VLAN 120–129 (micro-segmented by device class) · 10.20.0.0/16 | Infusion pumps, patient monitors, imaging modalities, lab analyzers, device gateways | Untrusted endpoints (often unpatchable) | **None.** Vendor remote support only through a brokered, time-boxed ZTNA session |
| **Z3 Physical security / CCTV** | VLAN 130 · 10.30.0.0/16 | IP cameras, VMS recorders (Genetec/Milestone class), panic-button controllers, badge/door controllers | Untrusted endpoints | None (VMS vendor updates via proxy) |
| **Z4 Building systems (OT)** | VLAN 140 · 10.40.0.0/16 | BMS/HVAC, elevators, power/generator monitoring, nurse-call head-end, energy meters | Untrusted OT | None |
| **Z5 Staff corporate** | VLAN 150 · 10.50.0.0/16 | Staff laptops/desktops (finance, admin, ops managers), email, office apps | Medium (managed endpoints with EDR) | Via secure web gateway / DNS filtering |
| **Z6 Guest Wi-Fi** | VLAN 160 · 172.16.0.0/16 (client isolation on) | Patients, visitors, personal devices | Untrusted | Internet only, rate-limited, content-filtered |
| **Z7 App DMZ** | VLAN 170 · 10.70.0.0/24 (front) + 10.71.0.0/24 (app) | **Reverse proxy / WAF** (front), **Morut Ops Console** (FastAPI, uvicorn `:8501`, internal only), report/brief generation jobs | Restricted; published service | Outbound only to IdP and update mirrors through proxy |
| **Z8 Management / Security tooling** | VLAN 180 · 10.80.0.0/24 (out-of-band where possible) | PAM/jump hosts, network device management, hypervisor management, SIEM collectors, backup servers, IdP connectors, NTP/DNS | Highest privilege | Vendor updates via proxy only |
| **Z9 Backup vault (isolated)** | VLAN 190 / separate fabric · 10.90.0.0/24 | Immutable/offline backup targets | Isolated, one-way where possible | None |
| **Z0 Internet / External** | — | Remote users, vendors, IdP SaaS, regulators' portals | Untrusted | — |

Zone rules of thumb:
- **Z2/Z3/Z4 never talk to each other or to Z5/Z6.** They reach only their own management servers.
- **Z6 Guest** reaches the internet and nothing else. It is isolated from every internal zone, including the Ops Console. Staff use ZTNA from personal devices, never guest Wi-Fi bridging.
- **The Ops Console in Z7** is reached by users **only through the reverse proxy/WAF on 443**. Port 8501 is never exposed outside the app subnet.
- **Z8 Management** starts administrative sessions *into* other zones. Other zones cannot start sessions into Z8, except log shipping to SIEM collectors and backup agents to backup servers on fixed ports.

## 3. Architecture diagram

```mermaid
flowchart LR
  subgraph EXT["Z0 Internet / External"]
    RU["Remote staff\n(managed device)"]
    VEND["Vendor support"]
    IDP["IdP / SSO + MFA\n(SAML/OIDC)"]
    INET["Public Internet"]
  end

  subgraph EDGE["Perimeter"]
    NGFW["Perimeter NGFW\n(default deny)"]
    ZTNA["ZTNA / VPN gateway\n(MFA + device posture)"]
  end

  subgraph Z7["Z7 App DMZ"]
    WAF["Reverse proxy + WAF\nTLS 1.2+/HSTS :443"]
    APP["Morut Ops Console\nFastAPI/uvicorn :8501\n(bind 127.0.0.1 or app subnet)"]
  end

  subgraph CORE["Internal segmentation firewall (east-west PEP)"]
    ISFW["Internal NGFW / microsegmentation"]
  end

  subgraph Z1["Z1 Clinical / EHR"]
    EHR["EHR + interface engine\n(HL7 / FHIR)"]
  end
  subgraph Z2["Z2 Medical IoT / Biomed"]
    MED["Pumps, monitors,\nmodalities, analyzers"]
  end
  subgraph Z3["Z3 Physical security"]
    CCTV["Cameras + VMS"]
    PANIC["Panic-button controllers\n+ access control"]
  end
  subgraph Z4["Z4 Building systems (OT)"]
    BMS["BMS / HVAC / power"]
  end
  subgraph Z5["Z5 Staff corporate"]
    STAFF["Staff workstations"]
  end
  subgraph Z6["Z6 Guest Wi-Fi"]
    GUEST["Patient / visitor devices"]
  end
  subgraph Z8["Z8 Management"]
    PAM["PAM / jump hosts"]
    SIEM["SIEM collectors"]
    BKP["Backup servers"]
  end
  subgraph Z9["Z9 Isolated backup vault"]
    VAULT["Immutable / offline copies"]
  end

  RU -->|"TLS"| ZTNA
  VEND -->|"brokered, time-boxed"| ZTNA
  ZTNA -->|"SSO/MFA check"| IDP
  ZTNA -->|"per-app access"| ISFW
  NGFW -->|"filtered egress only;\nno inbound to app"| INET
  WAF -->|"HTTP to :8501 (app subnet only)"| APP
  WAF -.->|"OIDC/SAML"| IDP
  STAFF -->|"HTTPS 443"| ISFW --> WAF
  ISFW --> EHR
  GUEST -->|"internet only"| NGFW
  PAM -->|"SSH/RDP/HTTPS mgmt"| ISFW
  APP -.->|"logs"| SIEM
  WAF -.->|"logs"| SIEM
  ISFW -.->|"logs"| SIEM
  MED -->|"device mgmt servers only"| ISFW
  CCTV -->|"VMS only"| ISFW
  BMS -->|"BMS server only"| ISFW
  BKP -->|"one-way replication"| VAULT
```

*In the DOCX this diagram is rendered as an image. In Markdown it renders where Mermaid is supported, such as GitHub and many IDEs.*

## 4. Reverse proxy, WAF, and HTTPS/TLS for the Ops Console

The console (`ui/run.sh`) starts uvicorn on `HOST=0.0.0.0`, `PORT=8501`, with `--proxy-headers`. The session cookie is set with `https_only=False` (`ui/app/main.py`). That is fine on a developer laptop but must change before any shared deployment (see [app-security-controls.md](app-security-controls.md)).

Target configuration:

1. **Publish only through a reverse proxy/WAF in Z7-front on TCP 443.** Redirect HTTP/80 to 443, or drop it.
2. **Bind uvicorn to loopback or the app subnet only** (`HOST=127.0.0.1` if the proxy is on the same host). Restrict `--forwarded-allow-ips` to the proxy address so `X-Forwarded-*` headers from anywhere else are ignored.
3. **TLS**: TLS 1.2 minimum, TLS 1.3 preferred. Use cipher suites per NIST SP 800-52 Rev. 2. Certificates come from the organizational CA or a public CA, with automated renewal and an expiry alert at `[PLACEHOLDER: 30]` days.
4. **Headers set at the proxy**: `Strict-Transport-Security` (HSTS), `Content-Security-Policy` (the UI uses HTMX + Plotly, so test the CSP before enforcing it), `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `frame-ancestors 'none'`.
5. **App setting**: set `https_only=True` on the session cookie once TLS terminates at the proxy. Set a stable `MORUT_UI_SECRET` (alias `RGH_UI_SECRET`) from a secret manager. Without it, a random key is generated at each start, which logs everyone out on restart.
6. **WAF policy**: OWASP core rule set in detection mode first, then blocking. Rate-limit `POST /login` (the app has no lockout or throttling of its own). Limit request body size. Block paths outside the app's route list. Allow `/healthz` only from monitoring sources.
7. **Authentication front door**: put the console behind SSO (OIDC/SAML) with MFA at the proxy or ZTNA layer (§5). Keep app-level role checks (`audit.guarded` / `require_perm`) as the authorization layer. The proxy authenticates; the app still authorizes.
8. **Logging**: proxy access logs and WAF events go to the SIEM. Include the user identity header once SSO is in front.

Use the OWASP ASVS as the verification checklist for the app layer.

## 5. Identity: SSO, MFA, and remote access (VPN / ZTNA)

| Control | Requirement (DRAFT) | Notes |
|---|---|---|
| SSO | All workforce access to the Ops Console goes through the organizational IdP (`[PLACEHOLDER: IdP product]`). Local app accounts (`users.json`) are kept only for break-glass and demos. | The app has no native SSO/MFA yet. Front it with an authenticating proxy or ZTNA, or add OIDC to the app (change request, SOP-08). |
| MFA | Phishing-resistant MFA (FIDO2/WebAuthn or PKI/smart card) for: remote access, all privileged roles (`admin`, `security`, `cfo`, `finance_approver`, `ops_manager`), email, and VPN. | HPH CPG MFA goal; CISA #StopRansomware CPG 2.H; NIST SP 800-63B-4 |
| Remote access | ZTNA (per-application access with device posture) preferred over full-tunnel VPN. If VPN is used: MFA on every connection, no split-tunnel to clinical zones, idle timeout `[PLACEHOLDER]`. | CISA #StopRansomware: "Implement MFA on all VPN connections" |
| Vendor access | Brokered sessions only, approved per session through a ticket, time-boxed, recorded by PAM, no standing accounts. | HICP; CISA #StopRansomware (third parties/MSPs) |
| Privileged access | Separate admin accounts. Admin sessions only from PAM jump hosts in Z8. No admin access from Z5/Z6. | CISA #StopRansomware CPG 2.E |
| Break-glass | Two sealed emergency accounts, stored in a vault, every use alerts the SIEM, reviewed within `[PLACEHOLDER: 1 business day]`. | HIPAA 164.312(a)(2)(i)/(ii): unique user ID and emergency access procedure are *required* implementation specifications |
| Session lifetime | The app session `max_age` is 8 hours. Align IdP session and idle timeout to the organizational policy `[PLACEHOLDER]`. | HIPAA 164.312(a)(2)(iii): automatic logoff is *addressable* |

## 6. Medical IoT, CCTV, and building systems (Z2–Z4)

- **Inventory first.** Each device needs an owner, location, zone, vendor, OS/firmware, patch method, and the vendor's MDS2 form where available. Unknown devices go to a quarantine VLAN.
- **Micro-segment Z2 by device class** (e.g., infusion pumps ↔ pump server only). Use NAC/802.1X or MAC-auth with profiling where the device supports it.
- **No internet from Z2/Z3/Z4.** Vendor cloud dependencies are allow-listed by FQDN through the proxy, with a documented business owner.
- **CCTV/panic buttons (Z3):** cameras talk only to VMS recorders. The Ops Console security module has a **stub** VMS adapter (`modules/security.vms_adapter_stub`, `wired: False`) and a **stub** notification adapter (`notify_stub`, SMS/pager/overhead **not wired**). If integration is built later, the console reaches the VMS API only (never cameras directly) through the internal firewall from Z7-app on a single port.
- **Changes in Z2 need clinical engineering approval** (SOP-08) because blocking device traffic can affect patient care.

## 7. Logging, monitoring, and SIEM

| Source | What to collect | Retention (DRAFT) |
|---|---|---|
| Perimeter and internal firewalls | Allow and deny, NAT, threat events | `[PLACEHOLDER: ≥ 1 year hot]`. CISA #StopRansomware suggests at least 1 year for critical systems where possible |
| Reverse proxy / WAF | Access logs, blocked requests, TLS errors | as above |
| IdP / ZTNA / VPN | Sign-ins, MFA failures, impossible travel, device posture failures | as above |
| **Ops Console audit log** (`modules/data/audit_log.jsonl`) | Hash-chained records of every guarded access (allow **and** deny), bed approvals/overrides, procurement actions, security alerts, CCTV views | **6 years** proposed, matching HIPAA documentation retention (45 CFR 164.316(b)(2)) when used as compliance documentation |
| UI approvals log (`ui/data/approvals_log.jsonl`) | High-risk bed approve/override decisions | 6 years (proposed) |
| Security module DB (`modules/data/security.sqlite`: `alert_events`, `camera_access_log`) | Alert lifecycle and camera-view events | `[PLACEHOLDER]` |
| PAM, EDR, backup system | Admin sessions, detections, backup job results | `[PLACEHOLDER]` |

Required detections (initial set):
- `audit.verify()` returns `ok: false` (tampering): **P1 alert**. Run on a schedule and anchor `head_hash` off-host (recommended in `modules/README.md`).
- Repeated `access:*` **denied** events for one user, or many failed `POST /login`.
- Any login with a break-glass account; any `users.manage` action.
- Any new allow rule on a firewall, or a rule with `any` in source, destination, or port.
- Traffic from Z2/Z3/Z4 to the internet or to Z5/Z6.
- Security alerts with `escalated = 1` (not acknowledged within 3 minutes). Escalation is evaluated when the alert board is polled (`check_escalations()` runs inside `list_alerts`), so the board must stay open at the security desk (SOP-01).

Time sync: every zone uses internal NTP sources in Z8 so log timestamps line up. The app writes UTC; reports display America/Chicago.

## 8. Backups and ransomware resilience

| Item | DRAFT standard |
|---|---|
| What is backed up (Ops Console) | `users.json`, `modules/data/*.sqlite` (procurement, security), `modules/data/audit_log.jsonl`, `ui/data/*`, generated briefs/reports, config, plus the code repository. Secrets (`.secrets/`, `MORUT_UI_SECRET` (alias `RGH_UI_SECRET`)) go in a secret manager or vault, **not** in ordinary backups. |
| Rule | 3-2-1-1-0: 3 copies, 2 media, 1 off-site, **1 offline or immutable**, **0** unverified restores |
| Encryption | Backups encrypted at rest. Keys held outside the backup system's admin domain. |
| Isolation | The backup vault (Z9) is not domain-joined, uses separate credentials with MFA, and backup admin accounts are separate from domain admins. |
| Testing | Restore test `[PLACEHOLDER: quarterly]`, including `audit.verify()` on the restored audit log and a login test on restored `users.json` |
| RPO / RTO for the Ops Console | `[PLACEHOLDER: RPO e.g. 24 h / RTO e.g. 8 h]`. It is decision support, so clinical operations continue on downtime procedures (SOP-07). |
| Golden images / IaC | Keep rebuild scripts (`ui/run.sh`, `requirements.txt`) and images offline as well (CISA #StopRansomware). |

HIPAA 164.308(a)(7) requires a data backup plan, a disaster recovery plan, and an emergency mode operation plan. Testing/revision and applications-and-data criticality analysis are addressable specifications.

## 9. Proposed regulatory change to watch (not yet law)

HHS OCR published a **proposed** rule on 6 Jan 2025 ("HIPAA Security Rule To Strengthen the Cybersecurity of ePHI", 90 FR 898). As of this draft (Nov 2026), it is **not final**. The federal regulatory agenda lists it under *Long-Term Actions* with final action targeted for 07/2027. **Do not treat its proposals as current requirements.** Track them as possible future obligations, because they line up with this design (asset inventory, network map, MFA, encryption, segmentation, backups, restore testing). Re-check status at each review.

## 10. Governance and review

- Owner: `[PLACEHOLDER: CISO]`. Network rule owner: `[PLACEHOLDER: Network Engineering Lead]`. Clinical engineering liaison: `[PLACEHOLDER]`.
- Firewall rule review: `[PLACEHOLDER: every 6 months]`. Remove rules with no hits in 90 days, or rules without an owner, after confirming with the owner.
- Architecture review: annually and after any major incident, acquisition, or new connected system.
- Risk analysis: this design feeds the HIPAA risk analysis required by 45 CFR 164.308(a)(1)(ii)(A).


## Physical badge readers (future ACL zone)
Badge readers for Pharmacy vault, ICU, NICU, OR, server room, cash office, and similar areas should sit on a **restricted physical-security / OT VLAN**, firewalled from the general staff network and from the App DMZ except for authenticated event ingest to the Ops Console (or a dedicated PACS/ACS). Until readers are wired, the Morut Ops Console simulates taps for training and audits grant/deny decisions. Do not expose reader management interfaces to the internet.

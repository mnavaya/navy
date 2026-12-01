# RGH Firewall Ruleset: Default-Deny Baseline

> **Status: DRAFT for organizational review — illustrative rules, not a build sheet.**
> Version 0.1 · Prepared 2026-11-04 · Rule owner: `[PLACEHOLDER: Network Engineering Lead]` · Security approver: `[PLACEHOLDER: CISO]`
>
> Zone names follow [network-firewall-architecture.md](network-firewall-architecture.md). Ports for vendor products (EHR, VMS, BMS, medical devices, backup) are **examples**. Confirm each one against the vendor's documentation and the device's MDS2 form before building. Every rule needs a named business owner, a ticket, and a review date.

## Rule-writing standard

1. **Implicit final rule: `DENY ANY ANY` and log it**, on the perimeter and on every internal (east-west) policy enforcement point.
2. No `any` in source, destination, or service on allow rules. Use named objects and groups (e.g., `GRP_OPS_CONSOLE_PROXY`).
3. Use stateful rules: allow only the initiating direction, and let return traffic follow the session.
4. Turn on application-ID or TLS-inspection policy where lawful and safe. **Do not TLS-inspect medical-device traffic** without clinical engineering approval.
5. Every allow rule logs at session end. Every deny rule logs.
6. Temporary rules carry an expiry date in the rule name, e.g., `TMP-2026-12-01-vendorX`.

## Baseline allow rules

| # | Source | Destination | Port / protocol | Purpose | Owner |
|---|---|---|---|---|---|
| **Ops Console (Z7)** |||||
| R01 | Z5 Staff corporate (`GRP_STAFF_WS`) | Z7-front reverse proxy/WAF | TCP 443 (HTTPS) | Staff reach the Morut Ops Console | `[PLACEHOLDER]` |
| R02 | ZTNA gateway (authenticated remote users) | Z7-front reverse proxy/WAF | TCP 443 | Remote staff access after SSO + MFA + device posture | `[PLACEHOLDER]` |
| R03 | Z1 clinical workstations (`GRP_NURSING_STATION_WS`) | Z7-front reverse proxy/WAF | TCP 443 | Charge-nurse/ops desks view the bed board; staff raise panic alerts | `[PLACEHOLDER]` |
| R04 | Z7-front reverse proxy | Z7-app Ops Console host | TCP 8501 | Proxy → uvicorn. **The only rule that reaches 8501.** | `[PLACEHOLDER]` |
| R05 | Z7-front reverse proxy | IdP (Z0 SaaS FQDNs or Z8 IdP) | TCP 443 | OIDC/SAML authentication | `[PLACEHOLDER]` |
| R06 | Z7-app Ops Console host | Z8 SIEM collector | TCP 6514 (syslog over TLS) or the agent's port | Ship app, audit, and OS logs | `[PLACEHOLDER]` |
| R07 | Z7-app Ops Console host | Z8 internal package mirror / proxy | TCP 443 | Python dependency updates (`ui/requirements.txt`) during approved changes only | `[PLACEHOLDER]` |
| R08 | Z8 monitoring | Z7-app `/healthz` via proxy | TCP 443 | Health checks (`/healthz` is unauthenticated) | `[PLACEHOLDER]` |
| R09 | Z7-app Ops Console host | Z1 interface engine (FHIR endpoint) | TCP 443 | **Future only.** FHIR R4 export (`modules/interop.py`) is a file export today with no network push. Enable only after change approval (SOP-08). | `[PLACEHOLDER]` |
| R10 | Z7-app Ops Console host | Z3 VMS API server | TCP 443 (vendor API) | **Future only.** The VMS adapter is a stub (`wired: False`). Never allow app → cameras directly. | `[PLACEHOLDER]` |
| **Clinical / EHR (Z1)** |||||
| R20 | Z1 clinical workstations | Z1 EHR application servers | TCP 443 (vendor-specific) | EHR client access | `[PLACEHOLDER]` |
| R21 | Z2 imaging modalities (`GRP_MODALITIES`) | Z1 PACS | TCP 104 or 11112 (DICOM), DICOM-TLS where supported | Image storage | `[PLACEHOLDER: Clinical Eng]` |
| R22 | Z2 lab analyzers / device gateways | Z1 interface engine | TCP `[vendor]` (HL7 v2 over MLLP; port set per interface) | Results and device data to the EHR | `[PLACEHOLDER: Clinical Eng]` |
| R23 | Z1 interface engine | External HIE / payers (Z0) | TCP 443 (FHIR/HTTPS, TLS, mutual auth where offered) | Interoperability exchange | `[PLACEHOLDER]` |
| **Medical IoT / Biomed (Z2)** |||||
| R30 | Z2 device class (e.g., `GRP_INFUSION_PUMPS`) | Z2 device management server for that class | Vendor-specified ports | Drug library and telemetry. One rule per device class. | `[PLACEHOLDER: Clinical Eng]` |
| R31 | Z8 PAM (vendor session) | Z2 specific device/server | Vendor-specified, **time-boxed** | Brokered vendor maintenance, approved per session | `[PLACEHOLDER: Clinical Eng]` |
| **Physical security (Z3)** |||||
| R40 | Z3 cameras (`GRP_CAMERAS`) | Z3 VMS recorders | TCP/UDP 554 (RTSP) and vendor-specified ports | Video streaming to the recorder only | `[PLACEHOLDER: Security Ops]` |
| R41 | Z5 security desk workstations (`GRP_SEC_DESK`) | Z3 VMS server | Vendor client port(s) | Authorized operators view and export video (SOP-06) | `[PLACEHOLDER: Security Ops]` |
| R42 | Z3 panic-button / access-control controllers | Z3 access-control / alarm server | Vendor-specified | Alarm and door events | `[PLACEHOLDER: Security Ops]` |
| **Building systems (Z4)** |||||
| R50 | Z4 BMS controllers | Z4 BMS supervisory server | UDP 47808 (BACnet/IP), TCP 502 (Modbus/TCP) as applicable | HVAC/energy control **inside Z4 only** | `[PLACEHOLDER: Facilities]` |
| R51 | Z5 facilities workstations | Z4 BMS supervisory server (web UI) | TCP 443 | Operator UI. Controllers are never reachable from Z5. | `[PLACEHOLDER: Facilities]` |
| **Staff corporate (Z5)** |||||
| R60 | Z5 workstations | Secure web gateway → Internet | TCP 443/80 via proxy | Web access, filtered | `[PLACEHOLDER]` |
| R61 | Z5 workstations | Z8 DNS resolvers | UDP/TCP 53 | Internal DNS (protective DNS upstream) | `[PLACEHOLDER]` |
| **Guest Wi-Fi (Z6)** |||||
| R70 | Z6 guest clients | Internet (via guest NAT) | TCP 80/443, UDP 443 (QUIC), DNS to the guest resolver | Internet only. Client isolation on. **Deny every RFC1918/internal destination.** | `[PLACEHOLDER]` |
| **Management (Z8)** |||||
| R80 | Z8 PAM / jump hosts | Servers in Z1, Z5, Z7 | TCP 22 (SSH), TCP 3389 (RDP), TCP 443 (mgmt UIs) | Administration through PAM only, with sessions recorded | `[PLACEHOLDER]` |
| R81 | Z8 PAM / jump hosts | Network devices (OOB mgmt) | TCP 22, TCP 443 | Network administration | `[PLACEHOLDER]` |
| R82 | All zones (servers and infrastructure) | Z8 NTP | UDP 123 | Time sync (needed for log correlation) | `[PLACEHOLDER]` |
| R83 | All servers / network devices | Z8 SIEM collectors | TCP 6514 (syslog/TLS), UDP/TCP 514 only for legacy devices that can't do TLS (documented exception) | Log forwarding | `[PLACEHOLDER]` |
| R84 | Z8 backup servers | Protected servers (agents) | Backup vendor ports | Backup jobs, started from Z8 | `[PLACEHOLDER]` |
| R85 | Z8 backup servers | Z9 immutable vault | Vendor replication port | One-way replication. Z9 starts nothing. | `[PLACEHOLDER]` |
| **Remote access** |||||
| R90 | Internet | ZTNA / VPN gateway | TCP 443 (and UDP per product) | Remote access endpoint (MFA enforced) | `[PLACEHOLDER]` |

## Explicit deny rules (placed above the broad allows; logged and alerted)

| # | Source | Destination | Service | Reason |
|---|---|---|---|---|
| D01 | Any external (Z0) | Z7-app Ops Console | TCP 8501 | Never expose uvicorn directly |
| D02 | Z6 Guest | All internal zones (Z1–Z5, Z7–Z9) | Any | Guest isolation |
| D03 | Z2 / Z3 / Z4 | Internet | Any | No direct device or OT egress (alert on hit) |
| D04 | Z2 ↔ Z3 ↔ Z4 | each other | Any | No lateral movement between device zones |
| D05 | Z2 / Z3 / Z4 / Z5 / Z6 | Z8 Management | Any (except R82/R83 log + NTP) | Protect admin plane |
| D06 | Any | Any | TCP 3389, 22, 445, 135–139, 5985/5986 except R80/R81 | Block RDP, SSH, SMB, and WinRM lateral movement (CISA #StopRansomware) |
| D07 | Internet | Any internal | TCP 445, 3389 | Never expose SMB/RDP on the internet |
| D08 | Any | Z9 backup vault | Any except R85 | Protect backups |
| D99 | Any | Any | Any | **Default deny, logged** |

## Review checklist (per change and per `[PLACEHOLDER: 6-month]` review)

- [ ] Each rule has an owner, ticket number, purpose, and review/expiry date
- [ ] No `any` objects on allow rules; no shadowed or duplicate rules
- [ ] Hit counts reviewed; unused rules (no hits in 90 days) put forward for removal
- [ ] Rules touching Z2 approved by clinical engineering
- [ ] Config backed up before and after the change; diff attached to the change record (SOP-08)

# Finance SNAPSHOT sync

**Ops SNAPSHOT:** `2026-10-23T07:00:00-05:00` America/Chicago
- **14–22 Oct** closed as full days, each from the same weekday one week earlier (rolling) scaled by ED+Casualty and OPD visit counts; OT from staffing × $78; agency $0; boarding 100.0h continuation; LWBS from encounters. These are **reconstructions**: the box was down 15–22 Oct and the ops feed regenerated that history on 23 Oct.
- **23 Oct** partial through 07:00 from the 16 Oct template × pre-07 ED+Cas share; CC-OPD zeroed.
- **AR aging not refreshed** (still the 14 Oct snapshot). Interim Oct budget (Sep carry-forward) unchanged. No restatement of 1–13 Oct.
- Backup of prior CSVs: `/tmp/finbak_1023`. Boarding × EXAMPLE $185/h, LWBS × EXAMPLE $420 are planning assumptions, not billed revenue.

## 2026-10-24 07:00 update
- 23 Oct closed full from the 16 Oct template scaled by ED+Cas and OPD visits; 24 Oct partial through 07:00 from 17 Oct × pre-07 share, CC-OPD zeroed (clinics closed). 14–22 Oct not restated despite the ops history rebuild. AR aging still 14 Oct. Backup `/tmp/finbak_1024`; script `advance_to_2026-10-24.py`.

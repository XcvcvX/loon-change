#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reconcile merge-time provenance against the final post-transform Loon plugin."""
import argparse
import collections
import json
import re
from pathlib import Path

from apply_local_overrides import (
    AMAP_MAIN_PAGE_BASE_COVER,
    AMAP_MAIN_PAGE_BASE_RESIDUAL,
    AMAP_MAIN_PAGE_NARROW_MATCHER,
    AMAP_MAIN_PAGE_WIDE_MATCHER,
    NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES,
    _is_amap_main_page_base_residual,
)
from optimize_pinduoduo import QUERY_ENDPOINT_RULE

SECTIONS = ("Rewrite", "Script", "Rule")


def plugin_rows(path):
    rows = {name: [] for name in SECTIONS}
    section = None
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        value = raw.strip()
        if value.startswith("[") and value.endswith("]"):
            section = value[1:-1]
        elif section in rows and value and not value.startswith("#"):
            rows[section].append(value)
    return rows


def _take(records, line):
    queue = records.get(line)
    return queue.pop(0) if queue else None


def _normalize_rule_line(line):
    return re.sub(r"\s*,\s*", ",", line.strip())


def _reject_counterpart(line):
    """Same matcher with REJECT in place of REJECT-NO-DROP, else None."""
    normalized = _normalize_rule_line(line)
    counterpart, count = re.subn(
        r",REJECT-NO-DROP(,no-resolve)?$", r",REJECT\1", normalized)
    return counterpart if count else None



# Exact, reviewed local-override removals. These entries are not generic regex
# inference: every retained matcher is checked against the final plugin output.
# Exact Rule rows intentionally removed by the reviewed Meituan checkout-isolation
# override. Keep this explicit so final reconciliation never silently drops them.
VERIFIED_LOCAL_RULE_EXCLUSIONS = {
    "AND, ((URL-REGEX, \"^http:\\/\\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\\/d(\\d)?\"), (USER-AGENT, \"*com.xunmeng.pinduoduo*\")), REJECT": {
        "reason": "Removed at the user's request after device testing: this Pinduoduo-app-scoped IPv4 HTTPDNS reject caused duplicate request handling; IPv6 HTTPDNS handling remains unchanged.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.108.13/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.110.46/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.108.69/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.110.45/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.108.68/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.110.48/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.108.67/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.110.36/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.108.54/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,202.90.108.55/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,203.76.217.53/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,103.202.146.49/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,111.230.0.200/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,139.9.47.231/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,121.37.4.167/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,119.29.126.219/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,106.55.217.56/32,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR6,2405:1480:1000:4::15/128,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR6,2402:4e00:40:40::2:373/128,REJECT,no-resolve": {
        "reason": "Meituan HTTPDNS server IP block (AOOMEE meituan.lpx group) removed 2027-01-02 at the user's approval: device records showed IP-form REJECT-NO-DROP driving continuous retries (~815 hits per busiest IP in minutes). The six httpdns domain REJECTs and QUIC downgrade stay; rollback is restoring the IP group in tools/apply_local_overrides.py.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,180.76.76.200/32,REJECT,no-resolve": {
        "reason": "User device testing confirmed that routing 180.76.76.200 directly stopped the repeated HTTPDNS reject requests without affecting Baidu Maps splash-ad blocking; remove only this IP-level reject.",
        "source_file": "tools/apply_local_overrides.py",
    },
}

# Exact reviewed post-merge Rule exclusions. These are recorded so audit output
# distinguishes intentional scope/safety decisions from accidental loss.
VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
  "DOMAIN,ossgw.alicdn.com,REJECT": {
    "reason": "The host-wide OSS reject is replaced by a path-scoped creative-assets matcher so ordinary OSS resources are not blocked.",
    "source_file": "tools/apply_local_overrides.py"
  },
  "DOMAIN,webcast-open.douyin.com,REJECT": {
    "reason": "This shared endpoint serves live-room/feed business data; the broad host-wide reject is removed by the Douyin safety guard.",
    "source_file": "tools/apply_local_overrides.py"
  },
  "DOMAIN,tnc3-alisc1.zijieapi.com,REJECT": {
    "reason": "A host-wide TNC reject conflicts with the retained direct/diagnostic policy; it is removed to avoid blocking shared network infrastructure.",
    "source_file": "tools/apply_local_overrides.py"
  },
  "DOMAIN,shark-mt.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,shark-default.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,shark-dp.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,shark-ps.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "AND,((DOMAIN,w-quic.meituan.net),(PROTOCOL,QUIC)),REJECT": {
    "reason": "Jacob Meituan block QUIC host rule excluded by the reviewed Waimai-only scope filter, which retains only allowlisted integration rules; QUIC downgrade for Waimai is covered by the Xingjiu integration suffix rules. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "AND,((DOMAIN,s3plus-quic.meituan.net),(PROTOCOL,QUIC)),REJECT": {
    "reason": "Jacob Meituan block QUIC host rule excluded by the reviewed Waimai-only scope filter, which retains only allowlisted integration rules; QUIC downgrade for Waimai is covered by the Xingjiu integration suffix rules. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN-WILDCARD,mquic-*.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,httpdnsmultiapi.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,httpdnsmultiapivip.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,httpdns.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,httpdnsvip.meituan.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,dnspod.meituan.httpdns.qcloud.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,dnspod.meituan.httpdns.start.qcloud.com,REJECT": {
    "reason": "Broad Meituan app/HTTPDNS host rule excluded by the reviewed Waimai-only scope filter; the production splash block is limited to the device-verified brandCpt image path. Exclusion is not proof that this endpoint is unused.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "IP-CIDR,103.37.155.60/32,REJECT,no-resolve": {
    "reason": "User-approved temporary Meituan startup-isolation diagnostic removal, first recorded in PR #796 and made durable by PRs #797/#798; do not restore without new device evidence.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "URL-REGEX, \"^http:\\/\\/103\\.37\\.155\\.60\\/fetch\", REJECT": {
    "reason": "Removed by an exact reviewed app-safety/local-scope override; retained here so provenance records the deliberate exclusion rather than reporting an unexplained disappearance.",
    "source_file": "tools/apply_local_overrides.py"
  },
  "DOMAIN,dig.bdurl.net,REJECT": {
    "reason": "This is shared ByteDance DNS infrastructure, not a dedicated ad asset host; the broad reject is removed by the Douyin safety guard.",
    "source_file": "tools/apply_local_overrides.py"
  },
  "DOMAIN,al-log.d.meituan.net,REJECT": {
    "reason": "Telemetry/metrics endpoint, not a verified ad-delivery asset. Excluded from the Waimai ad filter rather than treated as a confirmed dead rule; review separately only if telemetry blocking is desired.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,babel-statistics-android.d.meituan.net,REJECT": {
    "reason": "Telemetry/metrics endpoint, not a verified ad-delivery asset. Excluded from the Waimai ad filter rather than treated as a confirmed dead rule; review separately only if telemetry blocking is desired.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,maplocatesdksnapshot.d.meituan.net,REJECT": {
    "reason": "Telemetry/metrics endpoint, not a verified ad-delivery asset. Excluded from the Waimai ad filter rather than treated as a confirmed dead rule; review separately only if telemetry blocking is desired.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,metrics-picture.d.meituan.net,REJECT": {
    "reason": "Telemetry/metrics endpoint, not a verified ad-delivery asset. Excluded from the Waimai ad filter rather than treated as a confirmed dead rule; review separately only if telemetry blocking is desired.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,route-stats.d.meituan.net,REJECT": {
    "reason": "Telemetry/metrics endpoint, not a verified ad-delivery asset. Excluded from the Waimai ad filter rather than treated as a confirmed dead rule; review separately only if telemetry blocking is desired.",
    "source_file": "tools/meituan_splash_filter.py"
  },
  "DOMAIN,janapi.jd.com,REJECT": {
    "reason": "This is a shared JD API service host; the JD safety guard removes the broad domain reject to protect normal core app requests.",
    "source_file": "tools/optimize_jd.py"
  }
})

# Exact host-wide telemetry/attribution/diagnostic rules removed by the
# reviewed non-ad cleanup. Keep these removals attributable in the provenance
# ledger so source-health publication does not mistake intentional cleanup for
# accidental loss of upstream Rule coverage.
# Exact shared-host rejects narrowed to endpoint-level ad filters. The retained
# Rewrite matchers are verified separately by apply_local_overrides; the broad
# Rule rows are intentionally excluded to avoid blocking shared business traffic.
VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    "DOMAIN,amap-aos-info-nogw.amap.com,REJECT": {
        "reason": "The host also serves ordinary Amap service traffic; replace the host-wide block with the verified alimama splash endpoint matcher.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN-SUFFIX,v.smtcdns.com,REJECT": {
        "reason": "The suffix includes non-ad Tencent video CDN traffic; retain only the reviewed ad-related defaultts/omts/vmind endpoint matcher.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN,e.jparking.cn,REJECT": {
        "reason": "The host-wide reject is broader than the verified ad-api path and risks unrelated service calls; retain the exact ad-api filter.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN,lf-cdn-tos.bytescm.com,REJECT": {
        "reason": "The shared CDN carries ordinary assets; scope blocking to the verified /obj/static/ad path.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN,business.msstatic.com,REJECT": {
        "reason": "The shared business host is retained for non-ad app functions; keep only the verified /advertiser endpoint filter.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN,mercury-gateway.ixiaochuan.cn,REJECT": {
        "reason": "The gateway is shared; replace the host-wide reject with the versioned /mercury/vN/ad endpoint matcher.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN-SUFFIX,shunchangzhixing.com,REJECT": {
        "reason": "The suffix-wide block is narrowed to the observed ad.shunchangzhixing.com/getAd endpoint so unrelated subdomains remain reachable.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN-SUFFIX,sogaha.cn,REJECT": {
        "reason": "The suffix-wide block is narrowed to the observed api.sogaha.cn/ssp/ad/get endpoint so unrelated subdomains remain reachable.",
        "source_file": "tools/apply_local_overrides.py",
    },
})

VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    rule: {
        "reason": (
            "Removed by the reviewed non-ad telemetry cleanup: this exact host-wide "
            "analytics, event/log reporting, APM/crash diagnostics, attribution, or "
            "general SDK endpoint is not required to deliver or remove splash ads."
        ),
        "source_file": "tools/apply_local_overrides.py",
    }
    for rule in NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES
})


VERIFIED_LOCAL_RULE_TRANSFORMS = {}

VERIFIED_LOCAL_RULE_RESTORATIONS = {
    "DOMAIN,impdsp.meituan.com,REJECT": {
        "reason": "Preserve Soul's exact third-party Meituan DSP ad-server block. This host is an independent Soul ad rule, not a Meituan Waimai business/API rule; the Waimai filter must not delete it by substring.",
        "source_file": "tools/meituan_splash_filter.py",
        "expected_source_file": "plugins/soul-new.lpx",
    },
}



# Exact ad-domain rejects retained as the single terminal block. These
# source rows are removed only because the corresponding broader domain rule
# already covers them; no traffic is newly allowed.
VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    "DOMAIN,mi.gdt.qq.com,REJECT": {
        "reason": "Redundant exact host rule: DOMAIN-SUFFIX,gdt.qq.com,REJECT already blocks this host.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN,v2mi.gdt.qq.com,REJECT": {
        "reason": "Redundant exact host rule: DOMAIN-SUFFIX,gdt.qq.com,REJECT already blocks this host.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "DOMAIN,sdk.1rtb.net,REJECT": {
        "reason": "Redundant exact host rule: DOMAIN-SUFFIX,1rtb.net,REJECT already blocks this host.",
        "source_file": "tools/apply_local_overrides.py",
    },
})

VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    "DOMAIN,meta.pinduoduo.com,REJECT": {
        "reason": "Removed after user device testing found no observed Pinduoduo regression when the host was allowed; this domain was not verified as a splash-ad-only service.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,101.35.204.35/32,REJECT,no-resolve": {
        "reason": "Removed after device testing associated this exact-host reject with repeated failed Pinduoduo requests; retain no blanket IP-level rejection without a confirmed ad-only service.",
        "source_file": "tools/apply_local_overrides.py",
    },
    "IP-CIDR,114.110.97.97/32,REJECT,no-resolve": {
        "reason": "Removed after device testing associated this exact-host reject with repeated failed Pinduoduo requests; retain no blanket IP-level rejection without a confirmed ad-only service.",
        "source_file": "tools/apply_local_overrides.py",
    },
    r'URL-REGEX, "^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)(?:\/v?[0-9]+)?\/(?:sign_)?(?:(?:d|ss)[46]?|resolve)\?", REJECT': {
        "reason": "Generic IPv4 HTTPDNS query-family reject is not splash-specific and was reported in device testing as causing repeated failed requests. IPv6 HTTPDNS and narrower Pinduoduo User-Agent-specific rules remain.",
        "source_file": "tools/apply_local_overrides.py",
    },
})

VERIFIED_LOCAL_REWRITE_COVERAGE = {
    r"^https?:\/\/api\.pinduoduo\.com\/search_hotquery reject-dict": {
        "status": "excluded_scope_narrowing",
        "covered_by": QUERY_ENDPOINT_RULE,
        "covered_by_section": "Rewrite",
        "coverage_kind": "https_only_retained",
        "reason": "The standalone matcher covered HTTP and HTTPS. The retained consolidated matcher still blocks HTTPS search_hotquery; HTTP-only search_hotquery is intentionally allowed to avoid duplicate interception and request retries.",
    },
    r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/card-service-(?:car-end|route-plan)/i then reject_dict(200)": {
        "status": "excluded_semantic_duplicate",
        "covered_by": r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/card-service-(car-end|route-plan)/i then reject_dict(200)",
        "coverage_kind": "equivalent_regex_same_action",
        "reason": "The earlier Amap request matcher has the same URL language and reject_dict(200) action; the later non-capturing-group variant is an exact semantic duplicate.",
    },
    r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/(?:mapapi\/hint_text\/offline_data|message\/notice\/list|shield\/search\/new_hotword)/i then reject_dict(200)": {
        "status": "excluded_semantic_duplicate",
        "covered_by": r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/(mapapi\/hint_text\/offline_data|message\/notice\/list|shield\/search\/new_hotword)/i then reject_dict(200)",
        "coverage_kind": "equivalent_regex_same_action",
        "reason": "The earlier Amap request matcher has the same URL language and reject_dict(200) action; the later non-capturing-group variant is an exact semantic duplicate.",
    },
    r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/info_bff\/rankingCard\?/i then reject_dict(200)": {
        "status": "excluded_semantic_duplicate",
        "covered_by": r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/info_bff\/rankingCard/i then reject_dict(200)",
        "coverage_kind": "strict_subset_same_action",
        "reason": "The earlier Amap matcher accepts the same rankingCard path with or without a query string, so it fully covers this later query-only matcher with the same action.",
    },

    "^https:\\/\\/ep\\.kugou\\.com\\/v\\d\\/album_shop\\/get_entrance_info reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/ep\\.kugou\\.com\\/v\\d\\/album_shop\\/get_entrance_info reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/fx\\.service\\.kugou\\.com\\/mfx-kugoulive\\/ad\\/ reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/fx\\.service\\.kugou\\.com\\/mfx-kugoulive\\/ad\\/ reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/ad\\/ reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/ad\\/ reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/bubble\\/v\\d\\/song_play reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/bubble\\/v\\d\\/song_play reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/ads\\.gateway\\/ reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/ads\\.gateway\\/ reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/mstc\\/musicsymbol\\/v\\d\\/system\\/profile reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/mstc\\/musicsymbol\\/v\\d\\/system\\/profile reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/ocean\\/v\\d\\/sound\\/banner reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/ocean\\/v\\d\\/sound\\/banner reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/r\\/v\\d\\/general\\/putin\\/midad reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/r\\/v\\d\\/general\\/putin\\/midad reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/searchnofocus\\/v\\d\\/search_no_focus_word reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/searchnofocus\\/v\\d\\/search_no_focus_word reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/singerdiscuss\\/v\\d\\/entrance\\/comment reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/singerdiscuss\\/v\\d\\/entrance\\/comment reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/v\\d\\/feeds\\/follow_feed_fallback reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/v\\d\\/feeds\\/follow_feed_fallback reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/gzacshow\\.kugou\\.com\\/mfx-rt-show\\/cdn\\/mo\\/show\\/headline reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfx-rt-show\\/cdn\\/mo\\/show\\/headline reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/hwstore\\.kugou\\.com\\/v\\d\\/get_store_data reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/hwstore\\.kugou\\.com\\/v\\d\\/get_store_data reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/m1fxgroup\\.kugou\\.com\\/fxsing\\/yqc\\/alongInfo\\/getUserAlongInfo reject-dict": {
        "status": "excluded_semantic_duplicate",
        "covered_by": "^https?:\\/\\/m1fxgroup\\.kugou\\.com\\/fxsing\\/yqc\\/alongInfo\\/getUserAlongInfo reject-dict",
        "coverage_kind": "strict_https_subset",
        "reason": "HTTPS-only matcher is a strict subset of the retained HTTP+HTTPS matcher with the same reject-dict action and path",
    },
    "^https:\\/\\/jad-api\\.jin10\\.com\\/ad reject-dict": {
        "status": "excluded_unreachable_response",
        "covered_by": "request if ${url} ~= /^https?:\\/\\/jad-api\\.jin10\\.com\\/ad/ then reject(404)",
        "coverage_kind": "request_terminates_before_response",
        "reason": "The exact request-phase reject(404) terminates this URL before a response-phase Rewrite can run",
    },
    # These exact path handlers are unreachable because the covering Rule
    # terminates the same host before Rewrite/response processing.
    "^https?:\\/\\/ad\\.maoyan\\.com\\/api\\/position\\/detail reject_dict(200)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,ad.maoyan.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact host-wide Rule already terminates all requests to this dedicated ad host; this narrower Rewrite cannot execute.",
    },
    "^https?:\\/\\/zlsdk\\.1rtb\\.net\\/sdk\\/req_ad\\?sdk_version=\\d+\\.\\d+\\.\\d+\\.\\d+&device_os=iOS&accept_ad_type=\\d+&app_id=\\d+&pid=\\d+&sdk_version_code=\\d+ reject-dict": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,1rtb.net,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained 1rtb.net suffix Rule already blocks this SDK ad host; the path-specific Rewrite and its MITM entry are unreachable.",
    },
    "request if ${url} ~= /^https?:\\/\\/api-access\\.pangolin-sdk-toutiao\\.com\\/api\\/ad\\/.+/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-KEYWORD,pangolin,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_keyword_reject_terminates_before_rewrite",
        "reason": "The retained Pangolin keyword Rule blocks the complete API ad host before request Rewrite or MITM processing; this path-specific matcher is redundant.",
    },
    "request if ${url} ~= /^https?:\\/\\/api-access\\.pangolin-sdk-toutiao(?:1)?\\.com\\/api\\/ad\\/union\\/sdk\\/.*/i then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-KEYWORD,pangolin,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_keyword_reject_terminates_before_rewrite",
        "reason": "The retained Pangolin keyword Rule blocks both api-access host variants before request Rewrite or MITM processing.",
    },
    "request if ${url} ~= /^https?:\\/\\/api-access\\.pangolin-sdk-toutiao\\.com\\/api\\/ad\\/union\\/sdk/i then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-KEYWORD,pangolin,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_keyword_reject_terminates_before_rewrite",
        "reason": "The retained Pangolin keyword Rule blocks this ad host before request Rewrite or MITM processing.",
    },
    "request if ${url} ~= /^https?:\\/\\/adx\\.yg84\\.com\\/sdk\\/ad\\/.* then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,yg84.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained yg84.com suffix Rule blocks the entire ad host; the path-specific Rewrite is unreachable.",
    },
    "request if ${url} ~= /^https?:\\/\\/mobads\\.baidu\\.com\\/.* then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,mobads.baidu.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained mobads.baidu.com suffix Rule blocks the entire ad host; the path-specific Rewrite is unreachable.",
    },
    "request if ${url} ~= /^https?:\\/\\/adx\\.yg84\\.com\\/sdk\\/ad\\/.*/i then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,yg84.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained yg84.com suffix Rule blocks the complete ad host before request Rewrite processing.",
    },
    "request if ${url} ~= /^https?:\\/\\/mobads\\.baidu\\.com\\/.*/i then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,mobads.baidu.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained mobads.baidu.com suffix Rule blocks the complete ad host before request Rewrite processing.",
    },
    "^https?:\\/\\/ssp\\.soulapp\\.cn\\/api\\/q reject-dict": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,ssp.soulapp.cn,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Soul SSP host Rule blocks all requests before the legacy Rewrite.",
    },
    "^https?:\\/\\/us\\.l\\.qq\\.com\\/exapp reject-200": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,l.qq.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained l.qq.com suffix Rule blocks the complete host before the legacy Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/sf3-be-pack\\.pglstatp-toutiao\\.com\\/img\\/ad\\.union\\.api/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,pglstatp-toutiao.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained PGLStatp suffix Rule blocks this host before the path-specific ad Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/.+\\.pglstatp-toutiao\\.com/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,pglstatp-toutiao.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained PGLStatp suffix Rule blocks all subdomains before this broad ad request matcher.",
    },
    "request if ${url} ~= /^https?:\\/\\/tower\\.ubixioe\\.com\\/mob\\/mediation/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,ubixioe.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained ubixioe.com suffix Rule blocks this host before the path-specific Rewrite.",
    },
    "request if ${url} ~= /^https:\\/\\/ssp\\.soulapp\\.cn\\/api/i then reject_dict(200)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,ssp.soulapp.cn,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Soul SSP host Rule blocks all requests before the path-specific Rewrite or MITM processing.",
    },
    "^https?:\\/\\/hd\\.xiaojukeji\\.com\\/d reject-dict": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,hd.xiaojukeji.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Didi HD host Rule blocks all requests before the path-specific Rewrite.",
    },
    "^https?:\\/\\/open\\.e\\.kuaishou\\.cn\\/rest\\/e\\/v\\d\\/open reject-dict": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,open.e.kuaishou.cn,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Kuaishou host Rule blocks this endpoint before the Rewrite.",
    },
    "^https?:\\/\\/afd\\.baidu\\.com\\/afd\\/entry reject-img": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,afd.baidu.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Baidu AFD host Rule blocks all requests before this image Rewrite.",
    },
    "^https?:\\/\\/mobads-pre-config\\.cdn\\.bcebos\\.com\\/preload reject-200": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,mobads-pre-config.cdn.bcebos.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact BCE MobAds preload host Rule blocks all requests before this legacy Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/mobads-pre-config\\.cdn\\.bcebos\\.com\\/preload\\.php/i then reject(200)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,mobads-pre-config.cdn.bcebos.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact BCE MobAds preload host Rule blocks all requests before this request Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/us\\.l\\.qq\\.com\\/exapp/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-SUFFIX,l.qq.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "suffix_reject_terminates_before_rewrite",
        "reason": "The retained l.qq.com suffix Rule blocks this host before the legacy Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/huichuan\\.sm\\.cn\\/nativead/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,huichuan.sm.cn,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Huichuan host Rule blocks all requests before this ad-path Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/nex\\.163\\.com\\/q/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,nex.163.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact 163 Nex host Rule blocks this endpoint before request or response processing.",
    },
    "^https?:\\/\\/adapi\\.izuiyou\\.com\\/ad\\/fetch_api_ads\\? reject-dict": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN,adapi.izuiyou.com,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_reject_terminates_before_rewrite",
        "reason": "The exact Zuiyou ad API host Rule blocks all requests before the path-specific Rewrite.",
    },
    "request if ${url} ~= /^https?:\\/\\/.*\\.i18n-pglstatp\\.com\\/obj\\/ad-pattern-sg/ then reject(404)": {
        "status": "excluded_unreachable_domain_reject",
        "covered_by": "DOMAIN-KEYWORD,pglstatp,REJECT",
        "covered_by_section": "Rule",
        "coverage_kind": "domain_keyword_reject_terminates_before_rewrite",
        "reason": "The retained pglstatp keyword Rule blocks matching subdomains before the ad-pattern Rewrite.",
    },
}


# Exact response script made unreachable by the retained GDT ad-domain suffix block.
VERIFIED_LOCAL_SCRIPT_EXCLUSIONS = {
    "http-response ^https?:\\/\\/api-access\\.pangolin-sdk-toutiao\\.com\\/api\\/ad\\/union\\/sdk\\/get_ads script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/adsense.js,tag=BYTEDANCE,requires-body=true": {
        "reason": "The retained Pangolin keyword Rule blocks the ad host before a response-body script can run.",
        "covered_by": "DOMAIN-KEYWORD,pangolin,REJECT",
        "covered_by_section": "Rule",
        "source_file": "tools/apply_local_overrides.py",
    },
    "http-response ^https?:\\/\\/open\\.e\\.kuaishou\\.com\\/rest\\/e\\/v\\d\\/open\\/univ$ script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/adsense.js,tag=KUAISHOU,requires-body=true": {
        "reason": "The exact Kuaishou host Rule blocks the request before a response script can run.",
        "covered_by": "DOMAIN,open.e.kuaishou.com,REJECT",
        "covered_by_section": "Rule",
        "source_file": "tools/apply_local_overrides.py",
    },
    "http-response ^https?:\\/\\/nex\\.163\\.com\\/q script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/163news.js,tag=163NEWS-3,requires-body=true": {
        "reason": "The exact 163 Nex host Rule blocks the request before a response script can run.",
        "covered_by": "DOMAIN,nex.163.com,REJECT",
        "covered_by_section": "Rule",
        "source_file": "tools/apply_local_overrides.py",
    },
    "http-response ^https?:\\/\\/mi\\.gdt\\.qq\\.com\\/gdt_mview script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/adsense.js,tag=TENCENT,requires-body=true": {
        "reason": "DOMAIN-SUFFIX,gdt.qq.com,REJECT already blocks this ad host before a response handler can run; the trigger and its exclusive MITM hostname are redundant.",
        "covered_by": "DOMAIN-SUFFIX,gdt.qq.com,REJECT",
        "covered_by_section": "Rule",
        "source_file": "tools/apply_local_overrides.py",
    },
}



# Meituan HTTPDNS server IP group (31 rules) dropped by the integration
# layer; see tools/integrate_meituan.py docstring for the device evidence.
VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    'IP-CIDR,103.63.160.60/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.63.160.61/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.63.160.64/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.63.160.65/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.63.160.69/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,101.50.8.60/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,101.50.8.62/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,101.50.8.64/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,101.50.8.65/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.37.152.97/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.37.152.224/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.37.155.60/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.37.155.77/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,103.202.146.30/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,203.76.217.49/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,203.76.217.51/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,203.76.217.241/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,203.76.217.243/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,119.29.48.215/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,42.193.128.160/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,203.76.217.163/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,113.45.175.45/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,202.90.108.60/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,202.90.110.47/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR,119.29.126.181/32,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR6,2405:1480:3000:303b::303b/128,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR6,2405:1480:3000:303c::303c/128,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR6,2405:1480:3000:303f::303f/128,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR6,2405:1480:3000:400b::400b/128,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR6,2405:1480:1000:3::1e/128,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
    'IP-CIDR6,2405:1480:2000:3::5/128,REJECT,no-resolve': {
        "reason": "Meituan HTTPDNS server IP block removed 2027-01-02 at the user's approval: device records showed the two busiest server IPs taking ~86 REJECTs/min and REJECTs at 47% of connections, i.e. IP-form blocking drives continuous app retries. The six httpdns domain REJECTs and QUIC downgrade stay, so splash purification still forces wmapi onto HTTPS; rollback is restoring the IP group in tools/integrate_meituan.py.",
        "source_file": "tools/integrate_meituan.py",
    },
})

VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    r'URL-REGEX,^http:[/][/]103.37.155.60(?::[0-9]+)?(?:/|$),REJECT-NO-DROP': {
        "reason": "Jacob Meituan block IP-form URL-REGEX block for the 103.37.155.60 HTTPDNS server, stripped by the integration layer with the dropped HTTPDNS IP group (2027-01-02): IP-form blocking drives continuous app retries; httpdns domain REJECTs and QUIC downgrade stay.",
        "source_file": "tools/integrate_meituan.py",
    },
})

VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    r'URL-REGEX,^http:[/][/]103.37.155.60/fetch\?(?:[^&]*&)*dm=shark-mt\.meituan\.com(?:&|$),DIRECT': {
        "reason": "Jacob Meituan block DIRECT exception for the 103.37.155.60 HTTPDNS server fetch endpoint, removed by the reviewed Waimai-only splash scope filter (legacy HTTPDNS block); the httpdns domain REJECTs and QUIC downgrade remain the splash mechanism.",
        "source_file": "tools/meituan_splash_filter.py",
    },
})

VERIFIED_LOCAL_RULE_EXCLUSIONS.update({
    r'URL-REGEX, "^http:\/\/cdn\.wup\.huya\.com\/launch\/queryHttpDns$", REJECT': {
        "reason": "The narrower exact-path Rule is fully covered by the retained broader same-action HTTP URL-REGEX Rule from Block_HTTPDNS.lpx.",
        "source_file": "tools/apply_local_overrides.py",
    },
})


VERIFIED_LOCAL_REWRITE_COVERAGE.update({
    r'request if ${url} ~= /^http:\/\/amdc\.m\.taobao\.com\/amdc\/mobileDispatch/i then reject(200)': {
        "status": "excluded_unreachable_rule",
        "covered_by": r'URL-REGEX, "^http:\/\/amdc\.m\.taobao\.com\/amdc\/mobileDispatch", REJECT',
        "covered_by_section": "Rule",
        "coverage_kind": "same_http_url_prefix_rule_rejects_before_rewrite",
        "reason": "The retained HTTP URL-REGEX Rule blocks this exact HTTP endpoint before request Rewrite processing; the HTTPS scheme is not part of the exclusion.",
    },
    r'response if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.playboy\.recommend\/2\.0/i then response.json.jq(".data.recommends = [] | .data.items = [] | .data.next = false")': {
        "status": "excluded_unreachable_response",
        "covered_by": r'request if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.playboy\.recommend\//i then reject_dict(200)',
        "coverage_kind": "request_terminates_before_response",
        "reason": "The retained newer request-stage endpoint reject already blocks /recommend/ including /2.0 before this older response cleaner can run.",
    },
    r'request if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.home\.top/i then reject_dict(200)': {
        "status": "excluded_unreachable_request",
        "covered_by": r'response if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.home\.top\//i then response.json.jq(".data.data.components |= map(select(.key == \"fish_home_second_stage_top_cardV3\"))")',
        "coverage_kind": "replaced_by_path_scoped_response_filter",
        "reason": "The old whole-endpoint reject prevented the newer home-top response filter from retaining the intended second-stage top card; the selective response rule is kept.",
    },
    r'request if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.search\.discover\/1\.0/i then reject_dict(200)': {
        "status": "excluded_unreachable_request",
        "covered_by": r'response if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.search\.discover\//i then response.json.jq(".data.resultList |= map(select(.type != \"MarketHotSpot\"))")',
        "coverage_kind": "replaced_by_selective_response_filter",
        "reason": "The old request reject blocked the newer selective search response filter; the latter removes only MarketHotSpot entries.",
    },
    r'response if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.trade\.full\.info/i then response.json.jq(".data.components |= map(select(.render != \"bannerVO\"))")': {
        "status": "excluded_semantic_duplicate",
        "covered_by": r'response if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.trade\.full\.info\//i then response.json.jq(".data.components |= map(select(.render | . == \"orderStatusVO\" or . == \"addressInfoVO\" or . == \"orderInfoVO\"))")',
        "coverage_kind": "stricter_same_endpoint_allow_list",
        "reason": "The retained allow-list response filter is stricter and already excludes bannerVO; the older same-endpoint response traversal is redundant.",
    },
    r'request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/(main-page-assets|main-page-location|ridewalk-end-fc)/i then reject_dict(200)': {
        "status": "excluded_semantic_duplicate",
        "covered_by": AMAP_MAIN_PAGE_WIDE_MATCHER,
        "coverage_kind": "higher_priority_independent_source_same_scope",
        "reason": "The priority -1 standalone Amap matcher remains wide and covers these m5 paths; the overlapping base matcher is narrowed so it no longer handles them.",
    },
    r'request if ${url} ~= /^https:\/\/m5-zb\.amap\.com\/ws\/boss\/transportation\/diversion\/resource\/driving/i then reject_dict(200)': {
        "status": "excluded_semantic_duplicate",
        "covered_by": r'request if ${url} ~= /^https:\/\/m5-zb\.amap\.com\/ws\/boss\/(?:pay\/web\/paySuccess\/info\/request|transportation\/diversion\/resource\/driving)/i then reject_dict(200)',
        "coverage_kind": "merged_same_action_path_alternative",
        "reason": "The newer grouped Amap matcher already contains the complete transportation/diversion/resource/driving path.",
    },
})




def _validate_amap_independent_priority(output):
    """Require standalone Amap priority to own m5 HTTPS paths, not base."""
    rewrite = output.get("Rewrite", [])
    residuals = [
        line for line in rewrite
        if _is_amap_main_page_base_residual(line)
    ]
    tracked = any(line in rewrite for line in (
        AMAP_MAIN_PAGE_WIDE_MATCHER,
        AMAP_MAIN_PAGE_NARROW_MATCHER,
        AMAP_MAIN_PAGE_BASE_COVER,
    )) or bool(residuals)
    if not tracked:
        return False
    if (rewrite.count(AMAP_MAIN_PAGE_WIDE_MATCHER) != 1
            or AMAP_MAIN_PAGE_NARROW_MATCHER in rewrite
            or AMAP_MAIN_PAGE_BASE_COVER in rewrite
            or len(residuals) != 1):
        raise ValueError(
            "Amap independent-source priority invariant failed: keep one wide independent matcher "
            "and one narrowed base residual, without the legacy narrow/base pair."
        )
    residual_pattern = residuals[0].split(None, 1)[0].replace(r"\/", "/")
    wide_pattern = (
        AMAP_MAIN_PAGE_WIDE_MATCHER.split("~= /", 1)[1]
        .rsplit("/i then", 1)[0].replace(r"\/", "/")
    )
    import re
    residual_regex = re.compile(residual_pattern)
    wide_regex = re.compile(wide_pattern, re.I)
    path = "/ws/faas/amap-navigation/main-page-assets"
    https_m5 = "https://m5.amap.com" + path
    if residual_regex.search(https_m5) or not wide_regex.search(https_m5):
        raise ValueError("Amap base residual still overlaps the independent m5 HTTPS matcher")
    if not residual_regex.search("https://m1.amap.com" + path):
        raise ValueError("Amap base residual lost non-m5 HTTPS coverage")
    if not residual_regex.search("http://m5.amap.com" + path):
        raise ValueError("Amap base residual lost the HTTP-only coverage branch")
    return True


def reconcile(before, after_spotify, final, provenance_path, after_fliggy=None):
    base = plugin_rows(before)
    spotify = plugin_rows(after_spotify)
    fliggy = plugin_rows(after_fliggy) if after_fliggy else spotify
    output = plugin_rows(final)
    amap_independent_priority_validated = _validate_amap_independent_priority(output)
    report = json.loads(Path(provenance_path).read_text(encoding="utf-8"))

    spotify_added = {
        section: collections.Counter(spotify[section]) - collections.Counter(base[section])
        for section in SECTIONS
    }
    fliggy_added = {
        section: collections.Counter(fliggy[section]) - collections.Counter(spotify[section])
        for section in SECTIONS
    }
    final_added = {
        section: collections.Counter(output[section]) - collections.Counter(fliggy[section])
        for section in SECTIONS
    }

    for section, key in (("Rewrite", "rewrite"), ("Script", "script")):
        existing = collections.defaultdict(list)
        for row in report.get(key, []):
            existing[row.get("output_line", "")].append(row)
        reconciled = []
        for line in output[section]:
            row = _take(existing, line)
            if row is None:
                if spotify_added[section][line] > 0:
                    stage, source, source_file = "spotify_integration", "Spotify", "sources/spotify/Spotify.lpx"
                    spotify_added[section][line] -= 1
                elif fliggy_added[section][line] > 0:
                    stage, source, source_file = "fliggy_integration", "Fliggy", "sources/fliggy/Fliggy.plugin"
                    fliggy_added[section][line] -= 1
                else:
                    stage, source, source_file = "local_overrides", "local_overrides", "apply_local_overrides.py"
                    final_added[section][line] -= 1
                row = {
                    "output_line": line,
                    "sources": [{
                        "source": source,
                        "source_file": source_file,
                        "transform_stage": stage,
                    }],
                    "provenance_kind": "post_merge_transform",
                }
            reconciled.append(row)
        report[key] = reconciled

    existing_events = collections.defaultdict(list)
    retained_events = []
    for event in report.get("rule_events", []):
        if event.get("status") == "included":
            existing_events[event.get("output_line", "")].append(event)
        else:
            retained_events.append(event)

    # Reconcile exact Rule transformations before the final-line pass. The
    # upstream line is retained as provenance for the tightened local result.
    transformed_rule_count = 0
    for original_line, metadata in VERIFIED_LOCAL_RULE_TRANSFORMS.items():
        queue = existing_events.get(original_line, [])
        if not queue:
            continue
        if len(queue) != 1:
            raise ValueError("ambiguous source rows for verified Rule transform: " + original_line)
        target_line = metadata["output_line"]
        if target_line not in output["Rule"]:
            raise ValueError("verified transformed Rule missing from final plugin: " + target_line)
        original_event = dict(queue.pop(0))
        target_queue = existing_events.get(target_line, [])
        if target_queue:
            # The local build may already have emitted a generic provenance row
            # for the target. Enrich it rather than creating a duplicate event.
            target_event = target_queue[0]
            target_event["transformed_from_line"] = original_line
            target_event["transformation_reason"] = metadata["reason"]
            target_event["transform_source_file"] = metadata["source_file"]
            target_event["original_source"] = {
                key: original_event.get(key)
                for key in ("source", "source_file", "source_line_number", "source_raw_line")
                if original_event.get(key) is not None
            }
        else:
            original_event.pop("output_entry_index", None)
            original_event["output_line"] = target_line
            original_event["transformed_from_line"] = original_line
            original_event["transformation_reason"] = metadata["reason"]
            original_event["transform_source_file"] = metadata["source_file"]
            original_event["transform_stage"] = "local_overrides"
            existing_events[target_line].append(original_event)
        transformed_rule_count += 1

    # The Meituan filter once removed every Rule containing "meituan.", which
    # accidentally caught Soul's unrelated impdsp ad-server block. Exact
    # reviewed restorations put such source rows back into the included ledger.
    restored_local_rule_count = 0
    for event in list(retained_events):
        if event.get("status") != "excluded_post_merge_unclassified":
            continue
        restored_line = event.get("excluded_after_merge_line") or event.get("original_input_line")
        metadata = VERIFIED_LOCAL_RULE_RESTORATIONS.get(restored_line)
        if not metadata:
            continue
        if event.get("source_file") != metadata["expected_source_file"]:
            raise ValueError("verified local Rule restoration source changed: " + restored_line)
        if restored_line not in output["Rule"]:
            raise ValueError("verified restored Rule missing from final plugin: " + restored_line)
        restored = dict(event)
        restored.pop("excluded_after_merge_line", None)
        restored.pop("reason", None)
        restored["status"] = "included"
        restored["output_line"] = restored_line
        restored["transform_stage"] = "local_overrides"
        restored["restored_by"] = metadata["source_file"]
        restored["restoration_reason"] = metadata["reason"]
        existing_events[restored_line].append(restored)
        retained_events.remove(event)
        restored_local_rule_count += 1

    for line in output["Rule"]:
        event = _take(existing_events, line)
        if event is None:
            if spotify_added["Rule"][line] > 0:
                stage, source, source_file = "spotify_integration", "Spotify", "sources/spotify/Spotify.lpx"
                spotify_added["Rule"][line] -= 1
            elif fliggy_added["Rule"][line] > 0:
                stage, source, source_file = "fliggy_integration", "Fliggy", "sources/fliggy/Fliggy.plugin"
                fliggy_added["Rule"][line] -= 1
            else:
                stage, source, source_file = "local_overrides", "local_overrides", "apply_local_overrides.py"
                final_added["Rule"][line] -= 1
            event = {
                "status": "included",
                "output_line": line,
                "source": source,
                "source_file": source_file,
                "transform_stage": stage,
            }
        retained_events.append(event)

    # Do not silently discard merge-time included rows removed by later stages.
    # Record reviewed exact exclusions explicitly; preserve unknown removals as
    # unclassified evidence so the next audit can detect policy drift.
    final_rule_lines = {_normalize_rule_line(line) for line in output["Rule"]}
    for removed_line, queue in existing_events.items():
        for event in queue:
            event = dict(event)
            metadata = VERIFIED_LOCAL_RULE_EXCLUSIONS.get(removed_line)
            if metadata is None:
                # Reviewed shadow dedupe (e.g. Romeo Jacob Meituan block vs
                # the Xingjiu integration): a REJECT-NO-DROP copy removed
                # post-merge while the final plugin retains the identical
                # matcher as REJECT is a deliberate transform, verified
                # against the final output rather than an allowlist.
                counterpart = _reject_counterpart(removed_line)
                if counterpart is not None and counterpart in VERIFIED_LOCAL_RULE_EXCLUSIONS:
                    # Action variant of an exact reviewed exclusion (e.g.
                    # Romeo Jacob Meituan block switched shark-dp/ps from
                    # REJECT to REJECT-NO-DROP on 2026-12-30; the splash
                    # scope filter removes either form).
                    metadata = VERIFIED_LOCAL_RULE_EXCLUSIONS[counterpart]
                elif counterpart is not None and counterpart in final_rule_lines:
                    metadata = {
                        "reason": (
                            "Shadow REJECT-NO-DROP copy removed by the reviewed "
                            "integration dedupe; the final plugin retains the "
                            "identical matcher as REJECT: " + counterpart
                        ),
                        "source_file": "tools/integrate_meituan.py",
                    }
            event.pop("output_entry_index", None)
            event.pop("output_line", None)
            event["excluded_after_merge_line"] = removed_line
            event["transform_stage"] = "local_overrides"
            if metadata:
                event["status"] = "excluded_local_override"
                event["reason"] = metadata["reason"]
                event["exclusion_source_file"] = metadata["source_file"]
            else:
                event["status"] = "excluded_post_merge_unclassified"
                event["reason"] = (
                    "This merge-time Rule entry is absent from the final plugin; "
                    "no exact reviewed exclusion contract matched it."
                )
            retained_events.append(event)
    report["rule_events"] = retained_events


    # Record exact local removals only when their retained coverage is present.
    # The broad legacy list_v matcher is intentionally not listed: list_v2 does
    # not prove coverage for every possible list_v version.
    removed_rewrites = collections.Counter(fliggy["Rewrite"]) - collections.Counter(output["Rewrite"])
    exclusions = report.setdefault("rewrite_exclusions", [])
    known_exclusions = {
        item.get("source_raw_line") for item in exclusions
        if isinstance(item, dict)
    }
    for removed_line, metadata in VERIFIED_LOCAL_REWRITE_COVERAGE.items():
        if removed_rewrites[removed_line] <= 0 or removed_line in known_exclusions:
            continue
        covered_section = metadata.get("covered_by_section", "Rewrite")
        if covered_section not in output or metadata["covered_by"] not in output[covered_section]:
            raise ValueError(
                "verified Rewrite coverage missing from final plugin: " + metadata["covered_by"]
            )
        additional_coverage = metadata.get("additional_coverage")
        if additional_coverage and additional_coverage not in output[covered_section]:
            raise ValueError(
                "additional verified Rewrite coverage missing from final plugin: " + additional_coverage
            )
        exclusions.append({
            **metadata,
            "source_raw_line": removed_line,
            "input_line": removed_line,
            "source": "local_overrides",
            "source_file": "apply_local_overrides.py",
            "transform_stage": "local_overrides",
        })

    removed_scripts = collections.Counter(fliggy["Script"]) - collections.Counter(output["Script"])
    script_exclusions = report.setdefault("script_exclusions", [])
    known_script_exclusions = {
        item.get("source_raw_line") for item in script_exclusions
        if isinstance(item, dict)
    }
    for removed_line, metadata in VERIFIED_LOCAL_SCRIPT_EXCLUSIONS.items():
        if removed_scripts[removed_line] <= 0 or removed_line in known_script_exclusions:
            continue
        covered_section = metadata.get("covered_by_section", "Rule")
        if covered_section not in output or metadata["covered_by"] not in output[covered_section]:
            raise ValueError(
                "verified Script coverage missing from final plugin: " + metadata["covered_by"]
            )
        script_exclusions.append({
            **metadata,
            "source_raw_line": removed_line,
            "input_line": removed_line,
            "source": "local_overrides",
            "transform_stage": "local_overrides",
        })

    report["summary"] = report.get("summary", {})
    report["summary"].update({
        "rewrite_output_entries": len(output["Rewrite"]),
        "script_output_entries": len(output["Script"]),
        "rule_output_entries": len(output["Rule"]),
        "post_transform_reconciled": True,
        "amap_independent_priority_validated": amap_independent_priority_validated,
        "excluded_local_override_rule_entries": sum(
            event.get("status") == "excluded_local_override"
            for event in report.get("rule_events", [])
        ),
        "unclassified_removed_rule_entries": sum(
            event.get("status") == "excluded_post_merge_unclassified"
            for event in report.get("rule_events", [])
        ),
        "transformed_local_override_rule_entries": transformed_rule_count,
        "restored_local_rule_entries": restored_local_rule_count,
    })
    report["post_transform_reconciliation"] = {
        "final_plugin": str(final),
        "stages": ["merge", "spotify_integration", "fliggy_integration", "local_overrides"],
        "removed_stale_entries": True,
        "unmatched_final_entries": 0,
        "note": "Entries introduced after merge are attributed to the transformation stage; exact reviewed Rule removals, transforms, and restorations are classified separately so substring-filter mistakes and text-only transformations remain visible.",
    }
    Path(provenance_path).write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, help="plugin immediately after merge")
    parser.add_argument("--after-spotify", required=True, help="plugin after Spotify integration")
    parser.add_argument("--after-fliggy", default=None, help="plugin after Fliggy integration")
    parser.add_argument("--final", required=True, help="final plugin after local overrides")
    parser.add_argument("--provenance", required=True, help="merge-time provenance JSON to reconcile")
    args = parser.parse_args()
    report = reconcile(args.before, args.after_spotify, args.final, args.provenance, args.after_fliggy)
    coverage_rows = sum(len(report.get(key, [])) for key in ("rewrite", "script"))
    coverage_rows += sum(x.get("status") == "included" for x in report.get("rule_events", []))
    print("[provenance-final] final entries=%d, rewrite=%d, script=%d, rule=%d" % (
        coverage_rows, report["summary"]["rewrite_output_entries"],
        report["summary"]["script_output_entries"], report["summary"]["rule_output_entries"]))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Conservative Surge module -> Loon plugin converter."""
from __future__ import annotations
import argparse, json, re, sys
from collections import Counter
from pathlib import Path

SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*$")
META = re.compile(r"^\s*#!([\w-]+)\s*=\s*(.*?)\s*$")
META_KEYS = ("name", "desc", "author", "homepage", "icon", "tag", "date", "version", "loon_version")
PHASE = {"http-request": "request", "http-response": "response"}
KNOWN = {"rule", "url rewrite", "header rewrite", "body rewrite", "script", "mitm"}
IGNORED = {"general", "host", "hostname", "url protocol", "http"}

def split_fields(value):
    out, cur, quote, escaped = [], [], None, False
    for ch in value:
        if escaped: cur.append(ch); escaped = False; continue
        if ch == "\\": cur.append(ch); escaped = True; continue
        if quote:
            cur.append(ch)
            if ch == quote: quote = None
        elif ch == "'" or ch == '"': quote = ch; cur.append(ch)
        elif ch == ",": out.append("".join(cur).strip()); cur = []
        else: cur.append(ch)
    out.append("".join(cur).strip())
    return out

def unquote(s):
    s=s.strip()
    return s[1:-1] if len(s)>1 and s[0]==s[-1] and s[0] in ("'", '"') else s

def regex_literal(pattern):
    pattern=pattern.strip()
    if pattern.startswith("/") and pattern.rfind("/")>0: return pattern
    out=[]; i=0
    while i<len(pattern):
        if pattern[i]=="\\" and i+1<len(pattern): out.append(pattern[i:i+2]); i+=2
        elif pattern[i]=="/": out.append(r"\/"); i+=1
        else: out.append(pattern[i]); i+=1
    return "/"+ "".join(out)+"/"

def has_unclosed_quote(value):
    quote=None; escaped=False
    for ch in value:
        if escaped:
            escaped=False
            continue
        if ch=="\\":
            escaped=True
            continue
        if quote:
            if ch==quote: quote=None
        elif ch in ("\\'", '\\"'):
            quote=ch
    return quote is not None

def convert_script(line):
    if has_unclosed_quote(line): return None,"引号未闭合，停止转换"
    if "=" not in line: return None,"缺少 name = 声明"
    name,rhs=line.split("=",1); name=name.strip(); fields=split_fields(rhs)
    if len(fields)<2: return None,"Script 声明至少需要 type 和 pattern"
    kind=fields[0].strip().lower()
    if kind not in PHASE: return None,f"暂不自动转换 Script 类型 {kind!r}"
    pattern=unquote(fields[1])
    if not pattern: return None,"Script URL pattern 为空"
    opts={}; unsupported=[]; seen_keys=set()
    aliases={"script-path-url":"script-path","requires_body":"requires-body","binary_body_mode":"binary-body-mode"}
    for field in fields[2:]:
        if not field: continue
        if "=" not in field: unsupported.append(field); continue
        key,value=field.split("=",1); key=key.strip().lower(); value=unquote(value)
        canonical_key=aliases.get(key,key)
        if canonical_key in seen_keys:
            return None,f"重复 Script 参数 {canonical_key!r}，为避免静默覆盖而停止转换"
        seen_keys.add(canonical_key)
        if key in {"script-path","script-path-url"}: opts["script"]=value
        elif key in {"timeout","requires-body","requires_body","binary-body-mode","binary_body_mode","tag","argument","enable"}: opts[key]=value
        elif key in {"max-size","engine","ability","script-update-interval","wake-system"}: unsupported.append(f"{key}={value}（无可靠等价字段）")
        else: unsupported.append(f"{key}={value}（未知参数）")
    url=opts.get("script")
    if not url or not re.match(r"^https?://",url,re.I): return None,"缺少有效 HTTP(S) script-path"
    tag=opts.get("tag",name).replace("\\","\\\\").replace('"','\\"')
    url=url.replace("\\","\\\\").replace('"','\\"')
    result=f'{PHASE[kind]} if ${{url}} ~= {regex_literal(pattern)} then script("{url}") with tag="{tag}"'
    if "timeout" in opts:
        if not re.fullmatch(r"\d+(?:\.\d+)?", opts["timeout"]) or float(opts["timeout"]) <= 0:
            unsupported.append(f'timeout={opts["timeout"]}（必须为正数）')
        else:
            result+=f', timeout={opts["timeout"]}'
    for source_key,target_key in (("requires-body","requires_body"),("requires_body","requires_body"),("binary-body-mode","binary_body_mode"),("binary_body_mode","binary_body_mode")):
        if source_key not in opts: continue
        value=opts[source_key].lower()
        if value in {"true","1"}: result+=", "+target_key+"=true"
        elif value not in {"false","0"}: unsupported.append(f"{source_key}={opts[source_key]}（必须为 true/false/1/0）")
    if "argument" in opts:
        argument=opts["argument"].replace("\\","\\\\").replace('"','\\"').replace("\n","\\n").replace("\r","\\r")
        result+=', argument="' + argument + '"'
    if "enable" in opts:
        enable_value=opts["enable"].lower()
        if enable_value in {"true","1"}: result+=", enable=true"
        elif enable_value in {"false","0"}: result+=", enable=false"
        else: unsupported.append(f'enable={opts["enable"]}（必须为 true/false/1/0）')
    return result,"；".join(unsupported) if unsupported else None

def parse(source):
    sections={}; preamble=[]; current=None
    for n,raw in enumerate(source.lstrip("\ufeff").splitlines(),1):
        m=SECTION.match(raw.strip())
        if m: current=m.group(1).strip().lower(); sections.setdefault(current,[]); continue
        if current: sections[current].append((n,raw.rstrip()))
        else: preamble.append(raw.rstrip())
    return sections,preamble

def convert(source,strip_comments=False):
    sections,preamble=parse(source); meta={}; warnings=[]; counts=Counter()
    for n,raw in enumerate(preamble,1):
        m=META.match(raw)
        if m and m.group(1).lower() in META_KEYS:
            meta.setdefault(m.group(1).lower(),m.group(2))
        elif raw.strip() and not raw.lstrip().startswith("#"):
            warnings.append({"line":n,"kind":"unparsed_preamble","message":"区块外存在无法识别的内容，未自动迁移","source":raw.strip()})
    out=[f"#!{k} = {meta[k]}" for k in META_KEYS if k in meta] or ["#!name = Converted Surge Module"]
    out+=["","[Rule]"]
    for n,raw in sections.get("rule",[]):
        s=raw.strip()
        if not s: continue
        if s.startswith("#"):
            if not strip_comments: out.append(raw)
            continue
        out.append(raw); counts["rule"]+=1
        warnings.append({"line":n,"kind":"unverified_passthrough","section":"Rule","message":"Rule 行原样保留，尚未验证该 Surge 规则类型、参数及策略在 Loon 中等价","source":s})
    out+=["","[Rewrite]"]
    for section in ("url rewrite","header rewrite","body rewrite"):
        for n,raw in sections.get(section,[]):
            s=raw.strip()
            if not s: continue
            if s.startswith("#"):
                if not strip_comments: out.append(raw)
                continue
            converted=re.sub(r"(?i)\breject-tinygif\b","reject-img",raw)
            out.append(converted); counts[section.replace(" ","_")]+=1
            if converted!=raw: counts["action_normalization"]+=1
            warnings.append({"line":n,"kind":"unverified_passthrough","section":section,"message":"Rewrite 行仅做有限文本规范化，尚未验证该动作及其参数在 Loon 中等价","source":s})
    out+=["","[Script]"]
    for n,raw in sections.get("script",[]):
        s=raw.strip()
        if not s: continue
        if s.startswith("#"):
            if not strip_comments: out.append(raw)
            continue
        converted,warning=convert_script(s)
        if converted:
            out.append(converted); counts["script_v2"]+=1
            if warning: warnings.append({"line":n,"kind":"script_option","message":warning,"source":s})
        else:
            out.append(f"# UNCONVERTED Surge Script line {n}: {s}")
            warnings.append({"line":n,"kind":"unsupported_script","message":warning,"source":s}); counts["script_unconverted"]+=1
    out+=["","[MITM]"]; hosts=[]
    for n,raw in sections.get("mitm",[]):
        s=raw.strip()
        if not s: continue
        if s.startswith("#"):
            if not strip_comments: out.append(raw)
            continue
        if re.match(r"(?i)^hostname\s*=",s):
            host_value=s.split("=",1)[1].strip()
            host_value=re.sub(r"(?i)^%(?:APPEND|INSERT)%\s*","",host_value)
            hosts.extend(x.strip() for x in host_value.split(",") if x.strip())
        else:
            out.append(raw); warnings.append({"line":n,"kind":"mitm_directive","message":"非 hostname MITM 指令原样保留，请核对 Loon 支持情况","source":s})
    deduped=list(dict.fromkeys(hosts))
    if deduped: out.append("hostname = "+", ".join(deduped))
    counts["mitm_hostnames_input"]=len(hosts); counts["mitm_hostnames_output"]=len(deduped); counts["mitm_duplicates_removed"]=len(hosts)-len(deduped)
    for section,rows in sections.items():
        if section in KNOWN: continue
        for n,raw in rows:
            s=raw.strip()
            if not s or s.startswith("#"): continue
            msg="该区块不属于已实现的 Loon 等价区块，未自动迁移" if section in IGNORED else "未知 Surge 区块，未自动迁移"
            warnings.append({"line":n,"kind":"unsupported_section","section":section,"message":msg,"source":s})
    report={"schema_version":1,"converter":"loon-change-surge2loon","counts":dict(counts),"warnings":warnings,"warning_count":len(warnings),"safe_to_import":not warnings,"notes":["无警告不代表真实设备运行时完全等价。","Rule 与传统 Rewrite 目前采用保守原样保留策略，因此会标记为未经验证，不能视为可直接导入。","未支持区块/脚本类型/参数会进入报告，不会静默丢弃。"]}
    return "\n".join(out).rstrip()+"\n",report

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("-i","--input",required=True); p.add_argument("-o","--output",required=True)
    p.add_argument("--report"); p.add_argument("--strip-comments",action="store_true"); p.add_argument("--strict",action="store_true"); a=p.parse_args(argv)
    try: source=Path(a.input).read_text(encoding="utf-8-sig")
    except (OSError,UnicodeError) as e: print(f"读取输入失败：{e}",file=sys.stderr); return 2
    plugin,report=convert(source,a.strip_comments); Path(a.output).write_text(plugin,encoding="utf-8")
    if a.report: Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"转换完成：{a.output}；警告 {report['warning_count']}")
    for item in report["warnings"]: print(f"[需核对] line {item['line']}: {item['message']}")
    return 1 if a.strict and report["warning_count"] else 0

if __name__=="__main__": raise SystemExit(main())

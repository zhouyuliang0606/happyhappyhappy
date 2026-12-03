"""Judge strategy registry: complex logic stays in testable Python functions."""
from __future__ import annotations

import json
import re
from typing import Callable

from core.models import (
    HttpResp,
    LARGE_ERROR_BYTES,
    RuleSpec,
    is_baseline_near,
    is_html_body,
    is_large_unexpected_error,
    is_same_template,
    is_waf_or_block,
)

StrategyFn = Callable[[HttpResp | None, dict | None, str, dict, list[RuleSpec]], tuple[str, str, str]]
STRATEGIES: dict[str, StrategyFn] = {}

AUTH_DENY_HINTS = ("login", "signin", "unauthorized", "unauthenticated", "forbidden", "请登录", "未登录", "未授权", "无权限")


def strategy(name: str):
    def deco(fn: StrategyFn) -> StrategyFn:
        STRATEGIES[name] = fn
        return fn
    return deco


@strategy("header_required")
def judge_header_required(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """检查响应头是否包含指定安全头（支持 https_only 前置条件与 min_max_age）。"""
    header_name = params["header"].lower()
    display_name = params.get("display_name", params["header"])
    https_only = params.get("https_only", False)

    if r is None:
        return "inconclusive", f"目标不可达或超时，无法确认是否配置 {display_name}", f"尝试访问网站首页（{target}），但连接失败或超时，未收到响应。"

    jump = f"（经重定向最终到达 {r.final_url}）" if r.final_url.rstrip("/") != target.rstrip("/") else ""
    if https_only and r.final_url.startswith("http://"):
        return "not_vuln", f"目标为普通 HTTP 站点，{display_name} 不适用", f"访问网站首页{jump}后，最终页面是未加密的 HTTP 协议，{display_name} 仅适用于 HTTPS 网站。"
    if is_waf_or_block(r):
        return "inconclusive", f"请求被防火墙或服务端拦截（状态码 {r.status}），建议人工在浏览器打开确认", f"访问网站首页{jump}时被防火墙或服务端拦截（状态码 {r.status}），拿不到正常首页响应头。"

    val = r.headers.get(header_name)
    if not val:
        if params.get("require_html_script", False):
            if not is_html_body(r) or b"<script" not in r.body.lower():
                return "not_vuln", f"目标非含脚本的 HTML 页面，{display_name} 不适用", f"访问首页{jump}未发现含脚本的 HTML 页面，{display_name} 检查不适用。"
        reason = params.get("missing_reason", f"响应头缺少 {display_name} 安全配置。")
        summary = f"正常打开了网站首页{jump}（状态码 {r.status}，大小 {len(r.body)} 字节），但在服务器返回的 {len(r.headers)} 个响应头中，找不到 {display_name} 设置。"
        return "confirmed", reason, summary

    return "not_vuln", f"已正确配置 {display_name}", f"正常打开了网站首页{jump}（状态码 {r.status}），服务器已正确返回 {display_name}（{val}）。"


@strategy("body_signature")
def judge_body_signature(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """敏感文件/目录探测：WAF 识别 + 归一化模板排除 + A3 大错误页守卫 + 内容特征匹配。"""
    large_threshold = int(params.get("large_threshold", LARGE_ERROR_BYTES))
    item_name = params.get("item_name", "敏感文件")

    if r is None:
        return "inconclusive", "目标不可达或超时，无法确认是否存在泄露", f"尝试访问 {item_name}（{target}），但连接失败或超时，未收到响应。"
    if is_waf_or_block(r):
        return "inconclusive", f"访问被防火墙或服务端拦截（状态码 {r.status}），不能直接判为安全，建议内网复核", f"尝试访问 {target} 时被防火墙或限流机制拦下（状态码 {r.status}），无法判断文件是否存在。"
    if is_same_template(r, baseline, target):
        msg = f"网站返回了伪装成 200 的“页面不存在”提示（与基准模板一致），未泄露 {item_name}" if r.status == 200 else f"网站返回 {r.status}（与不存在页面基准模板一致），确认不存在 {item_name} 泄露"
        return "not_vuln", msg, f"访问 {target} 返回状态码 {r.status}，与不存在页面基准（base-001）属于同一模板，确认没有泄露。"
    if is_large_unexpected_error(r, baseline, target, threshold=large_threshold):
        return (
            "inconclusive",
            f"返回 {r.status} 但响应体异常（{len(r.body)} 字节，与基准不符或含报错特征），需人工复核",
            f"访问 {target} 返回状态码 {r.status}，大小 {len(r.body)} 字节且与错误基准不符（类型：{r.headers.get('content-type', '未知')}），按安全原则不直接判安全。",
        )
    if r.status in (404, 410):
        return "not_vuln", f"网站直接返回 {r.status}，确认不存在 {item_name} 泄露", f"访问 {target} 时网站直接返回 {r.status}（文件不存在），确认没有泄露。"
    if params.get("reject_html", False) and is_html_body(r):
        return "not_vuln", f"返回内容为 HTML 网页而非 {item_name}，未发现泄露", f"访问 {target} 返回状态码 {r.status}，但内容是普通 HTML 网页（常见于 SPA 兜底页），并非 {item_name}。"
    if is_baseline_near(r, baseline):
        return "inconclusive", "页面大小与错误基准页接近，疑似动态错误页，建议人工确认", f"访问 {target} 返回 {r.status}，大小（{len(r.body)} 字节）与错误基准页非常接近，疑似动态错误页。"

    if r.status == 200:
        prefix = params.get("body_prefix")
        if prefix and r.body[:100].lstrip().startswith(prefix.encode("utf-8")):
            reason = params.get("confirm_reason", f"外部可直接读取 {item_name}。")
            return "confirmed", reason, f"访问 {target} 直接成功（状态码 200），且返回内容匹配 {item_name} 特征（开头为 {prefix}）！"

        min_kv = params.get("min_kv_lines")
        regex_any = params.get("regex_any")
        if min_kv and regex_any:
            kv_lines = [ln for ln in r.body.splitlines() if b"=" in ln and not ln.lstrip().startswith(b"#")]
            if len(kv_lines) >= int(min_kv) and re.search(regex_any.encode("utf-8"), r.body, re.IGNORECASE):
                reason = params.get("confirm_reason", f"外部可直接下载 {item_name}。")
                return "confirmed", reason, f"访问 {target} 直接成功（状态码 200），共发现 {len(kv_lines)} 行键值对配置，且命中敏感关键词！"

    return "inconclusive", f"返回了 {r.status} 但内容不符合 {item_name} 特征，建议人工打开确认", f"访问 {target} 返回了 {r.status}（大小 {len(r.body)} 字节），内容既不符合 {item_name} 特征也不同于错误页，无法自动拍板。"


@strategy("anonymous_json_api")
def judge_anonymous_json_api(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """匿名未授权接口探测：401/403/跳登录 → 安全；归一化模板排除；A3 守卫；非空 JSON 业务数据 → confirmed。"""
    large_threshold = int(params.get("large_threshold", LARGE_ERROR_BYTES))
    deny_hints = tuple(params.get("deny_hints", AUTH_DENY_HINTS))

    if r is None:
        return "inconclusive", "目标不可达或超时，无法完成匿名访问探测", f"不带任何登录凭据尝试访问接口（{target}），但连接失败或超时。"
    if r.status in (401, 403):
        return "not_vuln", f"接口返回 {r.status}，已拒绝匿名访问", f"不带登录凭据访问 {target} 时，网站明确返回 {r.status}（拒绝未授权访问），鉴权已生效。"
    if any(k in r.final_url.lower() for k in ("login", "signin", "sso")):
        return "not_vuln", "未登录访问被自动跳转至登录页，鉴权正常", f"不带登录凭据访问 {target} 时，网站自动跳转到了登录页（{r.final_url}），鉴权已生效。"
    if r.status >= 500 or r.status in (424, 429):
        return "inconclusive", f"服务端返回 {r.status}（限流或异常），无法确认是否需要鉴权", f"不带登录凭据访问 {target} 时，服务端返回异常/限流状态码 {r.status}，无法确认鉴权状态。"
    if is_same_template(r, baseline, target):
        return "not_vuln", f"接口路径不存在（与基线模板一致，返回 {r.status}）", f"不带登录凭据访问 {target} 返回 {r.status}（与不存在页面基准模板一致），未暴露该路径。"
    if is_large_unexpected_error(r, baseline, target, threshold=large_threshold):
        return (
            "inconclusive",
            f"返回 {r.status} 但响应体异常（{len(r.body)} 字节，与基准不符或含报错特征），建议人工核验",
            f"不带登录凭据访问 {target} 返回状态码 {r.status}，响应体 {len(r.body)} 字节且与基准不符（类型：{r.headers.get('content-type', '未知')}），按安全原则不直接判无风险。",
        )
    if r.status in (404, 410):
        return "not_vuln", f"接口路径不存在（返回 {r.status}）", f"不带登录凭据访问 {target} 直接返回 {r.status}（大小 {len(r.body)} 字节），未暴露该路径。"

    if r.status == 200:
        if is_html_body(r):
            return "not_vuln", "返回为 HTML 页面而非业务接口数据", f"访问 {target} 返回了 200，但内容是普通 HTML 页面（类型：{r.headers.get('content-type', 'text/html')}），未直接吐出业务数据。"
        text = r.body.decode("utf-8", errors="replace").strip()
        lower = text.lower()
        if any(h in lower for h in deny_hints):
            return "not_vuln", "响应体明确提示未登录或无权限", f"访问 {target} 虽然状态码是 200，但返回内容明确提示需要登录或无权限，鉴权已生效。"
        try:
            data = json.loads(text)
            if isinstance(data, (dict, list)) and len(data) > 0:
                return (
                    "confirmed",
                    "未携带任何身份凭据即可从敏感接口读取到非空 JSON 业务数据。",
                    f"不带任何 Cookie/Token 访问 {target} 直接返回了 200 和非空 JSON 业务数据（共 {len(r.body)} 字节），疑似缺少登录鉴权！",
                )
        except Exception:
            pass

    return "inconclusive", f"返回 {r.status} 但无法自动区分是公开数据还是未授权业务数据，建议人工核验", f"不带凭据访问 {target} 返回状态码 {r.status}（大小 {len(r.body)} 字节），内容形态不明确，需要人工确认。"


@strategy("negative_control")
def judge_negative_control(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """B3 负样本自检：真实调用已注册的 body_signature 规则复测随机不存在路径，防假通过。"""
    if not baseline:
        return "inconclusive", "未采集基准页，无法验证防误报基线是否正常", "本次未采集不存在页面基准，跳过负样本一致性自检。"
    if r is None:
        return "inconclusive", "负样本请求超时或不可达", f"请求随机不存在路径（{target}）失败或超时，无法完成负样本自检。"

    check_strategies = set(params.get("check_strategies", ["body_signature"]))
    false_positives: list[str] = []
    for rule in all_rules:
        if rule.strategy in check_strategies and rule.strategy in STRATEGIES:
            verdict, _, _ = STRATEGIES[rule.strategy](r, baseline, target, rule.params, all_rules)
            if verdict == "confirmed":
                false_positives.append(rule.id)

    if false_positives:
        names = ", ".join(false_positives)
        return (
            "inconclusive",
            f"负样本自检失败：{names} 在不存在路径上产生误报",
            f"警报：在必然不存在的随机路径（{target}）上，规则 {names} 竟然误报了 confirmed！说明判定逻辑存在严重缺陷，本轮报告不可信。",
        )

    if is_same_template(r, baseline, target):
        return "not_vuln", "负样本自检通过：基线准确且敏感路径判定器零误报", f"我们故意访问了一个必然不存在的随机地址（{target}），网站返回与基准模板（base-001）一致，且经所有敏感路径判定器复测均未误报。"
    if is_baseline_near(r, baseline):
        return "not_vuln", "负样本自检通过：近似基线生效且判定器零误报", f"访问必然不存在的随机地址（{target}）返回状态码 {r.status}，大小与基准接近且判定器均未误报。"
    return "inconclusive", "负样本与基准差异较大，本轮其余结论建议重点复核", f"访问必然不存在的随机地址（{target}）返回了 {r.status}（大小 {len(r.body)} 字节），与基准差异较大，说明目标错误页不稳定。"


STACKTRACE_RE = re.compile(
    rb"(Traceback \(most recent call last\)|at [^\n]{1,120}\.(js|ts|py|java|php|rb|go):\d+|at (com|org|java|javax)\.[A-Za-z0-9_.]+|SQLException|NullPointerException|goroutine \d+|id=\"stacktrace\"|Fatal error:)",
    re.IGNORECASE,
)
DIRLIST_RE = re.compile(rb"(Index of /|listing directory|<ul id=\"files\"|Directory listing for)", re.IGNORECASE)
BACKUP_CTS = ("application/zip", "application/x-gzip", "application/gzip", "application/x-tar", "application/octet-stream", "application/sql")


@strategy("error_stacktrace")
def judge_error_stacktrace(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """检测错误页是否直接泄露服务端代码堆栈或绝对路径。"""
    if r is None:
        return "inconclusive", "目标不可达或超时，无法检查错误页堆栈", f"尝试触发错误页（{target}），但连接失败或超时。"
    m = STACKTRACE_RE.search(r.body[:32768])
    if m:
        snippet = m.group(0).decode("utf-8", errors="replace")[:80]
        return (
            "confirmed",
            f"错误响应直接暴露了服务端代码堆栈或内部路径（命中 `{snippet}`），攻击者可借此摸清框架版本与代码目录结构。",
            f"访问 {target} 返回状态码 {r.status}（大小 {len(r.body)} 字节），响应体中直接暴露了服务端报错堆栈（命中特征：{snippet}）。",
        )
    if is_waf_or_block(r) and r.status != 500:
        return "inconclusive", f"请求被防火墙或限流拦截（状态码 {r.status}），无法确认错误页表现", f"访问 {target} 时被防火墙拦截（状态码 {r.status}）。"
    return "not_vuln", "错误响应未暴露代码堆栈或内部路径", f"访问 {target} 返回状态码 {r.status}，未发现服务端代码堆栈或绝对路径泄露。"


@strategy("cors_check")
def judge_cors_check(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """带恶意 Origin 探测 CORS 配置：回显 Origin + ACAC=true 判 confirmed；仅 ACAO=* 判 inconclusive 提示确认。"""
    evil_origin = params.get("test_origin", "https://evil.example")
    if r is None:
        return "inconclusive", "目标不可达或超时，无法检查跨域配置", f"带伪造来源（Origin: {evil_origin}）访问 {target} 失败或超时。"
    if is_waf_or_block(r):
        return "inconclusive", f"请求被防火墙或服务端拦截（状态码 {r.status}），无法确认 CORS 配置", f"带伪造来源访问 {target} 时被拦截（状态码 {r.status}）。"

    acao = r.headers.get("access-control-allow-origin", "").strip()
    acac = r.headers.get("access-control-allow-credentials", "").strip().lower()
    if not acao:
        return "not_vuln", "未对外开放宽松跨域（未返回 Access-Control-Allow-Origin）", f"带伪造来源 {evil_origin} 访问 {target}，服务器未返回跨域放行头，配置安全。"
    if (acao == evil_origin or acao == "*") and acac == "true":
        return (
            "confirmed",
            f"服务器允许任意恶意网站带登录态跨域读取数据（ACAO={acao}, ACAC=true），存在跨站窃取用户数据风险。",
            f"带伪造来源 {evil_origin} 访问 {target}，服务器竟然同时返回了放行该来源与允许携带凭据（ACAO={acao}, ACAC=true）！",
        )
    if acao == evil_origin:
        return "inconclusive", f"服务器原样回显了任意 Origin（{acao}）但未允许带 Cookie，建议确认该接口是否含敏感信息", f"带伪造来源 {evil_origin} 访问 {target}，服务器原样回显了 Origin，但未返回 ACAC=true。"
    if acao == "*":
        return "inconclusive", "服务器配置了通配跨域（ACAO: *，未带凭据），若仅用于公开只读数据则可接受，建议确认", f"带伪造来源 {evil_origin} 访问 {target}，服务器返回了通配跨域头 Access-Control-Allow-Origin: *（未开启凭据携带）。"
    return "not_vuln", f"跨域白名单已限制为固定域名（{acao}）", f"带伪造来源 {evil_origin} 访问 {target}，服务器仅允许固定域名 {acao}，配置正常。"


@strategy("directory_or_backup")
def judge_directory_or_backup(
    r: HttpResp | None,
    baseline: dict | None,
    target: str,
    params: dict,
    all_rules: list[RuleSpec],
) -> tuple[str, str, str]:
    """检测目录列举或备份压缩包/SQL 文件暴露。"""
    if r is None:
        return "inconclusive", "目标不可达或超时，无法确认备份或目录暴露", f"尝试访问 {target}，但连接失败或超时。"
    if is_waf_or_block(r):
        return "inconclusive", f"访问被防火墙或服务端拦截（状态码 {r.status}），无法确认是否存在备份暴露", f"尝试访问 {target} 时被拦截（状态码 {r.status}）。"
    if is_same_template(r, baseline, target):
        return "not_vuln", f"网站返回 {r.status}（与不存在页面基准模板一致），未发现备份或目录暴露", f"访问 {target} 返回状态码 {r.status}，与不存在页面基准模板一致。"
    if is_large_unexpected_error(r, baseline, target):
        return "inconclusive", f"返回 {r.status} 但响应体异常（{len(r.body)} 字节，与基准不符），建议人工确认", f"访问 {target} 返回 {r.status}，大小 {len(r.body)} 字节且与基准不同。"
    if r.status in (404, 410):
        return "not_vuln", f"网站直接返回 {r.status}，确认路径不存在", f"访问 {target} 直接返回 {r.status}（不存在）。"

    if r.status == 200:
        if DIRLIST_RE.search(r.body[:16384]):
            return (
                "confirmed",
                f"路径 {target} 直接开启了目录浏览（列出了服务器上的文件清单），攻击者可直接下载敏感文档或备份文件。",
                f"访问 {target} 返回状态码 200（大小 {len(r.body)} 字节），页面直接暴露了服务器文件目录列表！",
            )
        ct = r.headers.get("content-type", "").lower()
        if any(bct in ct for bct in BACKUP_CTS) and len(r.body) > 1024:
            return (
                "confirmed",
                f"外部可直接下载备份/压缩文件（类型 `{ct}`，大小 {len(r.body)} 字节），可能导致源码或数据库泄露。",
                f"访问 {target} 返回状态码 200，响应类型为二进制/备份文件（{ct}，{len(r.body)} 字节）！",
            )
        if is_html_body(r):
            return "not_vuln", "返回内容为普通 HTML 页面，未发现目录浏览或备份文件", f"访问 {target} 返回 200 但为普通 HTML 页面，无目录列举特征。"

    return "inconclusive", f"返回 {r.status}（大小 {len(r.body)} 字节），内容形态不明确，建议人工确认", f"访问 {target} 返回 {r.status}，无法自动判断是否为敏感备份文件。"

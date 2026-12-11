"""R694 · 前端九环浏览器走查驱动。

Playwright 开真浏览器打真栈，逐环取**可失败读数**并把截图落进走查目录。
本件只读产品码：不改任何 ``app/**``／``frontend/**``／``deploy/**``，
不建容器，不 rebuild，不 recreate。凭据一律按 env **键名**取，值不落纸。

跑法（Python 侧未装 playwright，用 uv 的一次性环境，不动 ``pyproject.toml``）::

    uv run --no-project --with playwright==1.63.0 python scripts/r694_walkthrough.py \
        --env-file ../企业智脑/deploy/.env.server --rings 1,2,3
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import BrowserContext, Page, sync_playwright  # noqa: E402

from r694_common import (  # noqa: E402
    Ledger,
    env_key,
    epoch,
    is_external,
    register_shot,
    seconds_since,
    stamp,
    wait_for,
)

#: 屏上文案的取样间隔（秒）：进度态与逐帧生长都按这个节拍读。
SAMPLE_S = 0.2
#: 一问的墙上时钟上限：问答档 p95 在册 50.1 s，报告档 85.6 s；本机单跑留到七分钟。
ANSWER_TIMEOUT_S = 420.0

PRIMARY_USER_KEY = "AUTH_USERNAME"
PRIMARY_PASS_KEY = "DEMO_ADMIN_PASSWORD"
SECOND_USER = "dataowner"
SECOND_PASS_KEY = "EB_SEED_OWNER_PASSWORD"
#: 环 7／环 8 的属主账号。首任管理员故意不带部门（见 deploy/workspace-seed.json 的 _comment
#: 与 app/api/v1/data.py 同一条口径），而数据集注册缺省是 internal（2 级，
#: app/storage/datasets.py::DatasetRegistry.register），staff 档位只有 1 级——连自己名下那枚都读不到
#: （app/common/policy.py::authorization_decision 的 clearance_insufficient）。所以「当场出图、当场
#: 导出」这一件事，真环境里做的是部门里的经理档账号，不是没有部门的超级管理员。
ARTIFACT_USER_DEFAULT = "reportowner"
ARTIFACT_PASS_KEY = "EB_SEED_MANAGER_PASSWORD"

#: SSE 取帧器。挂在 fetch 上，把 ``text/event-stream`` 的响应 tee 一份自己解析；
#: 交给产品码的那一份一字不动，所以屏上走的还是产品自己的解析腿。
SSE_TAP = """
(() => {
  const streams = [];
  window.__r694 = { streams };
  const orig = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const asked = typeof args[0] === 'string' ? args[0] : (args[0] && args[0].url) || '';
    const resp = await orig(...args);
    try {
      const ct = (resp.headers && resp.headers.get('content-type')) || '';
      if (ct.indexOf('text/event-stream') >= 0 && resp.body) {
        const rec = {
          url: resp.url || asked, status: resp.status, startedAt: Date.now(),
          endedAt: null, closed: false, frames: [], error: null,
        };
        streams.push(rec);
        const [keep, tap] = resp.body.tee();
        const reader = tap.getReader();
        const decoder = new TextDecoder();
        let rest = '';
        const pump = async () => {
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            rest += decoder.decode(value, { stream: true });
            let cut;
            while ((cut = rest.indexOf('\\n\\n')) >= 0) {
              const block = rest.slice(0, cut);
              rest = rest.slice(cut + 2);
              let name = '', payload = '';
              for (const line of block.split('\\n')) {
                if (line.indexOf('event:') === 0) name = line.slice(6).trim();
                else if (line.indexOf('data:') === 0) payload += line.slice(5).trim();
              }
              let seq = null, chars = null;
              try {
                const j = JSON.parse(payload);
                seq = typeof j.sequence === 'number' ? j.sequence : null;
                chars = typeof j.content === 'string' ? j.content.length : null;
              } catch (e) { /* 非 JSON 帧只记名字 */ }
              rec.frames.push({ t: Date.now(), event: name, sequence: seq, chars: chars, bytes: block.length });
            }
          }
          rec.closed = true;
          rec.endedAt = Date.now();
        };
        pump().catch((e) => { rec.error = String(e); rec.closed = true; rec.endedAt = Date.now(); });
        return new Response(keep, {
          status: resp.status, statusText: resp.statusText, headers: resp.headers,
        });
      }
    } catch (e) { window.__r694.tapError = String(e); }
    return resp;
  };
})();
"""

#: 屏上「最新那一气泡」的正文长度与来源卡枚数——逐帧生长的 DOM 侧凭据。
BUBBLE_PROBE = """
() => {
  const bubbles = Array.from(document.querySelectorAll('.msg-bubble-wrap'));
  const last = bubbles[bubbles.length - 1] || null;
  const content = last ? (last.querySelector('.msg-content') || {}).textContent || '' : '';
  return {
    bubbles: bubbles.length,
    chars: content.length,
    sources: document.querySelectorAll('[data-testid=source-card]').length,
    steps: document.querySelectorAll('.steps-bar .step-card').length,
    // B19：牌子上的字本身。只数枚数量不出「档位说不用算数、牌子说分析了数据」这一格。
    step_labels: (() => {
      const wraps = document.querySelectorAll('.msg-bubble-wrap');
      const last = wraps[wraps.length - 1] || null;
      return last ? Array.from(last.querySelectorAll('.steps-bar .step-card'))
                  .map((e) => (e.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 60)) : [];
    })(),
    // 只数「真解码出来的那张图」：.chart-card 在取字节失败时照样挂在屏上（ChartViewer 的
    // 错误脸），按元素数判「屏上有图」会把裂图算成货——10-07 那枚假绿就是这么来的。
    charts: Array.from(document.querySelectorAll('img.chart-img'))
                .filter((i) => i.complete && i.naturalWidth > 0).length,
    chart_cards: document.querySelectorAll('.chart-card').length,
    hitlCard: document.querySelectorAll('[data-testid=hitl-approve-chat]').length,
    faces: Array.from(document.querySelectorAll('[data-testid=runtime-face]')).map((e) => e.textContent.trim().slice(0, 120)),
  };
}
"""

#: 工作台正文卡片的取样范围：只在工作区里挑矩形完整落在视口内的卡片。
CARD_JS = """
() => {
  const scope = document.querySelector('[data-testid=workspace]') || document.body;
  const out = [];
  for (const sel of ['.reference-kpi', '.reference-card', '.panel-card']) {
    for (const el of scope.querySelectorAll(sel)) {
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      if (r.width < 40 || r.height < 24) continue;
      if (r.y < 0 || r.bottom > innerHeight || r.x < 0 || r.right > innerWidth) continue;
      out.push({
        sel, tag: el.tagName.toLowerCase(), cls: String(el.className),
        testid: el.getAttribute('data-testid') || '',
        selfBg: cs.backgroundColor, selfImage: cs.backgroundImage.slice(0, 150),
        backdrop: cs.backdropFilter,
        rect: {x: Math.round(r.x), y: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height)},
      });
      if (out.length >= 8) return out;
    }
  }
  return out;
}
"""

#: 把背景美术层显／隐各拍一枚矩形，两态像素差＝「透底」多少（通道尺度 0–255）。
ART_TOGGLE_JS = """
(on) => {
  const layers = Array.from(document.querySelectorAll('.app-bg__art'));
  for (const el of layers) el.style.display = on ? 'none' : '';
  return layers.length;
}
"""

#: 判据「正文卡片实心不透底」的数值线：像素均差超过这一格即判未达。
BLEED_MEAN_LIMIT = 6.0

#: 产品自己的 API 前缀；少了这一格，`http://localhost/documents` 只会撞上 SPA 回落页。
API_PREFIX = "/api/v1"

#: 输入框迟迟不松开时取一枚屏面探针：只读数，不重试，不改任何东西。
BLOCKED_PROBE_JS = r"""
() => {
  const flag = (sel) => { const n = document.querySelector(sel); return n ? { present: 1, disabled: !!n.disabled, readOnly: !!n.readOnly } : { present: 0 }; };
  return {
    chat_input: flag('[data-testid=chat-input]'),
    chat_send: flag('[data-testid=chat-send]'),
    streams_open: (window.__r694.streams || []).filter((s) => !s.closed).length,
    streams_total: (window.__r694.streams || []).length,
    chat_note: (() => { const n = document.querySelector('[data-testid=chat-note]'); return n ? n.innerText.trim().slice(0, 200) : null; })(),
    hitl_cards: document.querySelectorAll('[data-testid=hitl-approve-chat]').length,
    msg_rows: document.querySelectorAll('.msg-row').length,
  };
}
"""

#: 审批屏那一列是异步读的：给它这么久落定，再判「今天没有待批」。
PENDING_SETTLE_S = 25.0

#: 点了批准或驳回之后，等那一行从待批列里退出来给多久。
DECIDE_WAIT_S = 90.0

#: 批准后等产物登记上来的上限：出图与出报告各自都要穿过模型与绘图两腿。
ARTIFACT_WAIT_S = 150.0

#: 现读后端日志往回看多少分钟（只读日志，不改任何东西）。
LOG_LOOKBACK_MIN = 45


def _artifact_ids(reading: dict[str, Any]) -> set[str]:
    """本轮开工前已在位的产物 id：排旧件只认这个，不再拿台账里的陈件当本轮的货。"""
    ids: set[str] = set()
    for row in (reading or {}).get("rows") or []:
        key = row.get("artifact_id") or row.get("id")
        if key:
            ids.add(str(key))
    return ids


class Walk:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.out = Path(args.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.ledger = Ledger(self.out / "ledger.json", fresh=bool(getattr(args, "fresh", False)))
        self.ledger.set_root("started_at", stamp())
        self.ledger.set_root("base_url", args.base_url)
        self.ledger.set_root("origin_host", urlparse(args.base_url).hostname)
        self.ledger.set_root("fixture", str(args.fixture))
        self.ledger.set_root("fixture_bytes", Path(args.fixture).stat().st_size)
        self.ledger.set_root("fixture_source", str(getattr(args, "fixture_source", "") or args.fixture))
        self.ledger.set_root("credential_key_names", {
            "primary": [PRIMARY_USER_KEY, PRIMARY_PASS_KEY],
            "secondary": [SECOND_USER, SECOND_PASS_KEY],
        })
        self.pw = None
        self.browser = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.requests: list[str] = []
        self.state: dict[str, Any] = {}
        #: 此刻 self.page 背后是哪一枚账号：primary＝主账号，artifact＝属主账号，""＝还没登录。
        self.principal = ""
        #: 本轮编号：同一枚问句第二次问会命中答案缓存，缓存那一发只给一帧，量不到逐帧长出。
        self.nonce = time.strftime("%H%M%S")

    # ---------------------------------------------------------------- 生命周期
    def __enter__(self) -> "Walk":
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        return self

    def __exit__(self, *exc: Any) -> None:
        try:
            if self.context:
                self.context.close()
        finally:
            if self.browser:
                self.browser.close()
            if self.pw:
                self.pw.stop()

    # ------------------------------------------------------------------ 工具台
    def open_page(self, width: int = 1440, height: int = 900) -> Page:
        """开一枚独立 context（独立 localStorage），只把页面摆好，不登录。"""
        context = self.browser.new_context(viewport={"width": width, "height": height})
        context.add_init_script(SSE_TAP)
        page = context.new_page()
        seen: list[str] = []
        page.on("request", lambda r: seen.append(r.url))
        page.on("requestfailed", lambda r: seen.append("FAILED " + r.url))
        page.context.__setattr__("r694_requests", seen)
        return page

    def new_principal(self, username: str, password: str, width: int = 1440, height: int = 900) -> Page:
        """开一枚新的身份并登录到同一台栈。"""
        page = self.open_page(width, height)
        self._login(page, username, password)
        self.state["last_seen_requests"] = list(page.context.r694_requests)
        return page

    def _login(self, page: Page, username: str, password: str) -> None:
        page.goto(self.args.base_url, wait_until="load")
        page.wait_for_selector("[data-testid=login-page]", timeout=20000)
        page.fill("[data-testid=login-username]", username)
        page.fill("[data-testid=login-password]", password)
        page.click("[data-testid=login-submit]")
        page.wait_for_selector("[data-testid=sidebar]", timeout=30000)
        page.wait_for_timeout(600)

    def open_screen(self, nav_testid: str, wait_testid: str) -> None:
        assert self.page is not None
        self.page.click("[data-testid=%s]" % nav_testid)
        self.page.wait_for_selector("[data-testid=%s]" % wait_testid, timeout=20000)
        self.page.wait_for_timeout(500)

    def api(self, path: str) -> Any:
        """在浏览器里带着产品自己的 token 打一次 GET：读数出自屏所在的那条腿。"""
        assert self.page is not None
        parsed = urlparse(self.args.base_url)
        root = "%s://%s" % (parsed.scheme, parsed.netloc)
        return self.page.evaluate(
            """async (p) => {
                const token = localStorage.getItem('eb_token') || '';
                const r = await fetch(p, { headers: { Authorization: 'Bearer ' + token } });
                return { status: r.status, body: await r.json().catch(() => null) };
            }""",
            root + API_PREFIX + path,
        )

    def shot(self, name: str, **kwargs: Any) -> dict[str, Any]:
        assert self.page is not None
        return register_shot(self.page, self.out, name, **kwargs)

    def question(self, text: str) -> str:
        """把问句钉成本轮唯一的一发：缓存命中路径只交一帧，逐帧生长就没得量了。"""
        return "%s（走查编号 %s）" % (text, self.nonce)

    def finish(self, ring: int, title: str, status: str, readings: dict[str, Any], shots: list[dict[str, Any]], note: str = "") -> None:
        readings.setdefault("principal", self.principal or "未登录")
        self.ledger.record("rings", {
            "ring": ring,
            "title": title,
            "status": status,
            "readings": readings,
            "shots": shots,
            "note": note,
        })
        print("[ring %s] %s -> %s" % (ring, title, status))

    # ------------------------------------------------------------------ 实心度
    def _card_solidity(self, page: Page, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """实心度读数取自屏上像素，不取自样式声明：声明可以写错，两张图不能。

        同一枚矩形在背景美术层「显」与「隐」两态各拍一次，两态逐通道绝对差取回：
        均差越小＝卡片越实心（背景美术透不上来）。
        """
        import io

        from PIL import Image, ImageChops

        out: list[dict[str, Any]] = []
        for cand in cards[:4]:
            clip = dict(cand["rect"])
            over = page.screenshot(clip=clip, animations="disabled")
            hidden = page.evaluate(ART_TOGGLE_JS, True)
            under = page.screenshot(clip=clip, animations="disabled")
            page.evaluate(ART_TOGGLE_JS, False)
            left = Image.open(io.BytesIO(over)).convert("RGB")
            right = Image.open(io.BytesIO(under)).convert("RGB")
            if left.size != right.size:
                right = right.resize(left.size)
            delta = ImageChops.difference(left, right)
            hist = delta.histogram()
            pixels = left.size[0] * left.size[1]
            summed = sum(sum(hist[ch * 256 + k] * k for k in range(256)) for ch in range(3))
            out.append({
                "sel": cand["sel"],
                "cls": cand["cls"],
                "testid": cand["testid"],
                "rect": clip,
                "self_bg": cand["selfBg"],
                "self_image": cand["selfImage"],
                "art_layers_toggled": hidden,
                "bleed_mean_delta": round(summed / float(pixels * 3), 3),
                "bleed_max_delta": max(ext[1] for ext in delta.getextrema()),
            })
        return out

    # --------------------------------------------------------------------- 环
    def ring1(self) -> None:
        page = self.open_page()
        self.context = page.context
        self.page = page
        page.goto(self.args.base_url, wait_until="load")
        page.wait_for_selector("[data-testid=login-page]", timeout=20000)
        page.wait_for_timeout(1200)
        requests = list(page.context.r694_requests)
        external = [u for u in requests if is_external(u)]
        font_hosts = [u for u in requests if "googleapis" in u or "gstatic" in u]
        art = page.eval_on_selector(
            ".login-bg__art",
            "el => ({ backgroundImage: getComputedStyle(el).backgroundImage, display: getComputedStyle(el).display })",
        )
        readings = {
            "requests_total": len(requests),
            "requests_external": external,
            "requests_font_cdn": font_hosts,
            "login_page_present": page.locator("[data-testid=login-page]").count(),
            "globe_art_layer": art,
            "document_fonts_status": page.evaluate("() => document.fonts.status"),
            "body_chars": page.evaluate("() => document.body.innerText.replace(/\\s+/g,' ').length"),
            "visible_cards": page.locator("[data-testid=login-panel]").count(),
            "white_screen_guard": page.evaluate(
                "() => document.querySelectorAll('body *').length"
            ),
        }
        status = "达" if (not external and not font_hosts and art["backgroundImage"].find("url") >= 0 and readings["body_chars"] > 40) else "未达"
        shots = [self.shot("r694-r1-login-1440.png")]
        self.finish(1, "登录页", status, readings, shots)

    def ring2(self) -> None:
        """环 2 接在环 1 同一枚 context 上：登录动作本身就是要验的那一格。"""
        page = self.page
        assert page is not None
        login_started = epoch()
        self._login(
            page,
            env_key(self.args.env_file, PRIMARY_USER_KEY),
            env_key(self.args.env_file, PRIMARY_PASS_KEY),
        )
        self.principal = "primary"
        login_elapsed = seconds_since(login_started)
        layers = page.eval_on_selector_all(
            "div.app-bg > *",
            "els => els.map(e => ({ cls: e.className, ariaHidden: e.getAttribute('aria-hidden'), "
            "display: getComputedStyle(e).display, bg: getComputedStyle(e).backgroundImage.slice(0, 60) }))",
        )
        wrap = page.eval_on_selector(
            "div.app-bg",
            "el => ({ cls: el.className, ariaHidden: el.getAttribute('aria-hidden') })",
        )
        #: 13:04 现读（环 2 未达，body_cards=[]）：容器刚 recreate，工作台的数据还没回来，首屏
        #: 一枚卡都还没落位，量具读空 ⇒ 把「采样采在冷启动空档」判成了产品坏。给它一枚有上限的
        #: 等待：只等卡片出现，不替判据放宽「完整在视口内」那条几何规矩；等满 15 s 仍空就照原样
        #: 交回空读数——那种未达才是真的未达。
        from playwright.sync_api import TimeoutError as WalkTimeoutError

        cards_started = epoch()
        try:
            page.wait_for_selector(".reference-kpi, .reference-card, .panel-card", timeout=15000)
        except WalkTimeoutError:
            pass
        cards_waited = seconds_since(cards_started)
        page.wait_for_timeout(600)
        first_screen_cards = page.evaluate(CARD_JS)
        solidity = self._card_solidity(page, first_screen_cards)
        first_screen_count = len(solidity)
        # 首屏只躺得下 KPI 那一排，正文卡（reference-card）在更下面：滚进视口再测一批。
        page.evaluate(
            "() => { const el = document.querySelector('[data-testid=dashboard-risk-card]');"
            " if (el) el.scrollIntoView({block: 'center'}); }"
        )
        page.wait_for_timeout(400)
        lower = page.evaluate(CARD_JS)
        solidity += self._card_solidity(page, lower)
        readings = {
            "login_elapsed_s": login_elapsed,
            "cards_waited_s": round(cards_waited, 3),
            "app_bg_wrapper": wrap,
            "app_bg_layers": layers,
            "layer_count": len(layers),
            "expected_layer_names": ["app-bg__base", "app-bg__art", "app-bg__grid", "app-bg__scrim"],
            "layer_names_seen": [lay["cls"] for lay in layers],
            "body_cards": first_screen_cards,
            "art_bleed": solidity,
            "art_bleed_first_screen": solidity[:first_screen_count],
            "art_bleed_after_scroll": solidity[first_screen_count:],
            "user_shown": page.evaluate("() => localStorage.getItem('eb_user')"),
            "role_shown": page.evaluate("() => localStorage.getItem('eb_role')"),
        }
        names = [lay["cls"] for lay in layers]
        needed = readings["expected_layer_names"]
        layers_ok = all(any(n in name for name in names) for n in needed)
        bleed_ok = bool(solidity) and all(s["bleed_mean_delta"] <= BLEED_MEAN_LIMIT for s in solidity)
        readings["bleed_mean_limit"] = BLEED_MEAN_LIMIT
        readings["bleed_worst_mean"] = max([s["bleed_mean_delta"] for s in solidity], default=None)
        status = "达" if (layers_ok and wrap["ariaHidden"] == "true" and bleed_ok) else "未达"
        shots = [self.shot("r694-r2-workbench-1440.png")]
        page.set_viewport_size({"width": 760, "height": 1024})
        page.wait_for_timeout(700)
        readings["viewport_760_workspace_chars"] = page.evaluate(
            "() => (document.querySelector('[data-testid=workspace]') || {}).innerText ? document.querySelector('[data-testid=workspace]').innerText.length : 0"
        )
        shots.append(self.shot("r694-r2-workbench-760.png"))
        self.finish(2, "登录成功进工作台", status, readings, shots)

    def ring3(self) -> None:
        assert self.page is not None
        page = self.page
        upload_principal = None
        # An admin without a registered department may manage the catalog but
        # cannot assign an uploaded file to a business scope.  Exercise upload
        # with the already configured department-bound employee in that case.
        if not page.evaluate("() => !!localStorage.getItem('eb_department')"):
            upload_principal = (self.page, self.context, self.principal)
            page = self.new_principal(SECOND_USER, env_key(self.args.env_file, SECOND_PASS_KEY))
            self.page, self.context, self.principal = page, page.context, "secondary"
        page.set_viewport_size({"width": 1440, "height": 900})
        self.open_screen("nav-feed", "documents-panel")
        fixture = Path(self.args.fixture)
        # 上一笔走查没复原时，同名档只会开出新版本，计数不按 +1 走——先现读这一格，别让它冒充回归。
        pre_existing = page.locator("[data-testid=doc-row]").filter(has_text=fixture.name).count()
        before = self._doc_counts()
        shots = [self.shot("r694-r3-upload-before.png")]
        page.set_input_files("[data-testid=document-upload-input]", str(fixture))
        states = []
        deadline = time.time() + 60
        while time.time() < deadline:
            line = page.evaluate(
                """() => {
                    const items = Array.from(document.querySelectorAll('.upload-item'));
                    return items.map(e => ({ cls: e.className, msg: (e.querySelector('.up-msg') || {}).textContent || '',
                                             phase: (e.querySelector('[data-testid=upload-item-classification]') || {}).textContent || '' }));
                }"""
            )
            sig = json.dumps(line, ensure_ascii=False, sort_keys=True)
            if not states or states[-1]["sig"] != sig:
                states.append({"at": epoch(), "t_s": None, "sig": sig, "items": line})
            row = page.locator("[data-testid=doc-row]").filter(has_text=fixture.name)
            if row.count() and _row_is_retrievable(row.first.inner_text()):
                break
            time.sleep(SAMPLE_S)
        for s in states:
            s["t_s"] = round(s["at"] - states[0]["at"], 3)
        mid_shot = self.shot("r694-r3-upload-progress.png")
        retried = wait_for(lambda: page.locator("[data-testid=doc-row]").filter(has_text=fixture.name).count() > 0, 90)
        row_text = ""
        if retried:
            row_text = page.locator("[data-testid=doc-row]").filter(has_text=fixture.name).first.inner_text()
        after = self._doc_counts()
        shots.append(mid_shot)
        shots.append(self.shot("r694-r3-upload-after.png"))
        readings = {
            "fixture_name": fixture.name,
            "fixture_bytes": fixture.stat().st_size,
            "fixture_already_in_corpus_before_upload": pre_existing,
            "tile_source": "喂料面板标题栏 .panel-hd-left .badge（docs.length）",
            "counts_before": before,
            "counts_after": after,
            "count_delta": (after.get("tile") or 0) - (before.get("tile") or 0) if after.get("tile") is not None and before.get("tile") is not None else None,
            "upload_state_transitions": [
                {"t_s": s["t_s"], "items": s["items"]} for s in states
            ],
            "row_text_after": row_text.replace("\n", " | "),
            "row_present": bool(retried),
        }
        status = "达" if (
            pre_existing == 0
            and readings["count_delta"] == 1
            and _row_is_retrievable(row_text)
            and len(readings["upload_state_transitions"]) >= 1
        ) else "未达"
        self.state["uploaded"] = fixture.name
        self.finish(3, "上传文档", status, readings, shots)
        if upload_principal is not None:
            self.page, self.context, self.principal = upload_principal
            self.page.set_viewport_size({"width": 1440, "height": 900})
            page.context.close()

    def _doc_counts(self) -> dict[str, Any]:
        assert self.page is not None
        self.page.wait_for_function(
            r"""() => {
                const badge = document.querySelector('[data-testid=documents-panel] .panel-hd-left .badge');
                return badge && /^\d+$/.test(badge.textContent.trim());
            }""", timeout=15000,
        )
        tile = self.page.evaluate(
            "() => { const b = document.querySelector("
            "'[data-testid=documents-panel] .panel-hd-left .badge');"
            " return b ? Number(b.textContent.trim()) : null; }"
        )
        rows = self.page.locator("[data-testid=doc-row]").count()
        api = self.api("/documents")
        listed = api["body"].get("documents") if isinstance(api["body"], dict) else None
        return {
            "tile": tile,
            "rows_rendered": rows,
            "api_status": api["status"],
            "api_document_count": len(listed) if isinstance(listed, list) else None,
        }

    def ring4(self) -> None:
        assert self.page is not None
        page = self.page
        name = self.args.fixture_name or self.state.get("uploaded") or Path(self.args.fixture).name
        self.open_screen("nav-feed", "documents-panel")
        page.wait_for_timeout(800)
        row = page.locator("[data-testid=doc-row]").filter(has_text=name)
        present = row.count() > 0
        fields = {}
        if present:
            fields = row.first.evaluate(
                """el => {
                    const grab = (sel) => { const n = el.querySelector(sel); return n ? n.textContent.trim() : null; };
                    return {
                        filename: grab('.doc-name') || el.innerText.split('\\n')[0],
                        statusWord: grab('[data-testid=doc-retrieval]') || grab('[data-testid=doc-index-status]'),
                        truth: grab('[data-testid=doc-row-truth]'),
                        indexStatus: grab('[data-testid=doc-index-status]'),
                        classification: grab('.doc-class') || grab('[data-testid=doc-class]'),
                        controls: Array.from(el.querySelectorAll('button')).map(b => b.getAttribute('data-testid') || b.innerText.trim()).filter(Boolean),
                        rawText: el.innerText.replace(/\\n+/g, ' | '),
                    };
                }"""
            )
        catalog = self.api("/documents/catalog")
        catalog_row = None
        if isinstance(catalog["body"], dict):
            entries = catalog["body"].get("catalog") or catalog["body"].get("documents") or catalog["body"].get("items") or []
            if isinstance(entries, list):
                for entry in entries:
                    blob = json.dumps(entry, ensure_ascii=False)
                    if name and name in blob:
                        catalog_row = entry
                        break
        readings = {
            "row_present": present,
            "row_fields": fields,
            "catalog_api_status": catalog["status"],
            "catalog_keys": sorted(list(catalog_row.keys())) if isinstance(catalog_row, dict) else None,
            "catalog_row": catalog_row,
            "catalog_top_level_keys": sorted(list(catalog["body"].keys())) if isinstance(catalog["body"], dict) else None,
        }
        shots = [self.shot("r694-r4-catalog.png")]
        status = "达" if (present and fields.get("truth") and catalog_row) else "未达"
        self.finish(4, "文档列表／状态", status, readings, shots)

    # ------------------------------------------------------------- 问答三兄弟
    def _pick_table(self, page: Page, wanted: str) -> None:
        """选一张数据表：清单是 lazy 的，伸手（focus／改选／点重读）才发那一枪。

        读数把「屏上选项名册」与「最终选中那一枚」都记下来；wanted 匹配不到时
        取第一枚真实选项，并把这一格照记，不冒充命中。
        """
        select = page.locator("[data-testid=chat-data-table-select]")
        choice: dict[str, Any] = {"wanted": wanted, "select_present": select.count()}
        if not select.count():
            self.state["table_choice"] = choice
            return
        select.first.scroll_into_view_if_needed()
        select.first.focus()
        page.wait_for_timeout(600)
        if page.locator("[data-testid=chat-data-table-reload]").count():
            page.click("[data-testid=chat-data-table-reload]")
            page.wait_for_timeout(2000)
        labels = select.first.evaluate(
            "el => Array.from(el.options).map(o => (o.textContent || '').trim()).filter(Boolean)"
        )
        real = [x for x in labels if x != "不指定"]
        hit = next((x for x in real if wanted in x), real[0] if real else None)
        if hit:
            select.first.select_option(label=hit)
            page.wait_for_timeout(400)
        choice.update({
            "options_on_screen": labels,
            "chosen": hit,
            "picker_face": (page.locator("[data-testid=chat-data-table-face]").first.inner_text()
                            if page.locator("[data-testid=chat-data-table-face]").count() else None),
        })
        self.state["table_choice"] = choice

    def _stream_frames(self, page: Page) -> list[dict[str, Any]]:
        """取帧器里那几段流的逐帧账（事件名、序号、每帧字符数、到达毫秒）。"""
        return page.evaluate(
            """() => window.__r694.streams.map(s => ({
                    url: s.url, status: s.status, startedAt: s.startedAt, endedAt: s.endedAt,
                    closed: s.closed, error: s.error,
                    frames: s.frames.map(f => ({ t: f.t, event: f.event, sequence: f.sequence, chars: f.chars }))
                }))"""
        )

    def ask(self, question: str, approve_in_chat: bool = True, table: str | None = None, lane: str | None = None) -> dict[str, Any]:
        """在「问一句」里用真键盘问一句，取帧账、生长曲线、来源卡与 HITL 牌。

        屏上正文这一腿今天要先刷新一次才画得出来（见纸「缺陷清单」缺陷 #1），
        所以两态分开取：帧账与 live 屏面在刷新之前拿，屏上正文/来源卡/图在刷新之后拿，
        两态之间的差别本身也是读数，不许并成一格冒充「屏上一直有」。
        """
        assert self.page is not None
        page = self.page
        if table or lane:
            settings = page.locator("details.analysis-input-settings")
            if settings.count() and settings.first.get_attribute("open") is None:
                settings.first.locator("summary").click()
            if lane:
                lane_value = {"问答档": "qa", "分析档": "analysis", "报告档": "report"}.get(lane, lane)
                page.locator("#chat-lane-select").scroll_into_view_if_needed()
                page.select_option("#chat-lane-select", value=lane_value)
            if table:
                self._pick_table(page, table)
        # 上一发还在飞的时候输入框是 disabled：先等它自己松开，别把「按不动」记成「走不下去」。
        input_wait_started = epoch()
        field = page.locator("[data-testid=chat-input]")
        unlocked = wait_for(lambda: field.count() > 0 and field.first.is_enabled(), ANSWER_TIMEOUT_S, poll_s=1.0)
        input_wait_s = seconds_since(input_wait_started)
        if not unlocked:
            return {
                "question": question,
                "asked": False,
                "blocked_probe": page.evaluate(BLOCKED_PROBE_JS),
                "blocked_reason": "输入框在 %s s 内没有松开（上一发仍未落地）" % round(input_wait_s, 1),
                "input_wait_s": input_wait_s,
                "streams": [], "frame_count_total": 0, "text_frame_count": 0,
                "answer_chars_from_frames": 0, "final_chars": 0, "sources_cards": 0,
                "steps_cards": 0, "charts_on_screen": 0, "runtime_faces": [],
                "rows_live_before_reload": page.locator(".msg-row").count(),
                "reloaded_to_read_screen": False, "sequence_monotonic": None,
                "sequence_first_last": [], "mid_shot": None, "hitl": {},
                "growth_samples": [], "growth_sample_count": 0,
            }
        page.click("[data-testid=chat-input]")
        page.keyboard.type(question, delay=18)
        started = epoch()
        # 取帧器是跨轮累积的：不清掉上一轮那几段，第一枚取样就会把旧帧当「本轮已闭」判错。
        page.evaluate("() => { window.__r694.streams.length = 0; }")
        page.click("[data-testid=chat-send]")
        samples: list[dict[str, Any]] = []
        mid_shot: dict[str, Any] | None = None
        stream_done = False
        deadline = started + ANSWER_TIMEOUT_S
        while time.time() < deadline:
            probe = page.evaluate(BUBBLE_PROBE)
            streams = page.evaluate(
                "() => window.__r694.streams.map(s => ({closed: s.closed, frames: s.frames.length}))"
            )
            frame_total = sum(s["frames"] for s in streams) if streams else 0
            samples.append({"t_s": round(time.time() - started, 3), "frames": frame_total, **probe})
            stream_done = bool(streams) and all(s["closed"] for s in streams)
            hitl = page.locator("[data-testid=hitl-approve-chat]").count()
            slot = self.state.get("mid_shot_slot")
            if mid_shot is None and slot and frame_total >= 3 and not stream_done:
                mid_shot = self.shot("r694-%s-stream-mid.png" % slot)
            if stream_done and (probe["chars"] > 0 or hitl or frame_total >= 2):
                break
            time.sleep(SAMPLE_S)
        frames = self._stream_frames(page)
        rows_live = page.locator(".msg-row").count()
        decision: dict[str, Any] = {
            "hitl_seen_before_decision": page.locator("[data-testid=hitl-approve-chat]").count(),
        }
        if approve_in_chat and decision["hitl_seen_before_decision"]:
            page.click("[data-testid=hitl-approve-chat]")
            decision["resumed_samples"] = self._wait_after_resume(started)
            frames = self._stream_frames(page)
        reloaded = False
        if not page.locator(".msg-row").count():
            page.reload(wait_until="load")
            page.wait_for_selector("[data-testid=chat-panel]", timeout=20000)
            page.wait_for_timeout(1500)
            reloaded = True
        screen = page.evaluate(BUBBLE_PROBE)
        text_frames = [f for s in frames for f in s["frames"] if f["event"] == "text"]
        stamps = [f["t"] for s in frames for f in s["frames"]]
        t0 = min(stamps) if stamps else 0
        readings = {
            "question": question,
            "asked": True,
            "input_wait_s": input_wait_s,
            "asked_at": stamp(),
            "started_epoch_s": round(started, 3),
            "finished_epoch_s": round(time.time(), 3),
            "elapsed_s": seconds_since(started),
            "streams": [
                {
                    "url": s["url"],
                    "http_status": s["status"],
                    "closed": s["closed"],
                    "started_ms": s["startedAt"],
                    "ended_ms": s["endedAt"],
                    "duration_s": round(((s["endedAt"] or 0) - s["startedAt"]) / 1000.0, 3) if s["endedAt"] else None,
                    "frame_count": len(s["frames"]),
                    "event_names": _ordered(f["event"] for f in s["frames"]),
                    "sequences": [f["sequence"] for f in s["frames"] if f["sequence"] is not None],
                    "frames_raw": s["frames"][:400],
                }
                for s in frames
            ],
            "text_frame_count": len(text_frames),
            "text_frame_curve": [
                {"ms": f["t"] - t0, "chars": f["chars"]} for f in text_frames[:80]
            ],
            "answer_chars_from_frames": sum(f["chars"] or 0 for f in text_frames),
            "growth_samples": samples[-120:],
            "growth_sample_count": len(samples),
            "distinct_frame_counts": _ordered(sample["frames"] for sample in samples),
            "distinct_screen_lengths": _ordered(sample["chars"] for sample in samples),
            "rows_live_before_reload": rows_live,
            "reloaded_to_read_screen": reloaded,
            "screen_probe": screen,
            "final_chars": screen["chars"],
            "sources_cards": screen["sources"],
            "steps_cards": screen["steps"],
            "steps_labels": screen.get("step_labels", []),
            "charts_on_screen": screen["charts"],
            "chart_cards_on_screen": screen["chart_cards"],
            "runtime_faces": screen["faces"],
            "hitl": decision,
        }
        seq_all = [q for s in readings["streams"] for q in s["sequences"]]
        readings["sequence_monotonic"] = all(b > a for a, b in zip(seq_all, seq_all[1:])) if len(seq_all) > 1 else None
        readings["sequence_first_last"] = [seq_all[0], seq_all[-1]] if seq_all else []
        readings["frame_count_total"] = sum(s["frame_count"] for s in readings["streams"])
        readings["mid_shot"] = mid_shot
        return readings

    def _wait_after_resume(self, started: float) -> list[dict[str, Any]]:
        page = self.page
        assert page is not None
        samples = []
        deadline = time.time() + ANSWER_TIMEOUT_S
        while time.time() < deadline:
            probe = page.evaluate(BUBBLE_PROBE)
            streams = page.evaluate("() => window.__r694.streams.map(s => s.closed)")
            samples.append({"t_s": round(time.time() - started, 3), **probe})
            if all(streams) and probe["chars"] > 0:
                break
            time.sleep(SAMPLE_S)
        return samples[-80:]

    # ------------------------------------------------------------- 批准与读屏
    def ensure_login(self) -> None:
        """单独跑某一环时自己把身份补齐：环与环之间只共享这一枚 context。"""
        self.as_principal(
            env_key(self.args.env_file, PRIMARY_USER_KEY),
            env_key(self.args.env_file, PRIMARY_PASS_KEY),
            label="primary",
        )

    def as_principal(self, username: str, password: str, label: str) -> None:
        """把这一环的主角换成另一枚账号（同一台栈、独立 context）；已经是那一枚就不重开。"""
        if self.principal == label and self.context is not None:
            return
        page = self.new_principal(username, password)
        old = self.context
        self.page, self.context, self.principal = page, page.context, label
        if old is not None:
            old.close()

    def ask_as_owner(self) -> None:
        """环 7／环 8 换成属主账号：图与导出件要有属主，属主得是部门里、档位够的那一枚。"""
        user = str(self.args.artifact_user or "").strip()
        if not user:
            self.ensure_login()
            return
        self.as_principal(user, env_key(self.args.env_file, ARTIFACT_PASS_KEY), label="artifact")

    def approve_pending(self, click: bool = True) -> dict[str, Any]:
        """在「审批与待办」屏批准最新一枚待批，取批准前后两态。

        对话里那张批准牌今天拿不到：live 那一屏连气泡都没画（缺陷 #1），
        所以批准这一腿走审批屏——它本来就是同一条出口（POST /api/v1/approve）。
        """
        page = self.page
        assert page is not None
        self.open_screen("nav-approval", "hitl-pending")
        rows = page.locator("[data-testid=hitl-row]")
        settled = wait_for(lambda: rows.count() > 0, PENDING_SETTLE_S, poll_s=1.0)
        if not settled and page.locator("[data-testid=hitl-reload]").count():
            page.click("[data-testid=hitl-reload]")
            settled = wait_for(lambda: rows.count() > 0, PENDING_SETTLE_S, poll_s=1.0)
        rows_before = rows.count()
        texts_before = [t.replace("\n", " | ")[:220] for t in rows.all_inner_texts()]
        out: dict[str, Any] = {
            "pending_rows_before": rows_before,
            "pending_row_texts_before": texts_before,
            "pending_settled": bool(settled),
            "pending_face_when_empty": (
                None if rows_before else page.evaluate(
                    "() => { const n = document.querySelector('[data-testid=hitl-pending]');"
                    " return n ? n.innerText.trim().slice(0, 200) : null; }")
            ),
        }
        approved = False
        outcomes: list[str] = []
        if rows_before and click:
            page.locator("[data-testid=hitl-approve]").first.click()
            approved = True
            deadline = time.time() + ANSWER_TIMEOUT_S
            while time.time() < deadline:
                outcomes = page.locator("[data-testid=hitl-outcome]").all_inner_texts()
                if page.locator("[data-testid=hitl-row]").count() == 0 or outcomes:
                    break
                time.sleep(1.0)
        elif rows_before:
            outcomes = page.locator("[data-testid=hitl-outcome]").all_inner_texts()
        out["approved_clicked"] = approved
        out["pending_rows_after"] = page.locator("[data-testid=hitl-row]").count()
        out["outcome_faces_after"] = [t.replace("\n", " | ")[:200] for t in outcomes]
        out["outcome_codes"] = page.locator("[data-testid=hitl-outcome-code]").all_inner_texts()
        return out

    def read_chat_screen(self, expect_chart: bool = False) -> dict[str, Any]:
        """回到「问一句」读屏上那一截；live 没画出来就刷新一次再读，两态都记。

        ``expect_chart`` 只在台账已经交回图表件时为真：那时给前端一次有上限的取图时间
        （ChartViewer 走鉴权取 blob，慢一拍是真的，判据不该拿采样时刻当产品坏）。等满仍没有图，
        读数照旧交回 charts_on_screen=0——那种未达才是真的未达。
        """
        from playwright.sync_api import TimeoutError as WalkTimeoutError

        page = self.page
        assert page is not None
        self.open_screen("nav-chat", "chat-panel")
        page.wait_for_timeout(1200)
        if expect_chart:
            try:
                page.wait_for_function(
                    "() => Array.from(document.querySelectorAll('img.chart-img'))"
                    ".some((i) => i.complete && i.naturalWidth > 0)",
                    timeout=12000,
                )
            except WalkTimeoutError:
                pass
        rows_live = page.locator(".msg-row").count()
        reloaded = False
        if not rows_live:
            page.reload(wait_until="load")
            page.wait_for_selector("[data-testid=chat-panel]", timeout=20000)
            page.wait_for_timeout(1500)
            reloaded = True
        probe = page.evaluate(BUBBLE_PROBE)
        answer = page.evaluate(
            "() => { const b = document.querySelectorAll('.msg-bubble-wrap');"
            " return b.length ? b[b.length-1].innerText : ''; }"
        )
        chart_src = page.evaluate(
            "() => Array.from(document.querySelectorAll('.chart-img')).map(i => i.getAttribute('src'))"
        )
        chart_titles = page.evaluate(
            "() => Array.from(document.querySelectorAll('.chart-card .chart-caption'))"
            ".map(e => (e.innerText || '').replace(/\\s+/g, ' ').trim())"
        )
        return {
            "rows_live_before_reload": rows_live,
            "reloaded_to_read_screen": reloaded,
            "screen_probe": probe,
            "final_chars": probe["chars"],
            "sources_cards": probe["sources"],
            "steps_cards": probe["steps"],
            "steps_labels": probe.get("step_labels", []),
            "charts_on_screen": probe["charts"],
            "chart_cards_on_screen": probe["chart_cards"],
            "chart_srcs": chart_src[:4],
            "chart_titles": chart_titles[:4],
            "answer_tail": answer[-700:].replace("\n", " | "),
            "terminal_answer_readouts": page.locator(
                "[data-testid=terminal-answer-readout]").all_inner_texts(),
        }

    # --------------------------------------------------------------------- 环
    #: 屏上那句「数值 = 几」。取**最后一次**出现的那枚：客户读的是结论落点，
    # 不是自问自答的过程里顺口提过一嘴的那个数。
    _VALUE_ASSERTION_RE = re.compile(r"数值[^0-9]{0,8}([0-9][0-9,０-９]*)")

    @classmethod
    def stated_value(cls, text: str) -> str:
        """屏上最后落点的那枚数值；一枚都没说出来交空串。

        10-08 10:3x 撤下态现读给出了这枚尺子的样子：模型一路自问自答，中间抄到过真值
        （「对应行信息：…数值=1003548」），最后一句落回「因此……的数值是 3」。按「这枚数
        在答案里出现过」判，这一发照样绿；客户在屏上读到的答案却是错的。
        """
        found = cls._VALUE_ASSERTION_RE.findall(text or "")
        return found[-1].replace(",", "") if found else ""

    #: 档位承诺与步子牌的对照表（B19）。牌子上写什么，屏上那句承诺就不许反着说。
    LANE_FORBIDDEN_CHIPS = {
        "问答档": ("分析数据", "生成图表", "导出报告"),
        "分析档": ("导出报告",),
    }

    def _shot_steps_bar(self, name: str) -> dict[str, Any] | None:
        """把最后一条回答上面那一排步子牌单独裁一张——结案纸要的是屏上那行字，不是整屏。"""
        assert self.page is not None
        bar = self.page.locator(".steps-bar").last
        try:
            if bar.count() == 0:
                return None
            bar.scroll_into_view_if_needed(timeout=5000)
            box = bar.bounding_box(timeout=5000)
        except Exception:
            return None
        if not box:
            return None
        pad = 10
        viewport = self.page.viewport_size or {"width": 1440, "height": 900}
        clip = {
            "x": max(0.0, box["x"] - pad),
            "y": max(0.0, box["y"] - pad),
            "width": min(box["width"] + 2 * pad, float(viewport["width"])),
            "height": min(box["height"] + 2 * pad, float(viewport["height"])),
        }
        return register_shot(self.page, self.out, name, clip=clip)

    def lane_chip_probe(self, lane: str, question: str) -> dict[str, Any]:
        """选着档位问一句，把屏上那排步子牌读回来，并当场对一句账。

        判据（B19）：档位说「只用文字回答，不算数、不出图、不产文件」，屏上的牌子就不许
        出现「📊 分析数据／📈 生成图表／📋 导出报告」。这一格以前只能靠人眼盯屏，量具里
        只有牌子枚数（steps_cards），枚数对得上而名字说反话照样绿——10-08 09:1x 现读
        lane=qa 问「各部门的报销排名是怎样的？」就是这么被放过去的。
        """
        probe = self.ask(question, approve_in_chat=False, lane=lane)
        labels = list(probe.get("steps_labels") or [])
        forbidden = self.LANE_FORBIDDEN_CHIPS.get(lane, ())
        contradictions = [text for text in labels if any(word in text for word in forbidden)]
        promise = ""
        if self.page is not None:
            try:
                promise = self.page.locator("[data-testid=chat-lane-promise]").first.inner_text()
            except Exception:
                promise = ""
        probe.update({
            "lane_declared_on_screen": lane,
            "lane_promise_on_screen": (promise or "").replace("\n", " ").strip(),
            "steps_labels": labels,
            "steps_contradict_lane": bool(contradictions),
            "contradicting_chips": contradictions,
        })
        return probe

    def ring5(self) -> None:
        self.state["mid_shot_slot"] = "r5"
        self.ensure_login()
        self.open_screen("nav-chat", "chat-panel")
        lane = (self.args.chat_lane or "").strip()
        readings = self.ask(self.question(self.args.question), approve_in_chat=False,
                            lane=lane or None)
        shots = [r for r in [readings.pop("mid_shot")] if r]
        shots.append(self.shot("r694-r5-answer-final.png"))
        # B19：只在点名要对照牌子的那一发上多问一句、多裁一张。不点名时这一环一字不动。
        chip = self.lane_chip_probe(lane, self.question(self.args.chip_question)) if lane else None
        if chip:
            shots.append(self._shot_steps_bar("r694-r5-step-chips.png"))
            readings["chip_question"] = chip["question"]
            readings["lane_promise_on_screen"] = chip["lane_promise_on_screen"]
            readings["steps_labels"] = chip["steps_labels"]
            readings["steps_contradict_lane"] = chip["steps_contradict_lane"]
            readings["contradicting_chips"] = chip["contradicting_chips"]
        status = "达" if (
            readings["frame_count_total"] > 1
            and readings["answer_chars_from_frames"] > 40
            and readings["final_chars"] > 40
            and readings["sources_cards"] > 0
            and readings["sequence_monotonic"] is not False
            and not (chip or {}).get("steps_contradict_lane")
        ) else "未达"
        self.state["ring5_sources"] = readings["sources_cards"]
        self.state["ring5_final_chars"] = readings["final_chars"]
        self.state["ring5_answer_chars"] = readings["answer_chars_from_frames"]
        self.state["ring5_question"] = readings["question"]
        note = ("屏上正文取自刷新之后的同一会话（刷新前 .msg-row 枚数见 rows_live_before_reload）；"
                "帧账与逐帧字符取自刷新之前的取帧器。" if readings["reloaded_to_read_screen"] else "")
        self.finish(5, "知识问答（流式）", status, readings, shots, note)

    def ring6(self) -> None:
        primary_sources = self.state.get("ring5_sources")
        page_b = self.new_principal(SECOND_USER, env_key(self.args.env_file, SECOND_PASS_KEY))
        page_b.click("[data-testid=nav-chat]")
        page_b.wait_for_selector("[data-testid=chat-panel]", timeout=20000)
        saved_page, saved_context = self.page, self.context
        self.page, self.context = page_b, page_b.context
        self.state["mid_shot_slot"] = None
        readings = self.ask(self.state.get("ring5_question") or self.question(self.args.question),
                            approve_in_chat=False)
        shots = [self.shot("r694-r6-principal-b-chat.png")]
        visible = page_b.evaluate(
            "() => Array.from(document.querySelectorAll('[data-testid=source-card] .source-name,"
            " [data-testid=source-card] .src-name, [data-testid=source-card]'))"
            ".map(e => (e.textContent || '').trim().slice(0, 80)).slice(0, 20)"
        )
        restricted = page_b.evaluate(
            "() => { const n = document.querySelector('[data-testid=documents-restricted]');"
            " return n ? n.textContent.trim() : null; }"
        )
        catalog = self.api("/documents/catalog")
        body = catalog["body"] if isinstance(catalog["body"], dict) else {}
        readings["source_names_visible"] = visible
        readings["restricted_face"] = restricted
        readings["catalog_status"] = catalog["status"]
        readings["catalog_visible_count"] = len(body.get("documents") or [])
        readings["catalog_restricted"] = body.get("restricted")
        readings["principal_b_user"] = SECOND_USER
        readings["principal_b_role"] = page_b.evaluate("() => localStorage.getItem('eb_role')")
        readings["principal_b_department"] = page_b.evaluate("() => localStorage.getItem('eb_department')")
        readings["principal_a_sources"] = primary_sources
        primary_catalog = saved_page.evaluate(
            """async () => {
                const token = localStorage.getItem('eb_token') || '';
                const r = await fetch('/api/v1/documents/catalog', { headers: { Authorization: 'Bearer ' + token } });
                const b = await r.json().catch(() => ({}));
                return (b.documents || []).length;
            }"""
        )
        readings["principal_a_catalog_count"] = primary_catalog
        same_answer = readings["answer_chars_from_frames"] == self.state.get("ring5_answer_chars")
        readings["answer_identical_to_principal_a"] = same_answer
        status = (
            "达"
            if primary_sources is not None
            and readings["catalog_visible_count"] != primary_catalog
            else "未达"
        )
        note = (
            "两枚身份的可见集枚数已对照；生产库 department/classification 全空那一格不由本环翻绿，"
            "合成标签也不作为本环凭据。"
        )
        self.page, self.context = saved_page, saved_context
        page_b.context.close()
        self.finish(6, "权限隔离", status, readings, shots, note)

    # -------------------------------------------------------------- 环 7-9 共用
    def pending_rows(self) -> list[str]:
        """审批屏那一列待批的行文本，逐枚取回来，用来定位「生成图表」「导出报告」。"""
        return [t.replace("\n", " | ")
                for t in self.page.locator("[data-testid=hitl-row]").all_inner_texts()]

    def decide_parked(self, keyword: Any, action: str = "approve",
                      settle_s: float = PENDING_SETTLE_S,
                      decide_s: float = DECIDE_WAIT_S) -> dict[str, Any]:
        """在审批屏里按名字批准或驳回那一枚待批，并取决策前后两态。

        keyword 允许给一串候选：屏上挂的是「生成图表」还是「导出报告」由模型那一轮决定，
        按名册依次匹配，命中哪一枚就记在 matched_keyword 那一格。
        """
        page = self.page
        assert page is not None
        self.open_screen("nav-approval", "hitl-pending")
        rows = page.locator("[data-testid=hitl-row]")
        if not wait_for(lambda: rows.count() > 0, settle_s, poll_s=1.0):
            if page.locator("[data-testid=hitl-reload]").count():
                page.click("[data-testid=hitl-reload]")
                wait_for(lambda: rows.count() > 0, settle_s, poll_s=1.0)
        texts = self.pending_rows()
        names = [keyword] if isinstance(keyword, str) else list(keyword)
        index = None
        matched = None
        for name in names:
            index = next((i for i, t in enumerate(texts) if name in t), None)
            if index is not None:
                matched = name
                break
        out: dict[str, Any] = {
            "keyword": keyword,
            "keyword_candidates": names,
            "matched_keyword": matched,
            "action": action,
            "pending_rows_before": len(texts),
            "pending_row_texts_before": [t[:220] for t in texts],
            "matched_index": index,
        }
        if index is None:
            out["decided"] = False
            return out
        testid = "hitl-approve" if action == "approve" else "hitl-reject"
        button = rows.nth(index).locator("[data-testid=%s]" % testid)
        out["button_present"] = button.count()
        server_before = self.pending_api()
        before = rows.count()
        decided_at = epoch()
        button.first.click()
        left = wait_for(lambda: self.pending_api()["count"] < server_before["count"], decide_s, poll_s=1.0)
        if page.locator("[data-testid=hitl-reload]").count():
            page.click("[data-testid=hitl-reload]")
            wait_for(lambda: rows.count() < before, 15.0, poll_s=1.0)
        out.update({
            "decided": True,
            "row_left_pending": bool(left),
            "server_pending_before": server_before,
            "server_pending_after": self.pending_api(),
            "decide_wait_s": seconds_since(decided_at),
            "pending_rows_after": rows.count(),
            "pending_row_texts_after": [t[:220] for t in self.pending_rows()],
            "outcome_faces_after": [t.replace("\n", " | ")[:200] for t in
                                    page.locator("[data-testid=hitl-outcome]").all_inner_texts()],
            "outcome_codes": page.locator("[data-testid=hitl-outcome-code]").all_inner_texts(),
        })
        return out

    def pending_api(self) -> dict[str, Any]:
        """服务端那本待批账：面板列的是它，屏上没刷新不等于服务端没落地。"""
        api = self.api("/hitl/pending?limit=50")
        body = api["body"] if isinstance(api["body"], dict) else {}
        rows = [r for r in (body.get("items") or body.get("pending") or []) if isinstance(r, dict)]
        return {"http_status": api["status"],
                "count": len(rows),
                "faces": [str(r.get("title") or r.get("step") or r.get("action") or "")[:60] for r in rows],
                "request_ids": [str(r.get("request_id") or "") for r in rows],
                "keys": sorted(rows[0].keys()) if rows else []}

    def artifacts(self) -> dict[str, Any]:
        api = self.api("/artifacts?limit=50")
        body = api["body"] if isinstance(api["body"], dict) else {}
        return {"http_status": api["status"], "total": body.get("total"),
                "rows": (body.get("artifacts") or [])[:10]}

    def fetch_piece(self, url: str) -> dict[str, Any]:
        """带着产品自己的 token 取一次产物字节——判「导出件字节数 >0」用的是这条腿。"""
        return self.page.evaluate(
            """async (u) => {
                const token = localStorage.getItem('eb_token') || '';
                const r = await fetch(u, { headers: { Authorization: 'Bearer ' + token },
                                           signal: AbortSignal.timeout(20000) });
                const buf = new Uint8Array(await r.arrayBuffer());
                const magic = Array.from(buf.slice(0, 8)).map(b => b.toString(16).padStart(2, '0')).join('');
                const contentType = r.headers.get('content-type') || '';
                const result = { status: r.status, bytes: buf.length, magic_hex8: magic,
                                 content_type: contentType };
                if (contentType.toLowerCase().includes('pdf') || magic.startsWith('25504446')) {
                    const text = new TextDecoder('latin1').decode(buf);
                    result.pdf_image_count = (text.match(/\\/Subtype\\s*\\/Image/g) || []).length;
                }
                if (contentType.toLowerCase().startsWith('image/') && buf.length) {
                    try {
                        const bitmap = await createImageBitmap(new Blob([buf], {type: contentType}));
                        const canvas = document.createElement('canvas');
                        canvas.width = bitmap.width;
                        canvas.height = bitmap.height;
                        const ctx = canvas.getContext('2d', {willReadFrequently: true});
                        ctx.drawImage(bitmap, 0, 0);
                        const pixels = ctx.getImageData(0, 0, bitmap.width, bitmap.height).data;
                        const accents = new Set();
                        for (let i = 0; i < pixels.length; i += 4) {
                            const [red, green, blue, alpha] = pixels.slice(i, i + 4);
                            const max = Math.max(red, green, blue);
                            const min = Math.min(red, green, blue);
                            if (alpha > 0 && max - min >= 40 && max >= 90) {
                                accents.add([red >> 4, green >> 4, blue >> 4].join(','));
                            }
                        }
                        result.accent_color_count = accents.size;
                        result.colored_pixel_count = [...accents].length;
                        bitmap.close();
                    } catch (err) {
                        result.image_probe_error = String(err && err.message || err);
                    }
                }
                return result;
            }""",
            url)

    def wait_for_artifact(self, kinds: tuple[str, ...],
                          timeout_s: float = ARTIFACT_WAIT_S,
                          exclude_ids: set[str] | None = None) -> dict[str, Any]:
        """等那一枚产物登记上来：只认 artifact_type，不靠屏上写了什么字。

        exclude_ids＝本轮开工前已在位的那几枚。15:48 那轮的假读数就出在这里：屏上一张图都没有，
        量具却把 14:32 那一轮的旧件报成本轮的 found（newest 逐字等于 artifacts_before.rows[0]）。
        旧件不算货——只有这一轮真登记出来的那枚才算。
        """
        started = epoch()
        stale = {str(x) for x in (exclude_ids or set())}
        arts: dict[str, Any] = {}
        while True:
            arts = self.artifacts()
            hits = [r for r in arts["rows"]
                    if str(r.get("artifact_type") or "").lower() in kinds
                    and str(r.get("artifact_id") or r.get("id") or "") not in stale]
            if hits:
                return {"found": True, "wait_s": seconds_since(started), "newest": hits[0],
                        "total": arts["total"], "http_status": arts["http_status"],
                        "stale_excluded": len(stale)}
            if time.time() - started > timeout_s:
                return {"found": False, "wait_s": seconds_since(started), "newest": None,
                        "total": arts["total"], "http_status": arts["http_status"],
                        "stale_excluded": len(stale)}
            time.sleep(2.0)

    def artifact_leg_error(self) -> list[str] | None:
        """从后端日志里现读那一行产物登记失败的读数——只读，不改任何东西。"""
        proc = subprocess.run(
            ["docker", "logs", "--since", "%dm" % LOG_LOOKBACK_MIN, "enterprise-brain-backend-1"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        blob = (proc.stdout or "") + (proc.stderr or "")
        marks = ("报告生成失败", "图表生成失败", "artifact creation denied", "完成 status=failed")
        hits = [ln.strip()[:300] for ln in blob.splitlines() if any(w in ln for w in marks)]
        return hits[-3:] or None

    def container_newest_export(self) -> dict[str, Any]:
        """容器里 static/exports 最新一枚 PDF 的文件名与字节数（盘上态，与 API 态分开记）。"""
        proc = subprocess.run(
            ["docker", "exec", "enterprise-brain-backend-1", "sh", "-c",
             "cd /app/static/exports && ls -t | head -1 | xargs -I{} stat -c '%n %s %y' {}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        line = (proc.stdout or "").strip()
        if not line:
            return {"readable": False, "raw": (proc.stderr or "").strip()[:200]}
        parts = line.split()
        return {"readable": True, "path": parts[0], "bytes": int(parts[1]) if len(parts) > 1 else None,
                "mtime": " ".join(parts[2:5])}

    def chart_ask(self, page: Page) -> dict[str, Any]:
        """在给定那一屏上用真键盘问一句要图的，只报提问有没有送出去与屏上读数。"""
        try:
            if page.locator("#chat-lane-select").count():
                page.select_option("#chat-lane-select", value="analysis")
        except Exception as exc:  # noqa: BLE001 - 档位旋钮在另一枚身份下可能不给
            return {"asked": False, "blocked_reason": "档位选不中: %s" % exc}
        self._pick_table(page, self.args.data_table)
        field = page.locator("[data-testid=chat-input]")
        if not wait_for(lambda: field.count() > 0 and field.first.is_enabled(), 90.0, poll_s=1.0):
            return {"asked": False, "blocked_reason": "输入框 90 s 内没松开（上一发仍在飞）"}
        page.click("[data-testid=chat-input]")
        page.keyboard.type(self.args.analysis_question, delay=18)
        page.evaluate("() => { window.__r694.streams.length = 0; }")
        page.click("[data-testid=chat-send]")
        started = epoch()
        deadline = started + ANSWER_TIMEOUT_S
        last: dict[str, Any] = {}
        while time.time() < deadline:
            last = page.evaluate(BUBBLE_PROBE)
            closed = page.evaluate("() => window.__r694.streams.map(s => s.closed)")
            frames = page.evaluate("() => window.__r694.streams.reduce((n, s) => n + s.frames.length, 0)")
            if closed and all(closed) and (frames >= 2 or last["chars"] > 0 or last["hitlCard"]):
                break
            time.sleep(SAMPLE_S)
        reloaded = False
        if not page.locator(".msg-row").count():
            page.reload(wait_until="load")
            page.wait_for_selector("[data-testid=chat-panel]", timeout=20000)
            page.wait_for_timeout(1500)
            reloaded = True
        screen = page.evaluate(BUBBLE_PROBE)
        return {"asked": True, "wait_s": seconds_since(started),
                "live_rows": page.locator(".msg-row").count(),
                "reloaded_to_read_screen": reloaded,
                "live_chars": last.get("chars"),
                "screen_chars": screen["chars"],
                "screen_steps": screen["steps"],
                "screen_faces": screen["faces"],
                "screen_tail": page.evaluate(
                    "() => { const b = document.querySelectorAll('.msg-bubble-wrap');"
                    " return b.length ? b[b.length-1].innerText.slice(-400) : ''; }").replace("\n", " | "),
                "hitl_card_in_chat": page.locator("[data-testid=hitl-approve-chat]").count()}

    def read_audit_screen(self) -> dict[str, Any]:
        """读取操作审计的可见记录和查询范围。"""
        menu = self.page.get_by_test_id("mobile-menu-toggle")
        if menu.is_visible() and not self.page.get_by_test_id("nav-audit-events").is_visible():
            menu.click()
        self.open_screen("nav-audit-events", "audit-panel")
        wait_for(lambda: not self.page.locator("[data-testid=audit-loading]").count(), 20)
        scope = self.page.get_by_text("查询范围", exact=True)
        if scope.count():
            scope.click()
        probe = self.page.evaluate(
            """() => {
                const grab = (t) => { const n = document.querySelector('[data-testid=' + t + ']');
                                      return n ? n.innerText.trim().slice(0, 160) : null; };
                const rows = Array.from(document.querySelectorAll('[data-testid=audit-record] summary'));
                return {
                    face: (document.querySelector('[data-testid=audit-panel]') || {}).dataset?.face || null,
                    event_count: grab('audit-event-count'),
                    events_total: grab('audit-events-total'),
                    recorded_total: grab('audit-recorded-total'),
                    truncated: grab('audit-truncated'),
                    order_text: grab('audit-order'),
                    empty_face: grab('audit-empty'),
                    failure: grab('audit-failure'),
                    row_texts: rows.slice(0, 5).map(r => r.innerText.split(String.fromCharCode(10)).join(' | ').slice(0, 200)),
                    row_count: rows.length,
                };
            }"""
        )
        probe["rows_read"] = probe["row_count"]
        return probe

    def ring7(self) -> None:
        """环 7 数据分析：真键盘问一句要图的，批掉挂起的「生成图表」，再读图与产物登记。"""
        self.ask_as_owner()
        self.open_screen("nav-chat", "chat-panel")
        self.state["mid_shot_slot"] = "r7"
        ids_before_ask = _artifact_ids(self.artifacts())
        readings = self.ask(self.args.analysis_question, approve_in_chat=True,
                            table=self.args.data_table, lane="分析档")
        shots = [r for r in [readings.pop("mid_shot")] if r]
        shots.append(self.shot("r694-r7-analysis-parked.png"))
        readings["table_choice"] = self.state.get("table_choice")
        readings["artifacts_before"] = self.artifacts()
        if readings["hitl"].get("hitl_seen_before_decision"):
            readings["decision"] = {"face": "对话里的批准牌", "clicked": True,
                                    "resumed_tail": readings["hitl"].get("resumed_samples", [])[-3:]}
        else:
            readings["decision"] = self.decide_parked("生成图表", "approve")
        shots.append(self.shot("r694-r7-approval-face.png"))
        chart = self.wait_for_artifact(("chart", "image"), exclude_ids=ids_before_ask)
        readings["chart_artifact"] = chart
        if chart["found"]:
            url = chart["newest"].get("content_url") or chart["newest"].get("download_url")
            readings["chart_piece"] = self.fetch_piece(url)
            readings["chart_piece_url"] = url
        after = self.read_chat_screen(expect_chart=bool(chart["found"]))
        readings["after_approve"] = after
        body = self.page.locator(".msg-bubble.assistant .msg-content").last.inner_text()
        refusal = re.search(
            r"(?:无法|不能|未能|不支持)[^。\n]{0,20}(?:生成|绘制|画出|提供)[^。\n]{0,60}(?:图表|柱状图|折线图|饼图)",
            body,
        )
        readings["chart_refusal_on_screen"] = refusal.group(0) if refusal else ""
        shots.append(self.shot("r694-r7-chart-face.png"))
        readings["artifact_leg_error"] = self.artifact_leg_error()
        readings["department_probe"] = self.department_probe()
        #: 判据那一行写的是「图当场显示、可下载」——两半都要。以前只按"或"判，13:21 那一轮
        #: 就是靠台账里那枚件判了达，而屏上其实一张图都没有（charts_on_screen=0）。
        piece = readings.get("chart_piece") or {}
        titles = [title for title in (after.get("chart_titles") or []) if title and title != "图表"]
        status = "达" if (
            chart["found"]
            and after["charts_on_screen"]
            and titles
            and int(piece.get("accent_color_count") or 0) >= 1
            and not refusal
        ) else "未达"
        note = (
            "出图那一枚批准先在对话里找牌（hitl-approve-chat），拿不到就走审批屏；两态分开记。"
            if status == "达" else
            "未达差的半条看读数分家：chart_artifact.found=false ⇒ 差在「图能出」（图登记这一腿"
            "交回的读数记在 artifact_leg_error，对照读数记在 department_probe：同一句问话、一枚"
            "部门非空的账号）；found=true 而 charts_on_screen=0 ⇒ 差在「屏上看得见」，那半条的"
            "正文逐字在 after_approve.answer_tail、图地址在 chart_srcs；图在而正文说生不成看 chart_refusal_on_screen。"
        )
        self.finish(7, "数据分析", status, readings, shots, note)

    def department_probe(self) -> dict[str, Any]:
        """差分探针：同一句要图的话，换一枚「部门非空」的账号再问一次，只比产物登记这一腿。"""
        saved_page, saved_context = self.page, self.context
        try:
            page_b = self.new_principal(SECOND_USER, env_key(self.args.env_file, SECOND_PASS_KEY))
            self.page, self.context = page_b, page_b.context
            self.open_screen("nav-chat", "chat-panel")
            probe_before = _artifact_ids(self.artifacts())
            out: dict[str, Any] = {"user": SECOND_USER, "ask": self.chart_ask(page_b)}
            hitl = page_b.locator("[data-testid=hitl-approve-chat]")
            if hitl.count():
                out["decision_face"] = "对话里的批准牌"
                hitl.first.click()
                wait_for(lambda: page_b.locator("[data-testid=hitl-approve-chat]").count() == 0,
                         DECIDE_WAIT_S, poll_s=1.0)
            else:
                out["decision_face"] = "审批屏"
                out["decision"] = self.decide_parked("生成图表", "approve")
            chart = self.wait_for_artifact(("chart", "image"), exclude_ids=probe_before)
            out["chart_artifact"] = {k: v for k, v in chart.items() if k != "newest"}
            if chart["found"]:
                row = chart["newest"]
                out["chart_row"] = {k: row.get(k) for k in
                                    ("artifact_id", "artifact_type", "filename", "owner_id",
                                     "department_ids", "classification", "created_at")}
                url = row.get("content_url") or row.get("download_url")
                out["chart_piece"] = self.fetch_piece(url)
            register_shot(page_b, self.out, "r694-r7b-department-account.png")
            out["shot"] = "r694-r7b-department-account.png"
            return out
        finally:
            self.page, self.context = saved_page, saved_context
            page_b.context.close()

    def ring8(self) -> None:
        """环 8 报告导出：报告档问一句，批掉「导出报告」，取导出件字节数（API 腿与盘上腿分开记）。"""
        self.ask_as_owner()
        self.open_screen("nav-chat", "chat-panel")
        self.state["mid_shot_slot"] = "r8"
        ids_before_ask = _artifact_ids(self.artifacts())
        readings = self.ask(self.args.report_question, approve_in_chat=False,
                            table=self.args.data_table, lane="报告档")
        shots = [r for r in [readings.pop("mid_shot")] if r]
        shots.append(self.shot("r694-r8-report-parked.png"))
        readings["table_choice"] = self.state.get("table_choice")
        readings["artifacts_before"] = self.artifacts()
        readings["decision"] = self.decide_parked("导出报告", "approve")
        shots.append(self.shot("r694-r8-approval-face.png"))
        report = self.wait_for_artifact(("report", "document", "export", "pdf"),
                                        exclude_ids=ids_before_ask)
        readings["report_artifact"] = report
        exported = None
        if report["found"]:
            row = report["newest"]
            url = row.get("download_url") or row.get("content_url")
            exported = {"artifact_id": row.get("artifact_id"), "filename": row.get("filename"),
                        "url": url, **self.fetch_piece(url)}
        readings["exported_piece"] = exported
        readings["artifact_rows_after"] = self.artifacts()["rows"]
        readings["disk_newest_pdf"] = self.container_newest_export()
        readings["artifact_leg_error"] = self.artifact_leg_error()
        after = self.read_chat_screen()
        readings["after_approve"] = after
        shots.append(self.shot("r694-r8-report-face.png"))
        status = "达" if (
            exported
            and exported["bytes"] > 0
            and exported["status"] == 200
            and int(exported.get("pdf_image_count") or 0) >= 1
        ) else "未达"
        note = (
            "导出件字节数走的是浏览器里那枚带 token 的 GET；盘上最新一枚 PDF 另记在 disk_newest_pdf，"
            "两态不许并成一格。" if status == "达" else
            "未达差在「导出件可查回」这一条：文件已在容器盘上落出来，但产物登记那一腿交回的是 "
            "artifact_leg_error 那一行读数，所以 /api/v1/artifacts 里零枚在册。"
        )
        self.finish(8, "报告导出", status, readings, shots, note)

    def ring9(self) -> None:
        """环 9 HITL／审计：再挂一枚待批，先按驳回取两态，再读审计事件面。"""
        self.ensure_login()
        self.open_screen("nav-chat", "chat-panel")
        # 上一发的回答还挂着时输入框不松开，这一环要的是自己那一枚待批，先另开一枚会话。
        opened = {"clicked": False, "testid": "new-session"}
        if self.page.locator("[data-testid=new-session]").count():
            self.page.click("[data-testid=new-session]")
            self.page.wait_for_selector("[data-testid=chat-panel]", timeout=20000)
            self.page.wait_for_timeout(1200)
            opened = {"clicked": True, "testid": "new-session",
                      "screen_name": self.page.locator("[data-testid=chat-screen-name]").count()}
        readings_open = opened
        self.state["mid_shot_slot"] = "r9"
        ask = self.ask(self.args.analysis_question, approve_in_chat=False,
                       table=self.args.data_table, lane="分析档")
        readings: dict[str, Any] = {
            "fresh_session": readings_open,
            "parked_question": ask["question"],
            "parked_asked": ask["asked"],
            "parked_blocked_reason": ask.get("blocked_reason"),
            "parked_blocked_probe": ask.get("blocked_probe"),
            "parked_elapsed_s": ask.get("elapsed_s"),
            "hitl_in_chat": ask.get("hitl"),
            "artifacts_before": self.artifacts(),
        }
        shots = [r for r in [ask.pop("mid_shot")] if r]
        readings["rejection"] = self.decide_parked(["生成图表", "导出报告"], "reject")
        shots.append(self.shot("r694-r9-hitl-rejected.png"))
        readings["approval_screen_after_reject"] = self.approve_pending(click=False)
        readings["audit"] = self.read_audit_screen()
        shots.append(self.shot("r694-r9-audit-events.png"))
        readings["after_reject"] = self.read_chat_screen()
        rej = readings["rejection"]
        status = "达" if (
            rej["pending_rows_before"] > 0 and rej["decided"]
            and rej["row_left_pending"] and rej["pending_rows_after"] < rej["pending_rows_before"]
        ) else "未达"
        note = (
            "批准那一腿的凭据在环 7 与环 8（各自批掉自己挂起的那一枚）；这一环补的是驳回那一腿与审计面。"
            if status == "达" else
            "未达差在「待批准那一条能出现并可批准或驳回」：驳回点下去了但那一行没从待批列里退出来，"
            "读数记在 rejection 那一格。"
        )
        self.finish(9, "HITL／审计", status, readings, shots, note)

    # ---------------------------------------------------------------- V2 演示面
    #: 这六条不是 V1 那九条的加时赛：它们量的是 V2 那张验收面（表格进知识库、页面不吃演示值、
    #: 告警闭环、通知、一次运行的 Trace、图谱写读回路）。判据一律是「屏上看得见什么」，
    #: 拿不到控件就把在位枚数记进读数——尺子的坏不许冒充产品的坏（10-07 环 7 那一课）。
    def _goto(self, path: str, wait_testid: str) -> dict[str, Any]:
        """按地址栏进一屏（history 模式深链在交付环境里落得到 index.html）。"""
        assert self.page is not None
        self.page.goto(self.args.base_url.rstrip("/") + path, wait_until="load")
        found = wait_for(lambda: self.page.locator("[data-testid=%s]" % wait_testid).count() > 0, 20)
        self.page.wait_for_timeout(800)
        return {"path": path, "panel": wait_testid, "panel_found": bool(found)}

    def _bubble_texts(self) -> list[str]:
        assert self.page is not None
        return self.page.evaluate(
            "() => Array.from(document.querySelectorAll('.msg-bubble-wrap')).map(e => e.innerText || '')"
        )

    def ring10(self) -> None:
        """V2 环 10 表格进知识库：数据口上传一张 CSV ⇒ 问一句，当场答出只有这一枚档才有的那个数。

        这一环先前几版都不周：第一版把「问一句」发在数据屏（那一屏没有输入框，等满超时记成
        产品的坏）；第二版数的是整枚气泡，把来源卡正文与自己那句问话都算了进去——10-07 19:3x
        现读屏上答的其实是上一笔那一张旧表。这一版只读助手正文那一个元素，且要答的数是
        按本轮时间戳生成的，旧档里没有第二个它。
        上传由部门里的那一枚账号发起：admin 没有部门，产品按规矩拒绝给这张表定归属，屏上那句
        话是真的（读侧另有环 16 钉住）。B15：同一枚原表还必须出现在知识库目录。
        """
        self.ask_as_owner()
        assert self.page is not None
        marker = "走查标记" + self.nonce
        value = str(900000 + int(self.nonce))
        fixture = self.out / "fixtures" / ("v2-table-" + self.nonce + ".csv")
        fixture.parent.mkdir(parents=True, exist_ok=True)
        grid = ["部门,项目,数值"]
        grid += ["市场部,月度差旅%s-%02d,%d" % (self.nonce, index, index * 3) for index in range(1, 41)]
        grid.append("市场部," + marker + "," + value)
        # B18：表里再放一枚比被点名的那一行更大的数。少了这一枚，兜底预览按数值降序恰好把
        # 被点名的那行排在第一，模型「猜最大的那一行」也能猜对——10-08 10:3x 撤下态那一跑判「达」
        # 就是这么来的（原话「数值为 1003038（该行为数据中数值最大的记录）」）。加了一枚更大的数，
        # 猜最大那一行就必然猜错，这一发量的才是「它认不认得被点名的那一行」。
        grid.append("市场部,月度差旅%s-99,999999999" % self.nonce)
        fixture.write_bytes(("\n".join(grid) + "\n").encode("utf-8-sig"))
        nav = self._goto("/data", "data-panel")
        items = "[data-testid=data-file-item]"
        before_rows = self.page.locator(items).count()
        self.page.set_input_files("[data-testid=data-upload-input]", str(fixture))
        landed = wait_for(
            lambda: self.page.locator(items).filter(has_text=fixture.name).count() > 0, 60)
        upload_face = self.page.evaluate(
            "() => Array.from(document.querySelectorAll('.upload-item, [data-testid=ui-error-state]'))"
            ".map(e => (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 160))"
        )
        shots = [self.shot("v2-r10-table-listed.png")]
        kb_nav = self._goto("/docs", "documents-panel")
        in_kb = wait_for(
            lambda: self.page.locator("[data-testid=doc-row]").filter(has_text=fixture.name).count() > 0, 20)
        shots.append(self.shot("v2-r10-in-knowledge-base.png"))
        self.open_screen("nav-chat", "chat-panel")
        self.state["mid_shot_slot"] = "r10"
        row_question = ("公司知识库里有一张表叫 " + fixture.name
                        + "，它里面「" + marker + "」这一行的数值是多少？请给出来源文件名。")
        asked = self.ask(row_question, lane="问答档")
        screen = self.read_chat_screen()
        answer = self.page.evaluate(
            "() => Array.from(document.querySelectorAll('.msg-bubble.assistant'))"
            ".map(e => e.innerText || '')"
        )
        joined = "\n".join(answer[-1:])
        carries = self.stated_value(joined) == value
        shots.append(self.shot("v2-r10-answer.png"))
        # B18：同一句话再走一遍算数那一条道（分析档的天花板允许 data 腿），两条道必须答同一个数。
        # 10-08 09:5x 现读：问答档答对（1325273），另一条道答「数值为 3／项目=月度差旅425273-01」
        # ——把表里第一行当成了被点名的那一行。这一格以前根本不在门上：环 10 只演问答档那一条腿。
        # 三个不周都会把这一发假绿：① 问话与上一发逐字相同 ⇒ 产品自己的答案缓存直接回旧那一份
        # （10-08 10:1x 现读：第二发屏上仍是「📄 搜索知识库」那一轮的原话）；② 不点名数据表 ⇒ 分析档
        # 的天花板允许 data，可 supervisor 仍然只派了 doc；③ 只看屏上有没有那个数 ⇒ 数是谁算的没人问。
        # 所以这一发：换一句问法（同一名、同一数）、点名这一枚档、并把牌子上跑的是哪条道记进账。
        asked_data = self.ask(row_question + "（换算数那一条道再问一次）",
                              lane="分析档", table=fixture.name)
        data_chips = list(asked_data.get("steps_labels") or [])
        data_leg_ran = any("分析数据" in text for text in data_chips)
        data_bubbles = self.page.evaluate(
            "() => Array.from(document.querySelectorAll('.msg-bubble.assistant'))"
            ".map(e => e.innerText || '')"
        )
        joined_data = "\n".join(data_bubbles[-1:])
        carries_data = self.stated_value(joined_data) == value
        shots.append(self.shot("v2-r10-answer-data-leg.png"))
        # B17 之后这一环要证明的是「这一轮真读了知识库」，不是「模型嘴上提了文件名」。
        # 来源卡是证据袋画出来的：没检索就没有卡，编出来的出处画不出卡。
        readings_source_lines = [t.replace("\n", " | ") for t in
                                 self.page.locator("[data-testid=source-card]").all_inner_texts()]
        readings = {
            "fixture_name": fixture.name,
            "marker": marker,
            "unique_value": value,
            "nav": nav,
            "principal": self.principal,
            "rows_before_upload": before_rows,
            "row_listed_after_upload": bool(landed),
            "upload_face_on_screen": upload_face,
            "listed_in_knowledge_base": bool(in_kb),
            "kb_nav": kb_nav,
            "asked": asked.get("asked"),
            "ask_blocked_reason": asked.get("blocked_reason"),
            "final_chars": asked.get("final_chars"),
            "sources_cards": screen["sources_cards"],
            "source_names_on_screen": [t.replace("\n", " | ")[:80] for t in
                                       self.page.locator("[data-testid=source-card]").all_inner_texts()[:4]],
            "answer_names_the_table": fixture.name in joined,
            "source_card_names_the_table": any(fixture.name in line for line in readings_source_lines),
            "answer_carries_the_value": bool(carries),
            #: 屏上最后落点说出来的那枚数——两腿各一格，读数不当门、但未达时只要看这两格
            "doc_leg_stated_value": self.stated_value(joined),
            "data_leg_stated_value": self.stated_value(joined_data),
            "data_leg_asked": asked_data.get("asked"),
            #: 这一发的牌子上跑的是哪条道——没有「📊 分析数据」这一枚，下面那格读数就不算数。
            "data_leg_chips_on_screen": data_chips,
            "data_leg_actually_ran": bool(data_leg_ran),
            "data_leg_answer_carries_the_value": bool(carries_data),
            "data_leg_answer_on_screen": joined_data[:400].replace("\n", " | "),
            #: 两腿同数＝B18 那格判据的正身：同一句被点名的话，走知识库与走算数答的要是一个数。
            "both_legs_answer_the_same_number": bool(carries and carries_data and data_leg_ran),
            "answer_on_screen": joined[:400].replace("\n", " | "),
        }
        cards = any(fixture.name in line for line in readings_source_lines)
        status = "达" if (
            landed and in_kb and asked.get("asked") and carries and cards
            and data_leg_ran and carries_data
        ) else "未达"
        note = "" if status == "达" else (
            "未达：档没落进数据列表或知识库目录（row_listed_after_upload／listed_in_knowledge_base），当场"
            "答不出那个只属于本轮的数（answer_carries_the_value，屏上正文原话记在 answer_on_screen），"
            "或者屏上没有点名这一枚档的来源卡（source_card_names_the_table＝没真读知识库，B17 那一族）；"
            "再或者同一句话换到算数那一条道就答错了行（data_leg_answer_carries_the_value＝B18 那一格，"
            "那条道答的原话记在 data_leg_answer_on_screen，跑没跑那条道看 data_leg_actually_ran 与"
            " data_leg_chips_on_screen——牌子只有「📄 搜索知识库」时这一发量不到算数腿，判未达）。"
        )
        self.finish(10, "表格进知识库", status, readings, shots, note)

    def ring11(self) -> None:
        """V2 环 11 总览真实数据：屏上不许挂着「演示数据」牌，且文档数要与「喂料」屏现读相等。"""
        self.ensure_login()
        assert self.page is not None
        nav = self._goto("/overview", "dashboard-kpis")
        demo_flag = self.page.locator("[data-testid=dashboard-demo-flag]").all_inner_texts()
        demo_values_on_screen = any("演示数据" in text for text in demo_flag)
        tiles = self.page.evaluate(
            "() => Array.from(document.querySelectorAll('[data-testid^=dashboard-kpi-]'))"
            ".map(e => ({ id: e.getAttribute('data-testid'),"
            " value: (e.querySelector('.kpi-copy strong')?.innerText || '').trim(),"
            " text: (e.innerText || '').replace(/\\s+/g, ' ').trim() }))"
        )
        shots = [self.shot("v2-r11-overview.png")]
        self.open_screen("nav-feed", "documents-panel")
        docs_now = self._doc_counts()
        shots.append(self.shot("v2-r11-feed-docs.png"))
        kpi_docs = None
        for tile in tiles:
            if str(tile.get("id") or "").endswith("-documents"):
                digits = tile["value"].replace(",", "")
                kpi_docs = int(digits) if digits.isdigit() else None
        catalog = self.api("/documents/catalog")
        catalog_rows = (catalog.get("body") or {}).get("documents")
        catalog_count = len(catalog_rows) if isinstance(catalog_rows, list) else None
        readings = {
            "nav": nav,
            "demo_flag_on_screen": demo_flag,
            "demo_values_on_screen": demo_values_on_screen,
            "kpi_tiles": tiles,
            "kpi_documents": kpi_docs,
            "feed_tile_documents": docs_now.get("tile"),
            "feed_api_documents": docs_now.get("api_document_count"),
            "feed_catalog_documents": catalog_count,
        }
        status = "达" if (
            not demo_values_on_screen and kpi_docs is not None and docs_now.get("tile") == kpi_docs
            and catalog.get("status") == 200 and catalog_count == kpi_docs
        ) else "未达"
        note = "" if status == "达" else (
            "未达差在总览那一格还挂着演示牌、或它的文档数与喂料屏现读不等（两枚读数都在 kpi_documents"
            " 与 feed_tile_documents）。"
        )
        self.finish(11, "总览真实数据", status, readings, shots, note)

    def ring12(self) -> None:
        """V2 环 12 告警闭环：确认／转派／关闭，每一态都要在屏上真落一次并留下台账行。

        巡检是同步的一发慢请求（每条命中都要过一次 AI 归因，10-07 19:1x 实测 5 枚规则
        跑了 15 s），上一版点完「立即巡检」只等 4 s 就去数行，那会儿屏上站的是
        「正在读取告警列表」那张 loading 脸，`alert-rows` 容器整块不存在，于是把
        「还在跑」读成「屏上没有告警」。这一版按名字等那条告警真落账，再看屏。
        """
        self.ensure_login()
        assert self.page is not None
        nav = self._goto("/insights", "alerts-panel")
        page = self.page
        rows = page.locator("[data-testid=alert-rows] .record-item")
        face = "[data-testid=alert-action-receipt], [data-testid=alert-action-failure]"

        def _face() -> list[str]:
            return page.locator(face).all_inner_texts()[:1]

        def _panel_face() -> dict[str, Any]:
            """这一会儿告警区站的是哪张脸：加载中／读不到／空／有列表。"""
            card = page.locator("[data-testid=alerts-card]")
            return {
                "data_face": card.first.get_attribute("data-face") if card.count() else None,
                "error": page.locator("[data-testid=ui-error-state]").all_inner_texts()[:1],
                "empty": page.locator("[data-testid=ui-empty-state]").all_inner_texts()[:1],
                "list_rows": rows.count(),
            }

        def _body(path: str) -> Any:
            call = self.api(path)
            return call.get("body") if isinstance(call, dict) else None

        def _alert_landed(name: str) -> bool:
            items = (_body("/alerts") or {}).get("alerts") or []
            return any(name in str(item.get("message") or "")
                       and str(item.get("status")) == "open" for item in items)

        def _rule_exists(name: str) -> bool:
            items = (_body("/alerts/rules") or {}).get("rules") or []
            return any(str(item.get("name")) == name for item in items)

        def _enabled_row(name: str, testid: str) -> int:
            """挑一枚这一态还点得动的告警行：上一笔走查推过终态的行，按钮带着理由 disable。"""
            pool = rows.filter(has_text=name) if name else rows
            for index in range(pool.count()):
                button = pool.nth(index).locator("[data-testid=%s]" % testid)
                if button.count() and button.first.is_enabled():
                    return index
            return -1

        def _mint() -> dict[str, Any]:
            """自己长出一枚可闭环的告警：走屏上那枚「告警规则」入口登记一条必然越界的规则，
            再按「立即巡检」，等这一条真落进服务端账本，才回屏上看。"""
            name = "走查闭环" + self.nonce
            out: dict[str, Any] = {"rule_name": name, "form_fields": 0, "rule_created": False,
                                   "check_clicked": False, "alert_landed": False}
            fields = page.locator("[data-testid=rule-form] input")
            out["form_fields"] = fields.count()
            if out["form_fields"] < 3:
                return out
            form = page.locator("[data-testid=rule-form]")
            visible_files = (_body("/data-files") or {}).get("files") or []
            names = [str(row.get("filename") or "") for row in visible_files if isinstance(row, dict)]
            preferred = self.args.data_table.strip()
            data_filename = next((name for name in names if name == preferred), None)
            if data_filename is None:
                data_filename = next((name for name in names if preferred and preferred in name), None)
            out["data_filename"] = data_filename
            if data_filename:
                form.get_by_label("数据文件（可选）").fill(data_filename)
            form.get_by_label("规则名称").fill(name)
            form.get_by_label("指标列名").fill("金额")
            trigger = page.locator("[data-testid=rule-form] [data-testid=ui-select-trigger]")
            if trigger.count():
                trigger.first.click()
                page.wait_for_timeout(400)
                gt = page.locator("[data-testid=ui-select-list] li, [data-testid=ui-select-list] button")
                for index in range(gt.count()):
                    if "大于" in (gt.nth(index).inner_text() or ""):
                        gt.nth(index).click()
                        break
            form.get_by_label("阈值").fill("0")
            save = page.locator("[data-testid=create-rule]")
            if save.count():
                save.first.click(timeout=8000)
                out["rule_created"] = bool(wait_for(lambda: _rule_exists(name), 20))
                out["save_errors"] = form.locator("[data-testid=ui-error-state], .ui-field__error").all_inner_texts()[:3]
            own_rule = page.locator("[data-testid=rule-rows] .rule-item").filter(has_text=name)
            if out["rule_created"]:
                wait_for(lambda: own_rule.count() > 0, 20)
            if out["rule_created"] and own_rule.locator("[data-testid=check-rule]").count():
                own_rule.locator("[data-testid=check-rule]").first.click()
                out["check_clicked"] = True
                wait_for(lambda: page.locator("[data-testid=check-receipt], [data-testid=ui-error-state]").count() > 0, 40)
                out["check_receipt"] = page.locator("[data-testid=check-receipt]").all_inner_texts()[:1]
                out["alert_landed"] = bool(wait_for(lambda: _alert_landed(name), 40, poll_s=2.0))
            if out["alert_landed"] and page.locator("[data-testid=reload-alerts]").count():
                page.click("[data-testid=reload-alerts]")
                wait_for(lambda: rows.count() > 0, 30, poll_s=1.0)
            return out

        shots = [self.shot("v2-r12-alerts-before.png")]
        face_before = _panel_face()
        ledger_before = page.locator("[data-testid=alert-ledger-line]").count()
        status_before = page.locator("[data-testid=alert-status-line]").all_inner_texts()[:1]
        minted = _mint()
        name = str(minted.get("rule_name") or "")
        states: dict[str, Any] = {}
        for action, testid, fill_first in (("ack", "alert-ack", False),
                                           ("assign", "alert-assign", True),
                                           ("close", "alert-close", False)):
            index = _enabled_row(name, testid)
            if index < 0:
                states[action] = {"rows_on_screen": rows.count(), "enabled_row": -1,
                                  "why": "屏上没有这一态还点得动的告警行",
                                  "panel_face": _panel_face()}
                continue
            row = rows.filter(has_text=name).nth(index)
            button = row.locator("[data-testid=%s]" % testid).first
            before_face = _face()
            try:
                button.click(timeout=8000)
                if testid == "alert-close":
                    # 关闭是终态，产品按两下：第一下只把这一行点亮成「确认关闭？」，第二下才真发 POST。
                    page.wait_for_timeout(400)
                    button.click(timeout=8000)
            except Exception as exc:  # noqa: BLE001 - 点不动只记账，不许把整轮带走
                states[action] = {"enabled_row": index, "click_error": str(exc)[:150]}
                continue
            if fill_first:
                form = row.locator("[data-testid=assign-form]")
                if form.count() == 0:
                    form = page.locator("[data-testid=assign-form]")
                if form.count():
                    inputs = form.locator("input, select")
                    if inputs.count():
                        # 转派对象得自己管得了告警、且这一条在他的可见范围里；派给不存在的账号是
                        # 这条尺子不周，不是产品坏：用在册的财务部经理档。
                        inputs.first.fill("reportowner")
                    send = page.locator("[data-testid=alert-assign-send]")
                    if send.count():
                        send.first.click(timeout=8000)
            # 回执与拒绝句是面板级的一枚：不等它换掉上一态留下的那一句，就会把 assign 的失败
            # 记成 close 的失败（10-07 18:1x 实测就串了这一次）。
            changed = bool(wait_for(lambda: bool(_face()) and _face() != before_face, 20))
            after_face = _face()
            states[action] = {
                "clicked": True,
                "enabled_row": index,
                "face_changed": changed,
                "status_line": row.locator("[data-testid=alert-status-line]").all_inner_texts()[:1],
                "receipt": after_face,
            }
            shots.append(self.shot("v2-r12-after-%s.png" % action))
        ledger_after = page.locator("[data-testid=alert-ledger-line]").count()
        receipts = sum(1 for value in states.values() if value.get("face_changed")
                       and "failure" not in str(value.get("receipt") or "").lower())
        refusals = {key: value.get("receipt") for key, value in states.items()
                    if not value.get("face_changed")}
        status_after = page.locator("[data-testid=alert-status-line]").all_inner_texts()[:1]
        readings = {
            "nav": nav,
            "principal": self.principal,
            "alert_rows": rows.count(),
            "panel_face_before_mint": face_before,
            "panel_face_after": _panel_face(),
            "mint": minted,
            "ledger_lines_before": ledger_before,
            "ledger_lines_after": ledger_after,
            "status_line_before": status_before,
            "status_line_after": status_after,
            "receipts": receipts,
            "refusals": refusals,
            "states": states,
        }
        status = "达" if receipts >= 3 else "未达"
        note = "" if status == "达" else (
            "未达差在某一态没能当场成立（拿到回执 %d 态；被拒那一态连着它自己的原因句记在 states 与 "
            "refusals 两格，屏上站的是哪张脸记在 panel_face_after 与 mint 两格）。" % receipts
        )
        self.finish(12, "告警闭环", status, readings, shots, note)

    def ring13(self) -> None:
        """V2 环 13 通知中心：角标能点开、列表有内容、标一次已读要看见角标真的动。"""
        self.ensure_login()
        assert self.page is not None
        page = self.page

        def _unread_count():
            """面板自己那句「至少 N 条未读通知」——它是后端现读的那一格。"""
            text = "".join(page.locator("[data-testid=notification-panel]").all_inner_texts()[:1])
            found = re.findall(r"(\d+)\s*条未读", text)
            return int(found[0]) if found else None

        unread_before = None
        unread_after = None
        trigger = page.locator("[data-testid=notification-trigger]")
        if trigger.count() == 0:
            self.open_screen("nav-chat", "chat-panel")
            trigger = page.locator("[data-testid=notification-trigger]")
        badge_before = page.locator("[data-testid=notification-badge]").all_inner_texts()
        shots: list[dict[str, Any]] = []
        opened = False
        rows = 0
        marked = False
        if trigger.count():
            trigger.first.click()
            opened = bool(wait_for(lambda: page.locator("[data-testid=notification-panel]").count() > 0, 10))
            # 「正在读取通知」是产品自己的加载脸：骨架还没退场就取行数，是我这条尺子取早了。
            wait_for(lambda: page.locator("[data-testid=notification-row]").count() > 0
                     or page.locator("[data-testid=notification-list]").count() > 0, 15)
            rows = page.locator("[data-testid=notification-row]").count()
            shots.append(self.shot("v2-r13-notification-panel.png"))
            unread_before = _unread_count()
            mark = page.locator("[data-testid=notification-mark-read]")
            if mark.count():
                mark.first.click()
                wait_for(lambda: _unread_count() != unread_before, 12)
                unread_after = _unread_count()
                marked = True
        badge_after = page.locator("[data-testid=notification-badge]").all_inner_texts()
        readings = {
            "trigger_on_screen": trigger.count(),
            "panel_opened": opened,
            "still_reading_note": page.locator("[data-testid=notification-panel]").all_inner_texts()[:1][0][:60]
            if page.locator("[data-testid=notification-panel]").count() else [],
            "rows_in_panel": rows,
            "badge_before": badge_before,
            "badge_after": badge_after,
            "mark_read_clicked": marked,
        }
        dropped = unread_before is not None and unread_after == unread_before - 1
        readings["unread_panel_before"] = unread_before
        readings["unread_panel_after"] = unread_after
        status = "达" if (opened and rows > 0 and marked and dropped) else "未达"
        note = "" if status == "达" else (
            "未达差在点完「标记已读」之后面板自己那句未读数没准时少一枚"
            "（两态记在 unread_panel_before / unread_panel_after）。角标那两态严重程度只当读数"
            "：同一轮里前面那几环会自己长出新通知（10-07 19:5x 现读点完已读反而 88+ → 94+）。"
        )
        self.finish(13, "通知中心", status, readings, shots, note)

    def ring14(self) -> None:
        """V2 环 14 一次运行的关键 Trace：选一次运行，屏上要列得出阶段与耗时。"""
        self.ensure_login()
        assert self.page is not None
        nav = self._goto("/traces", "trace-panel")
        page = self.page
        wait_for(lambda: page.locator("[data-testid=runs-cell]").get_attribute("data-face")
                 in ("ready", "empty", "failure"), 25)
        runs = page.locator("[data-testid^=task-card-] button")
        runs_readout = page.locator("[data-testid=runs-cell]").all_inner_texts()[:6]
        events = 0
        events_pairs = []
        picked = False
        available = runs.count()
        if runs.count():
            runs.first.click()
            disclosure = page.get_by_text("查看完整记录", exact=True)
            picked = bool(wait_for(lambda: disclosure.is_visible(), 20))
            if picked:
                disclosure.click()
            # 屏上那句话才算数：「服务端说这一条运行记了 N 条，这一屏读出的 M 条」。表格单元格
            # 没有专用 testid，拿 .count() 数格子是这条尺子不周（18:3x 实测屏上写着 68 条、
            # 格子只数出 1 枚，那一发未达是尺子的红）。
            readout = page.locator("[data-testid=events-count]").all_inner_texts()[:1]
            digits = [int(x) for text in readout for x in re.findall(r"\d+", text)]
            events = min(digits) if digits else 0
            events_pairs = digits[:2]
        shots = [self.shot("v2-r14-trace-run.png")]
        readings = {
            "nav": nav,
            "runs_on_screen": runs.count(),
            "runs_readout": runs_readout,
            "run_picked": picked,
            "available_records": available,
            "event_cells": events,
            "events_digits_on_screen": events_pairs,
            "events_count_readout": page.locator("[data-testid=events-count]").all_inner_texts()[:2],
        }
        status = "达" if (runs.count() > 0 and events >= 2) else "未达"
        note = "" if status == "达" else (
            "未达差在运行列表是空的、或选完一次运行屏上列不出阶段（屏上那句读数记在 "
            "events_count_readout 与 events_digits_on_screen）。"
        )
        self.finish(14, "一次运行的关键 Trace", status, readings, shots, note)

    def ring15(self) -> None:
        """V2 环 15 知识图谱登记并读回：屏上登记一条关系，刷新以后列表里要读得回它。"""
        self.ensure_login()
        assert self.page is not None
        graph_principal = None
        if not self.page.evaluate("() => !!localStorage.getItem('eb_department')"):
            graph_principal = (self.page, self.context, self.principal)
            scoped_page = self.new_principal(SECOND_USER, env_key(self.args.env_file, SECOND_PASS_KEY))
            self.page, self.context, self.principal = scoped_page, scoped_page.context, "secondary"
        nav = self._goto("/graph", "graph-panel")
        page = self.page
        marker = "走查主体" + self.nonce
        fields = page.locator(".form-grid input")
        filled = fields.count()
        shots: list[dict[str, Any]] = []
        saved = False
        if filled >= 4:
            fields.nth(0).fill(marker)
            fields.nth(1).fill("依赖")
            fields.nth(2).fill("走查客体")
            fields.nth(3).fill("r694 走查")
            page.click("[data-testid=save-relation]")
            wait_for(lambda: fields.nth(0).input_value() == ""
                     or page.locator("[data-testid=ui-error-state]").count() > 0, 20)
            saved = True
        reload_button = page.locator("[data-testid=reload-relations]")
        if reload_button.count():
            reload_button.first.click()
            page.wait_for_timeout(1200)
        wait_for(lambda: page.locator(".relation-item").filter(has_text=marker).count() > 0, 20)
        items = page.locator(".relation-item").all_inner_texts()
        shots.append(self.shot("v2-r15-graph-relations.png"))
        errors = page.locator("[data-testid=ui-error-state]").all_inner_texts()[:2]
        back = any(marker in text for text in items)
        readings = {
            "nav": nav,
            "form_fields_on_screen": filled,
            "save_clicked": saved,
            "marker": marker,
            "relation_items_on_screen": len(items),
            "relation_read_back": back,
            "relation_sample": [text.replace("\n", " | ")[:120] for text in items[:2]],
            "error_state_on_screen": errors,
        }
        status = "达" if (back) else "未达"
        note = "" if status == "达" else (
            "未达差在登记这一腿：屏上读数记了表单在位枚数、有没有点保存、以及错误态那一句原话。"
        )
        self.finish(15, "知识图谱写读回路", status, readings, shots, note)
        if graph_principal is not None:
            self.page, self.context, self.principal = graph_principal
            page.context.close()


    def ring16(self) -> None:
        """V2 环 16 管理员读数据列表：没有部门归属的管理员进「数据」屏要读得出列表。

        业主 2026-10-07 裁定「管理员不被要求与自己的资源同部门」，写侧已由 cba7d29 改口
        （admin 问一句柱状图，屏上终于有柱状图）；这一环钉读侧同一口径，不许这一句
        「你的账号还没有登记所属部门」把整张列表挡在屏外。
        """
        self.ensure_login()
        assert self.page is not None
        nav = self._goto("/data", "data-panel")
        settled = wait_for(
            lambda: self.page.locator("[data-testid=ui-error-state]").count() > 0
            or self.page.locator("[data-testid=data-file-item]").count() > 0, 20)
        rows = self.page.locator("[data-testid=data-file-item]").count()
        faces = self.page.locator("[data-testid=ui-error-state]").all_inner_texts()[:2]
        call = self.api("/data-files")
        detail = None
        if isinstance(call, dict) and isinstance(call.get("body"), dict):
            detail = call["body"].get("detail")
        shots = [self.shot("v2-r16-admin-data-list.png")]
        ok = bool(settled) and isinstance(call, dict) and call.get("status") == 200 and rows > 0 and not faces
        readings = {
            "nav": nav,
            "settled": bool(settled),
            "principal": self.principal,
            "http_status": call.get("status") if isinstance(call, dict) else None,
            "detail_code": detail,
            "file_rows_on_screen": rows,
            "error_face_on_screen": [f.replace("\n", " | ")[:200] for f in faces],
        }
        status = "达" if ok else "未达"
        note = "" if ok else (
            "未达差在读侧还按部门定范围：GET /data-files 对无部门的管理员交回 "
            + str(detail) + "（写侧 cba7d29 已放行，读侧未跟上）。"
        )
        self.finish(16, "管理员读数据列表", status, readings, shots, note)

    def _select_option(self, scope: str, wanted: str) -> bool:
        """屏上那几枚下拉都是 UiSelect：点触发器开列表，再点认得出的那一行。"""
        page = self.page
        assert page is not None
        trigger = page.locator("%s [data-testid=ui-select-trigger]" % scope)
        if trigger.count() == 0:
            return False
        trigger.first.click()
        page.wait_for_timeout(400)
        opts = page.locator("[data-testid=ui-select-list] li, [data-testid=ui-select-list] button")
        for index in range(opts.count()):
            if wanted in (opts.nth(index).inner_text() or ""):
                opts.nth(index).click()
                page.wait_for_timeout(400)
                return True
        page.keyboard.press("Escape")
        return False

    def ring17(self) -> None:
        """V2 环 17 交成果拿得回来：屏上列出产物，点开一枚图表当场看得见图；删除是两步且撤得回。"""
        self.ensure_login()
        assert self.page is not None
        page = self.page
        nav = self._goto("/artifacts", "artifacts-panel")
        items = page.locator("[data-testid=artifact-item]")
        listed = wait_for(lambda: items.count() > 0, 25)
        rows = items.count()
        kinds = [(items.nth(i).get_attribute("data-artifact-type") or "") for i in range(min(rows, 12))]
        shots = [self.shot("v2-r17-artifacts-list.png")]
        charts = [i for i, kind in enumerate(kinds) if "chart" in kind]
        shown = None
        if charts:
            items.nth(charts[0]).locator("[data-testid=artifact-open]").first.click()
            fig = page.locator("[data-testid=artifact-preview]")
            if wait_for(lambda: fig.count() > 0, 25):
                wait_for(lambda: page.evaluate(
                    "() => { const i = document.querySelector('[data-testid=artifact-preview] img');"
                    " return Boolean(i && i.complete && i.naturalWidth > 0); }"), 20)
                shown = page.evaluate(
                    "() => { const i = document.querySelector('[data-testid=artifact-preview] img');"
                    " return i ? { natural: i.naturalWidth + 'x' + i.naturalHeight,"
                    " src_head: (i.currentSrc || i.src || '').slice(0, 48) } : null; }")
                shots.append(self.shot("v2-r17-chart-preview.png"))
        two_step = False
        cancelled = False
        if rows:
            items.first.locator("[data-testid=artifact-delete]").first.click()
            cancel = page.locator("[data-testid=artifact-delete-cancel]")
            two_step = bool(wait_for(lambda: cancel.count() > 0, 8))
            if two_step:
                cancel.first.click()
                cancelled = bool(wait_for(lambda: cancel.count() == 0, 8))
        rows_after = items.count()
        readings = {
            "nav": nav,
            "principal": self.principal,
            "artifact_rows_on_screen": rows,
            "listed": bool(listed),
            "types_on_screen": kinds,
            "chart_preview_decoded": shown,
            "delete_is_two_step": two_step,
            "delete_cancelled": cancelled,
            "artifact_rows_after_cancel": rows_after,
            "first_two_rows": [t.replace("\n", " | ")[:90] for t in items.all_inner_texts()[:2]],
        }
        ok = bool(listed) and rows > 0 and bool(shown and shown.get("natural", "0x0") != "0x0") \
            and two_step and cancelled and rows_after == rows
        status = "达" if ok else "未达"
        note = "" if status == "达" else (
            "未达差在哪一格照读数认：列不出产物看 artifact_rows_on_screen，点开拿不到图看"
            "chart_preview_decoded，删除不两步或撤不回看 delete_is_two_step 与 delete_cancelled。"
        )
        self.finish(17, "交成果列表与拿回", status, readings, shots, note)

    def ring18(self) -> None:
        """V2 环 18 我的账号：四格身份读得出来，职位改一次当场读得回，再改回去不留痕。"""
        self.ensure_login()
        assert self.page is not None
        page = self.page
        nav = self._goto("/profile", "profile-panel")
        wait_for(lambda: page.locator("[data-testid=profile-cells]").count() > 0
                 or page.locator("[data-testid=ui-error-state]").count() > 0, 25)
        cells = {key: page.locator("[data-testid=cell-%s-value]" % key).all_inner_texts()[:1]
                 for key in ("username", "role", "clearance")}
        department = page.locator("[data-testid=cell-department] .profile-value").all_inner_texts()[:1]
        edit = page.locator("[data-testid=profile-edit]")
        shots = [self.shot("v2-r18-profile-before.png")]
        marker = "走查职位" + self.nonce
        original = edit.locator("input").first.input_value() if edit.count() else ""
        wrote = False
        if edit.count():
            edit.locator("input").first.fill(marker)
            edit.locator(".profile-actions button").first.click()
            wrote = bool(wait_for(lambda: page.locator("[data-testid=profile-saved]").count() > 0
                                  or page.locator("[data-testid=profile-write-face]").count() > 0, 20))
        receipt = page.locator("[data-testid=profile-saved]").all_inner_texts()[:1]
        failure = page.locator("[data-testid=profile-write-face]").all_inner_texts()[:1]
        page.reload(wait_until="load")
        page.wait_for_selector("[data-testid=profile-panel]", timeout=20000)
        wait_for(lambda: page.locator("[data-testid=profile-edit] input").count() > 0, 20)
        page.wait_for_timeout(600)
        read_back = page.locator("[data-testid=profile-edit] input").first.input_value()
        restored = False
        if read_back == marker:
            page.locator("[data-testid=profile-edit] input").first.fill(original)
            page.locator("[data-testid=profile-edit] .profile-actions button").first.click()
            page.reload(wait_until="load")
            page.wait_for_selector("[data-testid=profile-panel]", timeout=20000)
            wait_for(lambda: page.locator("[data-testid=profile-edit] input").count() > 0, 20)
            page.wait_for_timeout(600)
            restored = page.locator("[data-testid=profile-edit] input").first.input_value() == original
        shots.append(self.shot("v2-r18-profile-readback.png"))
        identity = all(bool(cells.get(key)) for key in ("username", "role", "clearance"))
        readings = {
            "nav": nav,
            "principal": self.principal,
            "identity_cells": cells,
            "department_cell": department,
            "position_written": wrote,
            "position_marker": marker,
            "position_read_back": read_back,
            "position_restored": restored,
            "save_receipt": [t.replace("\n", " | ")[:120] for t in receipt],
            "write_failure_face": [t.replace("\n", " | ")[:160] for t in failure],
        }
        ok = identity and wrote and read_back == marker and restored
        status = "达" if ok else "未达"
        note = "" if status == "达" else (
            "未达差在：四格身份读不全看 identity_cells，改完刷新读不回看 position_read_back，"
            "被产品拒绝看 write_failure_face 那一句原话。"
        )
        self.finish(18, "我的账号读得出改得回", status, readings, shots, note)

    def ring19(self) -> None:
        """V2 环 19 账号与角色：屏上开通一枚走查账号→名册读得回→调部门读得回→删掉不再有它。"""
        self.ensure_login()
        assert self.page is not None
        page = self.page
        nav = self._goto("/admin", "admin-panel")
        rows = page.locator("[data-testid=admin-users-rows]")
        wait_for(lambda: rows.count() > 0, 25)
        account = "walk" + self.nonce
        password = "Walk!" + self.nonce + "9"
        shots = [self.shot("v2-r19-admin-roster.png")]
        page.click("[data-testid=open-create]")
        page.wait_for_timeout(500)
        fields = page.locator("[data-testid=create-username] input")
        created = False
        if fields.count():
            fields.first.fill(account)
            page.locator("[data-testid=create-password] input").first.fill(password)
            self._select_option("[data-testid=create-role]", "员工")
            page.locator("[data-testid=create-department] input").first.fill("市场部")
            page.click("[data-testid=submit-create]")
            created = bool(wait_for(lambda: rows.filter(has_text=account).count() > 0, 25))
        shots.append(self.shot("v2-r19-created.png"))
        dept_moved = False
        department_read = []
        if created:
            self._select_option("[data-testid=pick-target]", account)
            opener = page.locator("[data-testid=open-department]")
            if opener.count():
                opener.first.click()
                page.wait_for_timeout(500)
                box = page.locator("[data-testid=department-value] input")
                if box.count():
                    box.first.fill("财务部")
                    page.click("[data-testid=submit-department]")
                    dept_moved = bool(wait_for(
                        lambda: "财务部" in " ".join(rows.filter(has_text=account).all_inner_texts()), 25))
                department_read = rows.filter(has_text=account).all_inner_texts()[:1]
        shots.append(self.shot("v2-r19-department.png"))
        deleted = False
        if created:
            self._select_option("[data-testid=pick-target]", account)
            opener = page.locator("[data-testid=open-delete]")
            if opener.count():
                opener.first.click()
                page.wait_for_timeout(500)
                confirm = page.locator("[data-testid=confirm-delete]")
                if confirm.count():
                    confirm.first.click()
                    deleted = bool(wait_for(lambda: rows.filter(has_text=account).count() == 0, 25))
        reload_button = page.locator("[data-testid=reload-users]")
        if reload_button.count():
            reload_button.first.click()
            page.wait_for_timeout(1500)
        gone = rows.filter(has_text=account).count() == 0
        shots.append(self.shot("v2-r19-deleted.png"))
        readings = {
            "nav": nav,
            "principal": self.principal,
            "account": account,
            "roster_rows_on_screen": rows.count(),
            "created_and_listed": created,
            "department_changed": dept_moved,
            "department_row_text": [t.replace("\n", " | ")[:160] for t in department_read],
            "deleted": deleted,
            "gone_after_reload": gone,
        }
        ok = created and dept_moved and deleted and gone
        status = "达" if ok else "未达"
        note = "" if status == "达" else (
            "未达差在哪一步记在哪一格：开不出来看 created_and_listed，调部门读不回看 "
            "department_changed，删不掉看 deleted 与 gone_after_reload。"
        )
        self.finish(19, "账号与角色开改删一圈", status, readings, shots, note)

    def ring20(self) -> None:
        """V2 环 20 服务等级目标：三档各自「今天怎么说」读得出来，且没量过的事不许画成达成。

        判据按这屏自己的设计写（frontend/src/components/SloPanel.vue 判据 A）：今天三档的
        target_status 一律 awaiting_real_samples、样本池是每进程内存，所以屏上**本来就不该**
        有毫秒数。这一环钉的是三件事：三档都在、每档说得出样本池与欠多少、没量过时不许出现
        「达成」那两个字。量不到毫秒这笔账另记 B20，不在这里蒙过去。
        """
        self.ensure_login()
        assert self.page is not None
        page = self.page
        nav = self._goto("/slo", "slo-panel")
        tiers = page.locator("[data-testid=slo-tier]")
        settled = wait_for(lambda: tiers.count() > 0
                           or page.locator("[data-testid=slo-failure]").count() > 0, 25)
        tier_count = tiers.count()
        tier_results = []
        for tier in tiers.all():
            choice = tier.inner_text()
            tier.click()
            result = page.get_by_test_id("slo-numbers").inner_text()
            tier_results.append({
                "choice": choice,
                "result": result,
                "supported": "总耗时达标" not in choice or "约每 20 次中有 19 次" in result,
            })
        if tier_count:
            tiers.first.click()
        for label in ("时间怎么算？查看详细读数", "统计范围与样本要求"):
            detail = page.get_by_text(label, exact=True)
            if detail.count():
                detail.click()
        observed = [t.replace("\n", " | ").strip()
                    for t in page.locator("[data-testid=slo-observed]").all_inner_texts()]
        reasons = [t.replace("\n", " | ").strip()
                   for t in page.locator("[data-testid=slo-reason]").all_inner_texts()]
        blockers = [t.replace("\n", " | ").strip()
                    for t in page.locator("[data-testid=slo-blocker]").all_inner_texts()]
        head = {key: (page.locator("[data-testid=slo-%s]" % key).all_inner_texts() or [""])[0].strip()
                for key in ("target-status", "percentile-source", "requested-by", "floor")}
        pool = [t.replace("\n", " | ").strip()
                for t in page.locator("[data-testid=slo-pool-numbers]").all_inner_texts()]
        failures = [t.replace("\n", " | ").strip()
                    for t in page.locator("[data-testid=slo-failure]").all_inner_texts()]
        whole = page.locator("[data-testid=slo-panel]").inner_text() if settled else ""
        shots = [self.shot("v2-r20-slo.png")]
        digits = re.findall(r"(\d[\d,]*)\s*(?:次请求|(?:个|枚)请求窗口)", " ".join(observed + pool))
        shortfalls = [int(x) for x in re.findall(r"(?:还欠|还差)\D{0,4}(\d+)", whole)]
        unsupported = [row["choice"] for row in tier_results if not row["supported"]]
        every_tier_talks = tier_count == 3 and len(observed) == 3 and all(observed)
        ok = bool(settled) and every_tier_talks and not failures and bool(head["target-status"]) \
            and digits and not unsupported
        readings = {
            "nav": nav,
            "principal": self.principal,
            "settled": bool(settled),
            "tiers_on_screen": tier_count,
            "tier_sample_sentences": [t[:150] for t in observed],
            "sample_pool_digits": digits,
            "shortfall_cells": shortfalls[:6],
            "head_cells": head,
            "reason_lines": [t[:120] for t in reasons[:6]],
            "blocker_lines": [t[:120] for t in blockers[:6]],
            "unattributed_pool": [t[:200] for t in pool],
            "failure_face": failures[:2],
            "tier_results": tier_results,
            "unsupported_claims": unsupported,
        }
        status = "达" if ok else "未达"
        note = "" if ok else (
            "未达差在哪一格照读数认：三档不齐看 tiers_on_screen，某一档没说出样本池看 "
            "tier_sample_sentences，缺少读数却显示达标看 unsupported_claims，整屏失败看 failure_face。"
        )
        self.finish(20, "服务等级目标三档各自说得清", status, readings, shots, note)

    def ring21(self) -> None:
        """V2 环 21 评测报告：屏上列得出题集与跑过的报告，总数那格读得出数字。"""
        self.ensure_login()
        assert self.page is not None
        page = self.page
        nav = self._goto("/evaluations", "evaluations-panel")
        wait_for(lambda: page.locator("[data-testid=eval-sets-table]").count() > 0
                 or page.locator("[data-testid=evaluations-failure]").count() > 0
                 or page.locator("[data-testid=evaluations-empty]").count() > 0, 25)
        for label in ("查看服务器上的题目清单", "查看从服务器保存的报告"):
            detail = page.get_by_text(label, exact=True)
            if detail.count():
                detail.click()
        sets_rows = page.locator("[data-testid=eval-sets-table] tbody tr").count()
        reports_rows = page.locator("[data-testid=eval-reports-table] tbody tr").count()
        total = page.locator("[data-testid=eval-total]").all_inner_texts()[:1]
        metrics = page.locator("[data-testid=eval-report-metrics]").all_inner_texts()[:1]
        failures = page.locator("[data-testid=evaluations-failure]").all_inner_texts()[:1]
        empty = page.locator("[data-testid=evaluations-empty]").all_inner_texts()[:1]
        shots = [self.shot("v2-r21-evaluations.png")]
        digits = [x for x in __import__("re").findall(r"\d+", " ".join(total))]
        ok = sets_rows > 0 and not failures and bool(digits)
        status = "达" if ok else "未达"
        note = "" if status == "达" else (
            "未达差在屏上列不出题集或读不出总数：题集行数、报告行数、总数格、失败脸、空脸分别记在 "
            "sets_rows / reports_rows / total_cell / failure_face / empty_face。"
        )
        readings = {
            "nav": nav,
            "principal": self.principal,
            "sets_rows": sets_rows,
            "reports_rows": reports_rows,
            "total_cell": [t.replace("\n", " | ")[:80] for t in total],
            "report_metrics": [t.replace("\n", " | ")[:160] for t in metrics],
            "failure_face": [t.replace("\n", " | ")[:160] for t in failures],
            "empty_face": [t.replace("\n", " | ")[:120] for t in empty],
        }
        self.finish(21, "评测报告屏读得出", status, readings, shots, note)

def _ordered(items: Any) -> list[Any]:
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _row_is_retrievable(text: str) -> bool:
    return "已可检索" in (text or "")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="R694 前端九环走查驱动")
    parser.add_argument("--base-url", default="http://localhost/")
    parser.add_argument("--env-file", required=True, help="deploy/.env.server 的路径（按键名取值，值不落纸）")
    parser.add_argument("--out", default="docs/testing/walkthrough-2026-10-06")
    parser.add_argument("--rings", default="1,2,3,4,5,6,7,8,9")
    parser.add_argument("--fixture", default="docs/testing/rehearse-run6-summary.txt")
    parser.add_argument("--fixture-name", default="")
    parser.add_argument("--question", default="费用报销需要经过哪些审批环节？")
    parser.add_argument("--analysis-question", default="按月份统计报销金额，并画一张柱状图")
    parser.add_argument("--report-question", default="请生成一份 2026 年上半年经营情况分析报告，并导出成报告文件")
    parser.add_argument("--data-table", default="报销")
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="起手清空账本再跑：正式那一遍必须只装这一遍的读数，不留上一笔的旧环",
    )
    parser.add_argument(
        "--chat-lane",
        default="",
        help="环 5 在屏上选哪一档发问（「问答档」／「分析档」／「报告档」，空串＝不碰选择框，"
             "与今天的九环逐字同形）。点名问答档时另问一句带算数词的话，把步子牌裁一张（B19）。",
    )
    parser.add_argument(
        "--chip-question",
        default="各部门的报销金额排名是怎样的？",
        help="与 --chat-lane 同用：问法里带 data_kw 的那一句，专门用来照出牌子与档位对不对得上。",
    )
    parser.add_argument(
        "--artifact-user",
        default=ARTIFACT_USER_DEFAULT,
        help="环7／环8 用哪一枚属主账号问话（部门里、档位够的那一枚）；传空串退回主账号",
    )
    parser.add_argument(
        "--no-stage-fixture",
        action="store_true",
        help="不复制本轮唯一档名，直接喂 --fixture 原件（只为复现「同名档只开新版本」那一格）",
    )
    return parser


def stage_run_fixture(source: Path, out: Path) -> Path:
    """每一轮都喂一枚库里从没出现过的档名。

    同名档只会给老档开一个新版本，列表那一格的计数不按 +1 走，环 3 的
    count_delta 就把「尺子重复喂料」判成产品回归（10-07 09:20 实测
    fixture_already_in_corpus_before_upload=1、count_delta=0，而屏上写着已可检索）。
    档名带本轮时刻，正文再带一行同刻的样本编号，两头都不可能与上一笔撞车。
    """
    run_id = time.strftime("%Y%m%d-%H%M%S")
    dest_dir = out / "fixtures"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / ("smoke-" + run_id + (source.suffix or ".txt"))
    payload = source.read_bytes()
    if source.suffix.lower() in (".txt", ".md", ".csv"):
        payload += ("\n\n[smoke-run " + run_id + "] \u672c\u8f6e\u8d70\u67e5\u6837\u672c\u7f16\u53f7\uff1a" + run_id + "\n").encode("utf-8")
    dest.write_bytes(payload)
    return dest


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fixture = Path(args.fixture)
    if not fixture.is_absolute():
        fixture = Path(__file__).resolve().parents[1] / args.fixture
    args.fixture_source = str(fixture)
    if not args.no_stage_fixture:
        fixture = stage_run_fixture(fixture, Path(args.out))
    args.fixture = str(fixture)
    rings = [int(x) for x in args.rings.split(",") if x.strip()]
    methods = {
        1: "ring1", 2: "ring2", 3: "ring3", 4: "ring4", 5: "ring5",
        6: "ring6", 7: "ring7", 8: "ring8", 9: "ring9",
        10: "ring10", 11: "ring11", 12: "ring12", 13: "ring13", 14: "ring14", 15: "ring15",
        16: "ring16",
        17: "ring17", 18: "ring18", 19: "ring19", 20: "ring20", 21: "ring21",
    }
    with Walk(args) as walk:
        for ring in rings:
            getattr(walk, methods[ring])()
        walk.ledger.set_root("finished_at", stamp())
    print(json.dumps({"rings": rings, "out": str(Path(args.out))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

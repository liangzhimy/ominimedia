/**
 * OmniMedia Studio v2.0 Console Router & Global State Coordinator.
 */
import { api, closeModal, escapeHtml, eventSocket, openModal, toast } from "./api.js";
import { renderOverview } from "./views/overview.js";
import { renderSources } from "./views/sources.js";
import { renderFactory } from "./views/factory.js";
import { renderPipelines } from "./views/pipelines.js";
import { renderAccounts } from "./views/accounts.js";
import { renderExecutors } from "./views/executors.js";
import { renderPublish } from "./views/publish.js";
import { renderSettings } from "./views/settings.js";
import { renderCalendar } from "./views/calendar.js";
import { renderIntelligence } from "./views/intelligence.js";
import { renderStudioHub } from "./views/studio_hub.js";
import { initV3Enhancements } from "./v3_enhancements.js";
import { initV4PrismShell } from "./v4_prism_shell.js";

const VIEW_REGISTRY = {
  overview: {
    title: "总览驾驶舱",
    subtitle: "Prism Atelier 创意主控台 · 全自动无人值守内容工厂 · 实时质量与节点态势",
    render: renderOverview,
  },
  studio_hub: {
    title: "创意工坊与爆款实验室",
    subtitle: "10+ 跨平台爆款模板市场 · 一键全链路战役 · 6 轴爆款评分雷达 · 6 维工程质量自愈",
    render: renderStudioHub,
  },
  sources: {
    title: "全球信源与事件聚类池",
    subtitle: "国内外前沿热点双向抓取 · 万能 URL/YouTube 即时投喂 · 72h 语义去重与多源共振",
    render: renderSources,
  },
  factory: {
    title: "AI 内容与视频工厂",
    subtitle: "冻结母稿与证据溯源 · SSE 流式生产 · 信息图渲染 · 分镜时间轴编辑 · 真机安全区仿真",
    render: renderFactory,
  },
  pipelines: {
    title: "全自动管道与增长引擎",
    subtitle: "拖拽连线 DAG 画布 · Breaking Sprint · A/B 封面赛马 · 自动互动与养号 · 自进化 Prompt 回滚",
    render: renderPipelines,
  },
  calendar: {
    title: "全局排期日历与团队协作",
    subtitle: "14 天可视化排期拖拽重排 · 黄金发布时段推荐 · 同账号 30 分钟防碰撞 · 审计日志与甲方只读预览",
    render: renderCalendar,
  },
  intelligence: {
    title: "品牌知识库 · 竞品雷达 · 合规体检 · 变现 ROI",
    subtitle: "私有 Brand Kit RAG 检索 · 3× 异常爆款逆向拆解 · 广告法违禁词实时高亮 · 变现短链与成本 ROI 看板",
    render: renderIntelligence,
  },
  accounts: {
    title: "账号矩阵与三模路由",
    subtitle: "18+ 国内外平台 · 智能降级链 · 一键扫码登录向导 · 指纹浏览器 CDP / ADB 设备绑定",
    render: renderAccounts,
  },
  executors: {
    title: "执行集群与实时风控接管台",
    subtitle: "分布式节点配对令牌 · 地域网络隔离 · 可点击拖拽远程画面接管与断点续跑",
    render: renderExecutors,
  },
  publish: {
    title: "发布状态机与数据复盘",
    subtitle: "幂等任务队列 · 四引擎降级轨迹 · 24h/7d 跨平台数据回流与复盘",
    render: renderPublish,
  },
  settings: {
    title: "系统设置中心",
    subtitle: "AES-256-GCM 加密模型路由 · 飞书/钉钉/Telegram 告警通路 · 连通性一键诊断 · API Key 管理",
    render: renderSettings,
  },
};

let currentView = "overview";

export async function navigateTo(viewKey, params = {}) {
  const meta = VIEW_REGISTRY[viewKey] || VIEW_REGISTRY.overview;
  currentView = viewKey in VIEW_REGISTRY ? viewKey : "overview";

  document.querySelectorAll("#mainNav .nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === currentView);
  });
  document.getElementById("viewTitle").textContent = meta.title;
  document.getElementById("viewSubtitle").textContent = meta.subtitle;

  const container = document.getElementById("viewContainer");
  container.innerHTML = `<div class="loading-box">正在加载「${escapeHtml(meta.title)}」...</div>`;

  try {
    await meta.render(container, { navigateTo, refreshGlobalHeader, params });
  } catch (err) {
    container.innerHTML = `<div class="card"><h3 style="color:var(--red);">加载失败</h3><p>${escapeHtml(err.message)}</p></div>`;
    toast(`视图加载错误: ${err.message}`, "err");
  }
}

export async function refreshGlobalHeader() {
  try {
    const me = await api("/api/auth/me");
    document.getElementById("wsName").textContent = `${me.workspace_name} (${me.username})`;
    const ov = await api("/api/publish/overview");
    const sched = ov.scheduler?.running ? "常驻调度器：运行中" : "调度器：已暂停";
    document.getElementById("schedulerPill").textContent = `${sched} · 在线节点 ${ov.kpis.online_executors}`;

    const banner = document.getElementById("globalRiskBanner");
    if (ov.risk_alerts && ov.risk_alerts.length > 0) {
      banner.classList.remove("hidden");
      banner.innerHTML = `
        <span>⚠ 当前有 ${ov.risk_alerts.length} 个任务触发平台风控（${escapeHtml(ov.risk_alerts[0].platform)} / ${escapeHtml(ov.risk_alerts[0].risk_type)}），对应账号队列已自动锁定保护。</span>
        <button class="btn btn-danger btn-sm" id="bannerGoTakeover">立即前往实时画布接管 →</button>
      `;
      document.getElementById("bannerGoTakeover")?.addEventListener("click", () => navigateTo("executors"));
    } else {
      banner.classList.add("hidden");
    }
  } catch {
    document.getElementById("wsName").textContent = "未登录（点击下方登录）";
  }
}

function showAuthModal() {
  openModal(
    "工作区身份认证（JWT / API Key）",
    `
    <div class="form-grid">
      <div class="form-field">
        <label class="form-label">用户名</label>
        <input id="loginUser" type="text" value="admin" />
      </div>
      <div class="form-field">
        <label class="form-label">密码</label>
        <input id="loginPass" type="password" value="omni-admin-v2" />
      </div>
      <div class="form-field full">
        <label class="form-label">或输入 X-API-Key（可选，覆盖 JWT）</label>
        <input id="loginApiKey" type="text" placeholder="omni_live_..." value="${escapeHtml(localStorage.getItem("omni_api_key") || "")}" />
      </div>
    </div>
    <div class="btn-row" style="margin-top:16px;">
      <button class="btn btn-primary" id="doLoginBtn">登录并保存凭证</button>
      <button class="btn btn-secondary" id="doLogoutBtn">退出登录</button>
    </div>
    `
  );
  document.getElementById("doLoginBtn").onclick = async () => {
    const apiKey = document.getElementById("loginApiKey").value.trim();
    if (apiKey) localStorage.setItem("omni_api_key", apiKey);
    else localStorage.removeItem("omni_api_key");
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: {
          username: document.getElementById("loginUser").value.trim(),
          password: document.getElementById("loginPass").value,
        },
      });
      localStorage.setItem("omni_jwt_token", res.access_token);
      toast(`欢迎回来，${res.user.username}`);
      closeModal();
      await refreshGlobalHeader();
      await navigateTo(currentView);
    } catch (err) {
      toast(`登录失败：${err.message}`, "err");
    }
  };
  document.getElementById("doLogoutBtn").onclick = async () => {
    localStorage.removeItem("omni_jwt_token");
    localStorage.removeItem("omni_api_key");
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    toast("已清除会话凭证");
    closeModal();
    await refreshGlobalHeader();
  };
}

function bootstrap() {
  document.querySelectorAll("#mainNav .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.view));
  });
  document.getElementById("btnRefreshView").addEventListener("click", () => navigateTo(currentView));
  document.getElementById("btnAuthModal").addEventListener("click", showAuthModal);
  document.getElementById("modalCloseBtn").addEventListener("click", closeModal);
  document.getElementById("modalBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "modalBackdrop") closeModal();
  });

  eventSocket.connect();
  eventSocket.onEvent((msg) => {
    if (msg.event === "alert.triggered") {
      toast(`告警：${msg.payload?.title || "系统通知"}`, msg.payload?.severity === "critical" ? "err" : "ok");
      refreshGlobalHeader();
    } else if (msg.event === "executor.online" || msg.event === "executor.offline") {
      toast(`执行节点 ${msg.payload?.name || ""} 已${msg.event === "executor.online" ? "上线" : "离线"}`);
      refreshGlobalHeader();
    } else if (msg.event === "publish.completed") {
      toast(`发布完成：${msg.payload?.platform} (${msg.payload?.driver})`);
      refreshGlobalHeader();
    }
  });

  initV3Enhancements({ navigateTo, refreshGlobalHeader });
  initV4PrismShell({ navigateTo, refreshGlobalHeader });
  refreshGlobalHeader();
  navigateTo("overview");
}

bootstrap();

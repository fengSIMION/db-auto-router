const state = {
  token: "",
  backend: null,
  rows: [],
  visibleRows: [],
  filters: { workspace: "", keyword: "", type: "", defaultOnly: false, confirmOnly: false },
  selectedIndex: -1,
  browser: {
    row: null,
    tables: [],
    currentTable: "",
    comments: {},
    activeTab: "schema",
    sqlExpanded: false,
  },
};

const projectPalette = ["#3B82F6", "#8B5CF6", "#10B981", "#F59E0B", "#EF4444", "#14B8A6", "#64748B"];
const projectColorMap = new Map();

class ApiError extends Error {
  constructor(body) {
    super(body?.error?.message || "请求失败");
    this.code = body?.error?.code || "API_ERROR";
    this.meta = body?.meta || {};
  }
}

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function isDesktopMode() {
  return new URLSearchParams(window.location.search).get("desktop") === "1" || Boolean(window.pywebview);
}

async function waitForPywebviewApi(timeout = 10000) {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    if (window.pywebview?.api?.get_session_token) return;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw new Error("桌面桥接初始化超时，请重启 DataPilot。");
}

async function initAuth() {
  if (window.DATAPILOT_NATIVE) {
    state.token = window.DATAPILOT_TOKEN || "";
  } else if (isDesktopMode()) {
    await waitForPywebviewApi();
    state.token = await window.pywebview.api.get_session_token();
  } else {
    state.token = window.DATAPILOT_TOKEN || "";
  }
  if (!state.token) {
    throw new Error("未获取到本地会话 Token，请通过 DataPilot 桌面应用启动。");
  }
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-Auth-Token": state.token,
      ...(options.headers || {}),
    },
  });
  let body;
  try {
    body = await response.json();
  } catch {
    throw new Error(`HTTP ${response.status}`);
  }
  if (!response.ok || body?.ok !== true) {
    throw new ApiError(body);
  }
  return body.data;
}

function toast(message, type = "success") {
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  const text = document.createElement("span");
  text.className = "toast-message";
  text.textContent = message;
  node.append(text);
  if (type === "error") {
    // 错误提示常驻：必须点 × 才关闭，避免一闪而过看不清失败原因
    const close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", "关闭提示");
    close.textContent = "×";
    close.addEventListener("click", () => node.remove());
    node.append(close);
  } else {
    setTimeout(() => node.remove(), 3200);
  }
  const openDialog = [...document.querySelectorAll("dialog[open]")].pop();
  let root = document.querySelector("#toast-root");
  if (openDialog) {
    root = openDialog.querySelector(".dialog-toast-root");
    if (!root) {
      root = document.createElement("div");
      root.className = "dialog-toast-root";
      openDialog.append(root);
    }
  }
  root.append(node);
}

function setStatus(text) {
  document.querySelector("#status-bar").textContent = text;
}

function projectColor(dir) {
  if (!projectColorMap.has(dir)) {
    projectColorMap.set(dir, projectPalette[projectColorMap.size % projectPalette.length]);
  }
  return projectColorMap.get(dir);
}

async function loadBackend() {
  state.backend = await api("/api/backend");
  renderToolbar();
  renderHealthSummary();
}

async function loadDatasources() {
  try {
    state.rows = await api("/api/datasources");
  } catch (error) {
    state.rows = [];
    renderDatasources();
    setStatus(`数据源加载失败：${error.message}`);
    toast(error.message, "error");
    return;
  }
  state.selectedIndex = -1;
  populateFilterOptions();
  applyFilters();
  renderHealthSummary();
}

function healthTitle(row) {
  const health = row.health || {};
  const pool = row.pool || { total: 0 };
  const parts = [];
  parts.push(`状态: ${health.status === "up" ? "正常" : health.status === "down" ? "异常" : "未测试"}`);
  if (health.latency_ms != null) parts.push(`延迟: ${health.latency_ms} ms`);
  if (health.server_version) parts.push(`版本: ${health.server_version}`);
  if (health.last_tested_at) parts.push(`测试时间: ${health.last_tested_at}`);
  if (health.last_error) parts.push(`错误: ${health.last_error}`);
  parts.push(`连接池: ${pool.total || 0}`);
  return parts.join("\n");
}

function renderHealthSummary() {
  const node = document.querySelector("#health-summary");
  if (!node) return;
  const counts = { up: 0, down: 0, unknown: 0 };
  for (const row of state.rows || []) {
    const status = row.health?.status;
    if (status === "up") counts.up += 1;
    else if (status === "down") counts.down += 1;
    else counts.unknown += 1;
  }
  const pool = state.backend?.pool || { total: 0, max_size: 0 };
  node.textContent = `连接健康：正常 ${counts.up} · 异常 ${counts.down} · 未测试 ${counts.unknown} · 连接池 ${pool.total || 0}/${pool.max_size || 0}`;
}

async function testAllConnections() {
  const button = document.querySelector("#test-all");
  button.disabled = true;
  setStatus("正在测试全部数据源连接...");
  try {
    const results = await api("/api/datasources/test-all", { method: "POST" });
    const failed = results.filter((item) => !item.connected).length;
    await loadBackend();
    await loadDatasources();
    toast(`连接测试完成：成功 ${results.length - failed}，失败 ${failed}`, failed ? "error" : "success");
    setStatus(`连接测试完成：共 ${results.length} 个，失败 ${failed} 个`);
  } catch (error) {
    toast(error.message, "error");
    setStatus(`连接测试失败：${error.message}`);
  } finally {
    button.disabled = false;
  }
}

const AUDIT_TOOLS = [
  "query", "execute", "list_datasources", "refresh_datasources", "search_tables",
  "get_schema_info", "begin_transaction", "commit_transaction", "rollback_transaction",
  "list_transactions", "extend_transaction", "export_csv", "import_csv", "query_audit_log",
  "dump_database", "explain_query", "slow_queries", "db_health", "get_job_status",
  "list_jobs", "cancel_job", "list_active_queries", "cancel_query",
];

async function openAuditDialog() {
  if (!state.rows.length) await loadDatasources();
  const dialog = document.querySelector("#audit-dialog");
  dialog.innerHTML = `
    <div class="dialog-header"><h2>审计日志</h2><button data-close>关闭</button></div>
    <div class="dialog-body">
      <div class="audit-filters">
        <label>项目<select id="audit-project"><option value="">全部项目</option></select></label>
        <label>工作空间<select id="audit-workspace"><option value="">全部工作空间</option></select></label>
        <label>工具<select id="audit-tool"><option value="">全部工具</option></select></label>
        <label>数据源<select id="audit-db-code"><option value="">全部数据源</option></select></label>
        <label>天数<input id="audit-days" type="number" min="0" value="30"></label>
        <label>条数<input id="audit-limit" type="number" min="1" max="500" value="100"></label>
        <button id="audit-reset" class="filter-clear">重置</button>
        <button id="audit-refresh" class="primary">刷新</button>
      </div>
      <div id="audit-status" class="audit-status">加载中...</div>
      <div class="audit-table-wrap">
        <table id="audit-table">
          <colgroup><col style="width:160px"><col style="width:140px"><col style="width:110px"><col style="width:130px"><col style="width:70px"><col style="width:90px"><col></colgroup>
          <thead><tr><th>时间</th><th>项目</th><th>工具</th><th>数据源</th><th>状态</th><th>耗时(ms)</th><th>SQL / 详情</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  `;
  const uniqueSorted = (values) => [...new Set(values.filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, "zh-Hans-CN"));
  const projectSelect = dialog.querySelector("#audit-project");
  const workspaceSelect = dialog.querySelector("#audit-workspace");
  const datasourceSelect = dialog.querySelector("#audit-db-code");
  projectSelect.innerHTML = `<option value="">全部项目</option>${uniqueSorted(state.rows.map((row) => row.name || row.code))
    .map((value) => `<option value="${esc(value)}">${esc(value)}</option>`).join("")}`;
  workspaceSelect.innerHTML = `<option value="">全部工作空间</option>${uniqueSorted(state.rows.map((row) => row.dir))
    .map((value) => `<option value="${esc(value)}" title="${esc(value)}">${esc(value)}</option>`).join("")}`;
  datasourceSelect.innerHTML = `<option value="">全部数据源</option>${uniqueSorted(state.rows.map((row) => row.code))
    .map((value) => `<option value="${esc(value)}">${esc(value)}</option>`).join("")}`;
  const toolSelect = dialog.querySelector("#audit-tool");
  toolSelect.innerHTML = `<option value="">全部工具</option>${AUDIT_TOOLS
    .map((value) => `<option value="${value}">${value}</option>`).join("")}`;
  [projectSelect, workspaceSelect, datasourceSelect, toolSelect].forEach((select) =>
    select.addEventListener("change", loadAuditLogs));
  dialog.querySelector("#audit-reset").addEventListener("click", () => {
    projectSelect.value = "";
    workspaceSelect.value = "";
    datasourceSelect.value = "";
    toolSelect.value = "";
    dialog.querySelector("#audit-days").value = "30";
    dialog.querySelector("#audit-limit").value = "100";
    loadAuditLogs();
  });
  dialog.showModal();
  dialog.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", () => dialog.close()));
  dialog.querySelector("#audit-refresh").addEventListener("click", loadAuditLogs);
  dialog.querySelector("#audit-table tbody").addEventListener("click", (event) => {
    const toggle = event.target.closest(".audit-sql-toggle");
    if (!toggle) return;
    const cell = toggle.closest(".audit-sql-cell");
    const preview = cell.querySelector(".audit-sql-preview");
    const full = cell.querySelector(".audit-sql-full");
    const expanded = full.hidden;
    full.hidden = !expanded;
    preview.hidden = expanded;
    toggle.textContent = expanded ? "收起" : "展开";
  });
  loadAuditLogs();
}

async function loadAuditLogs() {
  const dialog = document.querySelector("#audit-dialog");
  if (!dialog.open) return;
  const status = dialog.querySelector("#audit-status");
  const button = dialog.querySelector("#audit-refresh");
  button.disabled = true;
  status.textContent = "加载中...";
  try {
    const params = new URLSearchParams();
    const projectName = dialog.querySelector("#audit-project").value;
    const workspaceDir = dialog.querySelector("#audit-workspace").value;
    const tool = dialog.querySelector("#audit-tool").value;
    const dbCode = dialog.querySelector("#audit-db-code").value;
    const days = Number(dialog.querySelector("#audit-days").value);
    const limit = Number(dialog.querySelector("#audit-limit").value);
    if (projectName) params.set("project_name", projectName);
    if (workspaceDir) params.set("workspace_dir", workspaceDir);
    if (dbCode) params.set("db_code", dbCode);
    if (tool) params.set("tool", tool);
    if (Number.isFinite(days) && days >= 0) params.set("days", String(days));
    if (Number.isFinite(limit) && limit > 0) params.set("limit", String(Math.min(500, Math.floor(limit))));
    const result = await api(`/api/audit?${params.toString()}`);
    const entries = result.entries || [];
    dialog.querySelector("#audit-table tbody").innerHTML = entries.length ? entries.map((entry) => {
      const ok = entry.status === "ok";
      const detail = entry.sql || entry.detail || "";
      const isLong = detail.length > 160;
      const preview = isLong ? `${detail.slice(0, 160)}...` : detail;
      return `<tr>
        <td>${esc(entry.ts || "")}</td>
        <td>${esc(entry.project_name || "-")}</td>
        <td>${esc(entry.tool || "")}</td>
        <td>${esc(entry.db_code || "")}</td>
        <td class="${ok ? "audit-ok" : "audit-error"}">${esc(entry.status || "")}</td>
        <td>${esc(entry.execution_time_ms ?? "")}</td>
        <td>
          <div class="audit-sql-cell">
            <span class="audit-sql-preview">${esc(preview)}</span>
            ${isLong ? `<button type="button" class="audit-sql-toggle">展开</button><pre class="audit-sql-full" hidden>${esc(detail)}</pre>` : ""}
          </div>
        </td>
      </tr>`;
    }).join("") : `<tr><td colspan="7"><div class="empty-state">暂无审计日志</div></td></tr>`;
    status.textContent = `${result.message ? `${result.message} · ` : ""}扫描 ${result.files_scanned || 0} 个文件 · 匹配 ${result.total_scanned || 0} 条 · ${result.scan_days ? `最近 ${result.scan_days} 天` : "不限天数"}`;
  } catch (error) {
    status.textContent = `加载失败：${error.message}`;
    toast(error.message, "error");
  } finally {
    button.disabled = false;
  }
}

async function openWorkspaceDir(dir) {
  if (!dir || dir === "*") {
    toast("该工作空间不是本地目录，无法打开", "error");
    return;
  }
  try {
    await api("/api/workspace/open", { method: "POST", body: JSON.stringify({ dir }) });
    toast(`已打开工作空间：${dir}`);
  } catch (error) {
    toast(error.message, "error");
  }
}

function renderToolbar() {
  const toolbar = document.querySelector("#toolbar-actions");
  const actions = [
    ["+ 添加", () => openDatasourceDialog(null), "primary"],
    ["编辑", () => openDatasourceDialog(selectedRow()), "secondary"],
    ["删除", deleteSelected, "danger"],
  ];
  toolbar.innerHTML = actions.map(([text, handler, variant]) =>
    `<button class="${variant}" data-action="${text}">${esc(text)}</button>`
  ).join("");
  toolbar.querySelectorAll("button").forEach((button, index) => {
    button.addEventListener("click", actions[index][1]);
  });
}

function renderDatasources() {
  const table = document.querySelector("#datasource-table");
  const headers = ["", "工作空间", "项目名称", "数据库名称", "类型", "地址", "用户", "默认", "审核"];
  table.querySelector("thead").innerHTML = `<tr>${headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr>`;
  table.querySelector("tbody").innerHTML = state.visibleRows.map((row, index) => `
    <tr data-index="${index}" class="${index === state.selectedIndex ? "selected" : ""}">
      <td><span class="project-bar" style="background:${projectColor(row.dir)}"></span><span class="health-dot ${row.health?.status === "up" ? "up" : row.health?.status === "down" ? "down" : "unknown"}" title="${esc(healthTitle(row))}"></span></td>
      <td title="${esc(row.dir)}" data-full="${esc(row.dir)}"><span class="cell-text workspace-text">${esc(row.dir)}</span></td>
      <td><span class="cell-text name-text">${esc(row.name)}</span></td>
      <td title="${esc(row.code)}"><span class="cell-text code-text">${esc(row.code)}</span></td>
      <td><span class="cell-text type-text">${esc(row.type)}</span></td>
      <td class="address-cell" title="${esc(row.url)}"><span class="cell-text address-text">${esc(row.url)}</span></td>
      <td><span class="cell-text user-text">${esc(row.user)}</span></td>
      <td>${row.default ? "✓" : ""}</td>
      <td>${row.confirm ? "✓" : "✗ 免"}</td>
    </tr>
  `).join("");
  table.querySelectorAll("tbody tr").forEach((tr) => {
    tr.addEventListener("click", () => {
      state.selectedIndex = Number(tr.dataset.index);
      table.querySelectorAll("tbody tr").forEach((row, index) => {
        row.classList.toggle("selected", index === state.selectedIndex);
      });
    });
    tr.addEventListener("dblclick", () => openBrowser(state.visibleRows[Number(tr.dataset.index)]));
    const workspaceCell = tr.children[1];
    workspaceCell.classList.add("workspace-cell");
    workspaceCell.addEventListener("dblclick", (event) => {
      event.stopPropagation();
      openWorkspaceDir(state.visibleRows[Number(tr.dataset.index)]?.dir || "");
    });
  });
  const emptyState = document.querySelector("#empty-state");
  emptyState.hidden = state.visibleRows.length > 0;
  emptyState.textContent = state.rows.length
    ? "没有符合筛选条件的数据源，请调整或清空筛选。"
    : "暂无数据源，请点击“添加”注册第一个数据源。";
  requestAnimationFrame(fitDatasourceColumns);
}

function truncateMiddle(value, maxLength = 30) {
  const text = String(value || "");
  if (text.length <= maxLength) return text;
  const side = Math.floor((maxLength - 2) / 2);
  return `${text.slice(0, side)}..${text.slice(-side)}`;
}

function populateFilterOptions() {
  const select = document.querySelector("#filter-workspace");
  const current = select.value;
  const workspaces = [...new Set(state.rows.map((row) => row.dir).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, "zh-CN"));
  select.innerHTML = `<option value="">全部</option>${workspaces.map((dir) =>
    `<option value="${esc(dir)}" title="${esc(dir)}">${esc(truncateMiddle(dir))}</option>`
  ).join("")}`;
  if (workspaces.includes(current)) select.value = current;
  fitWorkspaceSelect();
}

function fitWorkspaceSelect() {
  const select = document.querySelector("#filter-workspace");
  if (!select) return;
  const option = select.options[select.selectedIndex];
  const text = option ? option.textContent : "全部";
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  context.font = getComputedStyle(select).font;
  const width = Math.ceil(context.measureText(text).width + 38);
  select.style.width = `${Math.max(180, Math.min(260, width))}px`;
}

function applyFilters() {
  fitWorkspaceSelect();
  const workspace = document.querySelector("#filter-workspace").value;
  const keyword = document.querySelector("#filter-keyword").value.trim().toLocaleLowerCase();
  const type = document.querySelector("#filter-type").value;
  const defaultOnly = document.querySelector("#filter-default").checked;
  const confirmOnly = document.querySelector("#filter-confirm").checked;
  state.filters = { workspace, keyword, type, defaultOnly, confirmOnly };
  state.visibleRows = state.rows.filter((row) => {
    if (workspace && row.dir !== workspace) return false;
    if (type && row.type !== type) return false;
    if (defaultOnly && !row.default) return false;
    if (confirmOnly && !row.confirm) return false;
    if (keyword) {
      const haystack = [row.name, row.code, row.url, row.user].join(" ").toLocaleLowerCase();
      if (!haystack.includes(keyword)) return false;
    }
    return true;
  });
  state.selectedIndex = -1;
  renderDatasources();
  const total = state.rows.length;
  const shown = state.visibleRows.length;
  const count = total === shown ? `共 ${total} 条` : `共 ${total} 条 · 显示 ${shown} 条`;
  setStatus(`${count} · ${state.backend?.fingerprint_text || ""}`);
}

function clearFilters() {
  document.querySelector("#filter-workspace").value = "";
  document.querySelector("#filter-keyword").value = "";
  document.querySelector("#filter-type").value = "";
  document.querySelector("#filter-default").checked = false;
  document.querySelector("#filter-confirm").checked = false;
  applyFilters();
}

function bindFilterEvents() {
  document.querySelector("#filter-workspace").addEventListener("change", applyFilters);
  document.querySelector("#filter-type").addEventListener("change", applyFilters);
  document.querySelector("#filter-default").addEventListener("change", applyFilters);
  document.querySelector("#filter-confirm").addEventListener("change", applyFilters);
  document.querySelector("#filter-keyword").addEventListener("input", debounce(applyFilters, 150));
  document.querySelector("#test-all").addEventListener("click", testAllConnections);
  document.querySelector("#clear-filters").addEventListener("click", clearFilters);
}

function fitDatasourceColumns() {
  const table = document.querySelector("#datasource-table");
  const scroller = table.closest(".table-scroll");
  const cols = [...table.querySelectorAll("colgroup col")];
  if (!cols.length) return;

  const specs = [
    { fixed: 28 },
    { min: 180, max: 520 },
    { min: 90, max: 180 },
    { min: 100, max: 160 },
    { min: 72, max: 100 },
    { min: 120, max: 180 },
    { min: 90, max: 140 },
    { fixed: 88 },
    { fixed: 88 },
  ];
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  context.font = getComputedStyle(table).font;
  const headers = [...table.querySelectorAll("thead th")].map((th) => th.textContent.trim());
  const rows = [...table.querySelectorAll("tbody tr")].map((tr) =>
    [...tr.children].map((td) => td.dataset.full || td.textContent.trim())
  );
  const widths = specs.map((spec, index) => {
    if (spec.fixed) return spec.fixed;
    let natural = context.measureText(headers[index] || "").width;
    for (const row of rows) {
      natural = Math.max(natural, context.measureText(row[index] || "").width);
    }
    return Math.max(spec.min, Math.min(spec.max, Math.ceil(natural + 24)));
  });

  const available = scroller.clientWidth;
  const total = widths.reduce((sum, width) => sum + width, 0);
  if (total < available) {
    const extra = available - total;
    const targets = [2, 6];
    const share = Math.floor(extra / targets.length);
    let remainder = extra - share * targets.length;
    for (const index of targets) {
      widths[index] += share + (remainder > 0 ? 1 : 0);
      remainder -= 1;
    }
  } else if (total > available) {
    let excess = total - available;
    for (const index of [1, 2, 3, 4, 5, 6]) {
      const room = widths[index] - specs[index].min;
      const cut = Math.min(room, excess);
      widths[index] -= cut;
      excess -= cut;
      if (excess <= 0) break;
    }
  }

  cols.forEach((col, index) => {
    col.style.width = `${widths[index]}px`;
  });
  fitWorkspaceLabels();
}

function fitWorkspaceLabels() {
  const table = document.querySelector("#datasource-table");
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  for (const label of table.querySelectorAll(".workspace-text")) {
    const full = label.parentElement.dataset.full || label.parentElement.title || label.textContent;
    const chars = Array.from(full);
    context.font = getComputedStyle(label).font;
    const available = label.clientWidth;
    if (!available) continue;
    if (context.measureText(full).width <= available) {
      label.textContent = full;
      continue;
    }
    const ellipsis = "...";
    if (context.measureText(ellipsis).width >= available) {
      label.textContent = ellipsis;
      continue;
    }
    let low = 0;
    let high = chars.length;
    let best = ellipsis;
    while (low <= high) {
      const middle = Math.floor((low + high) / 2);
      const prefixLength = Math.ceil(middle * 0.6);
      const suffixLength = middle - prefixLength;
      const candidate = chars.slice(0, prefixLength).join("")
        + ellipsis
        + (suffixLength ? chars.slice(-suffixLength).join("") : "");
      if (context.measureText(candidate).width <= available) {
        best = candidate;
        low = middle + 1;
      } else {
        high = middle - 1;
      }
    }
    label.textContent = best;
  }
}

async function refreshDatasources() {
  await loadBackend();
  await loadDatasources();
  toast("数据源列表已刷新");
}

function selectedRow() {
  return state.visibleRows[state.selectedIndex] || null;
}

function requireSelected() {
  const row = selectedRow();
  if (!row) toast("请先选中一条数据源", "error");
  return row;
}

async function deleteSelected() {
  const row = requireSelected();
  if (!row) return;
  const dialog = document.querySelector("#delete-dialog");
  dialog.innerHTML = `
    <div class="dialog-header"><h2>确认删除</h2></div>
    <div class="dialog-body">
      <p class="danger-text">删除后无法恢复，请确认是否继续。</p>
      <div class="confirm-summary">
        <span>数据源</span><b>${esc(row.name || row.code)}</b>
        <span>数据库名称</span><b>${esc(row.code)}</b>
        <span>工作空间</span><b>${esc(row.dir)}</b>
      </div>
    </div>
    <div class="dialog-footer">
      <button data-close>取消</button>
      <button id="confirm-delete" class="danger">确认删除</button>
    </div>
  `;
  dialog.showModal();
  dialog.querySelectorAll("[data-close]").forEach((button) => {
    button.addEventListener("click", () => dialog.close());
  });
  dialog.querySelector("#confirm-delete").addEventListener("click", async () => {
    const button = dialog.querySelector("#confirm-delete");
    button.disabled = true;
    try {
      await api("/api/datasources/delete", {
        method: "POST",
        body: JSON.stringify({ dir: row.dir, code: row.code }),
      });
      dialog.close();
      toast("删除成功");
      await loadDatasources();
    } catch (error) {
      showDialogMessage(dialog, error.message, "error");
      button.disabled = false;
    }
  });
}

async function testSelected() {
  const row = requireSelected();
  if (!row) return;
  await testConnection({
    type: row.type,
    url: row.url,
    user: row.user,
    pwd: "",
    code: row.code,
    ref_dir: row.dir,
    ref_code: row.code,
  });
}

function showDialogMessage(dialog, message, type = "info", action = null) {
  let box = dialog.querySelector("#dialog-message");
  if (!box) {
    box = document.createElement("div");
    box.id = "dialog-message";
    box.className = "dialog-message";
    dialog.querySelector(".form-actions").append(box);
  }
  box.className = `dialog-message ${type}`;
  box.innerHTML = "";
  const text = document.createElement("span");
  text.textContent = message;
  box.append(text);
  if (action) {
    const button = document.createElement("button");
    button.textContent = action.label;
    button.addEventListener("click", action.onClick);
    box.append(button);
  }
  box.hidden = false;
}

function clearDialogMessage(dialog) {
  const box = dialog.querySelector("#dialog-message");
  if (box) {
    box.hidden = true;
    box.innerHTML = "";
  }
}

async function testConnection(payload, dialog = null) {
  const notify = (message, type = "info", action = null) => {
    if (dialog) showDialogMessage(dialog, message, type, action);
    else toast(message, type === "error" ? "error" : "success");
  };
  try {
    const result = await api("/api/datasources/test", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    notify(result.message || "连接成功", "success");
    return true;
  } catch (error) {
    if (error.code === "MISSING_DRIVER") {
      const packageName = error.meta.package;
      if (dialog) {
        notify(`缺少数据库驱动 ${packageName}`, "warning", {
          label: "安装驱动",
          onClick: async () => {
            notify("正在安装驱动，请稍候...", "info");
            try {
              const installed = await api("/api/drivers/install", {
                method: "POST",
                body: JSON.stringify({ package: packageName }),
              });
              notify(installed.message || "驱动安装成功", "success");
              return testConnection(payload, dialog);
            } catch (installError) {
              notify(installError.message, "error");
            }
          },
        });
      } else if (confirm(`缺少数据库驱动 ${packageName}，是否现在安装？`)) {
        const installed = await api("/api/drivers/install", {
          method: "POST",
          body: JSON.stringify({ package: packageName }),
        });
        toast(installed.message || "驱动安装成功");
        return testConnection(payload);
      }
      return false;
    }
    notify(error.message, "error");
    return false;
  }
}

function openDatasourceDialog(row = null, copy = false) {
  const dialog = document.querySelector("#datasource-dialog");
  const values = copy && row ? { ...row, dir: row.dir === "*" ? row.dir : `${row.dir}_copy`, code: row.dir === "*" ? `${row.code}_copy` : row.code } : (row || {});
  const title = copy ? "复制数据源" : (row ? `编辑数据源：${row.code}` : "添加数据源");
  dialog.innerHTML = `
    <div class="dialog-header"><h2>${esc(title)}</h2><button data-close>关闭</button></div>
    <div class="dialog-body">
      <form id="datasource-form" class="form-grid">
        <label for="f-dir"><span class="required-mark" aria-hidden="true">*</span>工作空间</label><input id="f-dir" name="dir" value="${esc(values.dir ?? "*")}" required>
        <label for="f-name">项目名称</label><input id="f-name" name="name" value="${esc(values.name ?? "")}">
        <label for="f-code"><span class="required-mark" aria-hidden="true">*</span>数据库名称</label><input id="f-code" name="code" value="${esc(values.code ?? "")}" required>
        <label for="f-type">数据库类型</label>
        <select id="f-type" name="type">${["mysql", "dm", "postgres", "gaussdb", "oracle"].map((t) => `<option ${values.type === t ? "selected" : ""}>${t}</option>`).join("")}</select>
        <label for="f-url"><span class="required-mark" aria-hidden="true">*</span>地址</label><input id="f-url" name="url" value="${esc(values.url ?? "")}" required>
        <label for="f-user"><span class="required-mark" aria-hidden="true">*</span>用户名</label><input id="f-user" name="user" value="${esc(values.user ?? "root")}" required>
        <label for="f-schema">Schema/Owner</label><input id="f-schema" name="schema" value="${esc(values.schema ?? "")}">
        <label for="f-pwd">密码</label><input id="f-pwd" name="pwd" type="password" value="${copy ? esc(values.pwd ?? "") : ""}" placeholder="${row ? "留空保留原密码" : ""}">
        <label></label><label class="check-row"><input type="checkbox" name="default" ${values.default ? "checked" : ""}>设为该工作空间默认数据源</label>
        <label></label><label class="check-row"><input type="checkbox" name="confirm" ${values.confirm === 0 ? "" : "checked"}>写操作需人工审核</label>
      </form>
      <div class="form-actions"><button id="dialog-test">测试连接</button><div id="dialog-message" class="dialog-message" hidden></div><span class="spacer"></span></div>
    </div>
    <div class="dialog-footer"><button data-close>取消</button><button id="dialog-save" class="primary">确定</button></div>
  `;
  dialog.showModal();
  dialog.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", () => dialog.close()));
  dialog.querySelector("#dialog-test").addEventListener("click", async () => {
    const payload = collectForm(dialog);
    const button = dialog.querySelector("#dialog-test");
    button.disabled = true;
    clearDialogMessage(dialog);
    try {
      await testConnection({ ...payload, ref_dir: row?.dir, ref_code: row?.code }, dialog);
    } finally {
      button.disabled = false;
    }
  });
  dialog.querySelector("#dialog-save").addEventListener("click", async () => {
    const payload = collectForm(dialog);
    if (!payload.dir || !payload.code || !payload.url || !payload.user) {
      showDialogMessage(dialog, "请填写工作空间、数据库名称、地址和用户名", "error");
      return;
    }
    clearDialogMessage(dialog);
    const button = dialog.querySelector("#dialog-save");
    button.disabled = true;
    try {
      if (row && !copy) {
        await api("/api/datasources/update", {
          method: "POST",
          body: JSON.stringify({ ...payload, orig_dir: row.dir, orig_code: row.code }),
        });
        toast("修改成功，正在测试连接...");
      } else {
        await api("/api/datasources", { method: "POST", body: JSON.stringify(payload) });
        toast("添加成功，正在测试连接...");
      }
      dialog.close();
      await loadDatasources();
      setStatus("正在测试新保存数据源的连接...");
      await testConnection({
        ...payload,
        ref_dir: payload.dir,
        ref_code: payload.code,
      });
      await loadDatasources();
    } catch (error) {
      showDialogMessage(dialog, error.message, "error");
    } finally {
      button.disabled = false;
    }
  });
}

function collectForm(dialog) {
  const form = dialog.querySelector("#datasource-form");
  const data = new FormData(form);
  return {
    dir: String(data.get("dir") || "").trim(),
    name: String(data.get("name") || "").trim(),
    code: String(data.get("code") || "").trim(),
    type: String(data.get("type") || "mysql"),
    url: String(data.get("url") || "").trim(),
    user: String(data.get("user") || "").trim(),
    schema: String(data.get("schema") || "").trim(),
    pwd: String(data.get("pwd") || ""),
    default: data.get("default") ? 1 : 0,
    confirm: data.get("confirm") ? 1 : 0,
  };
}

function openBrowser(row) {
  const dialog = document.querySelector("#browser-dialog");
  state.browser = { row, tables: [], currentTable: "", comments: {}, activeTab: "ddl", sqlExpanded: false };
  dialog.innerHTML = `
    <div class="dialog-header"><h2>业务表信息 · ${esc(row.code)}</h2><button data-close>关闭</button></div>
    <div class="dialog-body browser-layout">
      <aside class="browser-side">
        <input id="table-search" placeholder="搜索表...">
        <div class="muted" id="table-status">加载中...</div>
        <div class="table-list" id="table-list"></div>
      </aside>
      <section class="browser-main">
        <div class="tabs">
          <button data-tab="ddl" class="active">建表语句</button>
          <button data-tab="schema">表结构</button>
          <button data-tab="indexes">索引</button>
          <button data-tab="preview">数据预览</button>
        </div>
        <div class="result-card">
          <div class="result-status" id="browser-status">请选择表</div>
          <div class="result-scroll" id="browser-result"></div>
        </div>
        <div class="sql-drawer" id="sql-drawer" hidden>
          <div class="sql-toolbar"><b>SQL 查询（只读）</b><span class="spacer"></span><button id="sql-toggle" class="danger">收起</button></div>
          <textarea id="sql-input" spellcheck="false"></textarea>
          <div class="sql-toolbar"><button id="sql-execute" class="primary">执行查询</button><button id="sql-clear">清空</button><span class="spacer"></span><span id="sql-status" class="muted"></span></div>
          <div class="sql-results" id="sql-results"></div>
        </div>
        <div class="sql-toolbar"><span class="muted" id="sql-summary">SQL 查询已收起</span><span class="spacer"></span><button id="sql-expand">展开查询</button></div>
      </section>
    </div>
  `;
  dialog.showModal();
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.querySelectorAll("[data-tab]").forEach((button) => {
    button.addEventListener("click", () => activateTab(button.dataset.tab));
  });
  dialog.querySelector("#table-search").addEventListener("input", debounce(loadTables, 250));
  dialog.querySelector("#sql-expand").addEventListener("click", () => toggleSql(true));
  dialog.querySelector("#sql-toggle").addEventListener("click", () => toggleSql(false));
  dialog.querySelector("#sql-execute").addEventListener("click", executeSql);
  dialog.querySelector("#sql-clear").addEventListener("click", () => {
    dialog.querySelector("#sql-input").value = "";
    dialog.querySelector("#sql-results").innerHTML = "";
    dialog.querySelector("#sql-status").textContent = "";
  });
  loadTables();
}

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

async function loadTables() {
  const dialog = document.querySelector("#browser-dialog");
  const keyword = dialog.querySelector("#table-search").value.trim() || "%";
  const status = dialog.querySelector("#table-status");
  status.textContent = "加载中...";
  try {
    const tables = await api("/api/browse/tables", {
      method: "POST",
      body: JSON.stringify({ dir: state.browser.row.dir, code: state.browser.row.code, keyword }),
    });
    state.browser.tables = tables;
    status.textContent = `共 ${tables.length} 张表`;
    if (!tables.some((table) => table.table_name === state.browser.currentTable)) {
      state.browser.currentTable = tables[0]?.table_name || "";
    }
    renderTableList();
    if (state.browser.currentTable) {
      await loadTableDetails(state.browser.currentTable);
    } else {
      document.querySelector("#browser-status").textContent = "请选择表";
      document.querySelector("#browser-result").innerHTML = `<div class="empty-state">无表</div>`;
    }
  } catch (error) {
    status.textContent = error.message;
    toast(error.message, "error");
  }
}

function renderTableList() {
  const list = document.querySelector("#table-list");
  list.innerHTML = state.browser.tables.map((table) => `
    <button data-table="${esc(table.table_name)}" class="${table.table_name === state.browser.currentTable ? "active" : ""}">
      <b title="${esc(table.table_name)}">${esc(table.table_name)}</b><div class="muted" title="${esc(table.table_comment || "")}">${esc(table.table_comment || "")}</div>
    </button>
  `).join("");
  list.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => loadTableDetails(button.dataset.table));
    button.addEventListener("dblclick", () => {
      loadTableDetails(button.dataset.table);
      const sql = previewSql(button.dataset.table, state.browser.row.type);
      document.querySelector("#sql-input").value = sql;
      toggleSql(true);
    });
  });
}

async function loadTableDetails(tableName) {
  state.browser.currentTable = tableName;
  renderTableList();
  const base = { dir: state.browser.row.dir, code: state.browser.row.code, table: tableName };
  const status = document.querySelector("#browser-status");
  status.textContent = "加载中...";
  try {
    if (state.browser.activeTab === "indexes") {
      await loadIndexes();
      status.textContent = "索引";
      return;
    }
    if (state.browser.activeTab === "ddl") {
      await loadDdl();
      status.textContent = "建表语句";
      return;
    }
    const schema = await api("/api/browse/schema", { method: "POST", body: JSON.stringify(base) });
    state.browser.comments = Object.fromEntries((schema.columns || []).map((col) => [col.field, col.comment]));
    if (state.browser.activeTab === "preview") {
      const preview = await api("/api/browse/preview", { method: "POST", body: JSON.stringify(base) });
      renderPreview(preview);
      status.textContent = `${preview.total_rows ?? 0} 行 · ${preview.execution_time_ms ?? 0} ms`;
    } else {
      renderSchema(schema);
      status.textContent = `${schema.columns?.length || 0} 个字段`;
    }
  } catch (error) {
    status.textContent = error.message;
    toast(error.message, "error");
  }
}

function activateTab(tab) {
  state.browser.activeTab = tab;
  document.querySelectorAll("[data-tab]").forEach((button) => button.classList.toggle("active", button.dataset.tab === tab));
  if (!state.browser.currentTable) return;
  if (tab === "ddl") loadDdl();
  if (tab === "indexes") loadIndexes();
  if (tab === "schema") {
    api("/api/browse/schema", {
      method: "POST",
      body: JSON.stringify({ dir: state.browser.row.dir, code: state.browser.row.code, table: state.browser.currentTable }),
    }).then(renderSchema).catch((error) => toast(error.message, "error"));
  }
  if (tab === "preview") {
    api("/api/browse/preview", {
      method: "POST",
      body: JSON.stringify({ dir: state.browser.row.dir, code: state.browser.row.code, table: state.browser.currentTable }),
    }).then(renderPreview).catch((error) => toast(error.message, "error"));
  }
}

async function loadDdl() {
  const result = document.querySelector("#browser-result");
  result.innerHTML = `<div class="empty-state">加载中...</div>`;
  try {
    const info = await api("/api/browse/ddl", {
      method: "POST",
      body: JSON.stringify({ dir: state.browser.row.dir, code: state.browser.row.code, table: state.browser.currentTable }),
    });
    renderDdl(info);
  } catch (error) {
    result.innerHTML = `<div class="empty-state danger-text">${esc(error.message)}</div>`;
  }
}

function renderDdl(info) {
  const result = document.querySelector("#browser-result");
  const ddl = info.ddl || "";
  state.browser.ddl = ddl;
  const source = info.source === "native" ? "数据库原生" : "由表结构合成";
  result.innerHTML = `
    <div class="ddl-toolbar"><b>建表语句 · ${esc(state.browser.currentTable)}（${source}）</b><span class="spacer"></span><button id="ddl-copy" class="secondary">一键复制</button></div>
    <pre class="ddl-pre">${esc(ddl)}</pre>`;
  result.querySelector("#ddl-copy").addEventListener("click", () => copyText(ddl));
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("建表语句已复制");
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      toast("建表语句已复制");
    } catch {
      toast("复制失败，请手动选择复制", "error");
    }
    ta.remove();
  }
}

async function loadIndexes() {
  const result = document.querySelector("#browser-result");
  result.innerHTML = `<div class="empty-state">加载中...</div>`;
  try {
    const indexes = await api("/api/browse/indexes", {
      method: "POST",
      body: JSON.stringify({ dir: state.browser.row.dir, code: state.browser.row.code, table: state.browser.currentTable }),
    });
    renderResultTable(result, ["index_name", "column_name", "is_unique", "is_primary", "seq_in_index", "index_type", "comment"], indexes, false, {
      index_name: "索引名称", column_name: "字段名称", is_unique: "唯一", is_primary: "主键",
      seq_in_index: "序号", index_type: "类型", comment: "备注",
    });
  } catch (error) {
    result.innerHTML = `<div class="empty-state danger-text">${esc(error.message)}</div>`;
  }
}

function renderSchema(schema) {
  const result = document.querySelector("#browser-result");
  renderResultTable(result, ["field", "comment", "type"], schema.columns || [], false, {
    field: "字段名称", comment: "注释", type: "字段类型（长度）",
  });
}

function renderPreview(preview) {
  const result = document.querySelector("#browser-result");
  const rows = preview.data || [];
  const columns = preview.columns || (rows[0] ? Object.keys(rows[0]) : []);
  renderResultTable(result, columns, rows, false);
}

function previewSql(tableName, dialect) {
  const quoted = dialect === "mysql" ? `\`${tableName.replaceAll("`", "``")}\`` : `"${tableName.replaceAll('"', '""')}"`;
  if (dialect === "oracle" || dialect === "dm") return `SELECT * FROM (SELECT * FROM ${quoted}) WHERE ROWNUM <= 100`;
  return `SELECT * FROM ${quoted} LIMIT 100`;
}

function toggleSql(expanded) {
  state.browser.sqlExpanded = expanded;
  document.querySelector("#sql-drawer").hidden = !expanded;
  document.querySelector("#sql-expand").hidden = expanded;
}

async function executeSql() {
  const sql = document.querySelector("#sql-input").value.trim();
  const status = document.querySelector("#sql-status");
  const result = document.querySelector("#sql-results");
  if (!sql) {
    status.textContent = "请输入 SQL";
    return;
  }
  status.textContent = "查询中...";
  try {
    const query = await api("/api/browse/query", {
      method: "POST",
      body: JSON.stringify({ dir: state.browser.row.dir, code: state.browser.row.code, sql }),
    });
    const rows = query.data || [];
    const columns = query.columns || (rows[0] ? Object.keys(rows[0]) : []);
    renderResultTable(result, columns, rows, rows.length > 0, {});
    status.textContent = `${query.total_rows ?? rows.length} 行 · ${query.execution_time_ms ?? 0} ms`;
    document.querySelector("#sql-summary").textContent = status.textContent;
  } catch (error) {
    result.innerHTML = `<div class="empty-state danger-text">${esc(error.message)}</div>`;
    status.textContent = "查询失败";
    toast(error.message, "error");
  }
}

function renderResultTable(container, columns, rows, showRowNumber, headings = {}) {
  if (!columns.length && !rows.length) {
    container.innerHTML = `<div class="empty-state">无结果</div>`;
    return;
  }
  const allColumns = showRowNumber ? ["__row__", ...columns] : columns;
  container.innerHTML = `
    <table>
      <thead><tr>${allColumns.map((col) => `<th>${esc(col === "__row__" ? "序号" : (headings[col] || col))}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((row, index) => `<tr>${showRowNumber ? `<td>${index + 1}</td>` : ""}${columns.map((col) => `<td>${esc(row[col] === null || row[col] === undefined ? "NULL" : row[col])}</td>`).join("")}</tr>`).join("")}</tbody>
    </table>
  `;
}

const THEME_KEY = "datapilot-theme";

function storedTheme() {
  try { return localStorage.getItem(THEME_KEY) || "system"; } catch { return "system"; }
}

function effectiveTheme() {
  const stored = storedTheme();
  if (stored === "dark" || stored === "light") return stored;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function notifyNativeTheme(theme) {
  if (window.chrome && window.chrome.webview) {
    window.chrome.webview.postMessage(JSON.stringify({ type: "datapilot-theme", dark: theme === "dark" }));
  }
  if (window.pywebview && window.pywebview.api && window.pywebview.api.set_native_theme) {
    window.pywebview.api.set_native_theme(theme === "dark");
  }
  api("/api/ui/theme", { method: "POST", body: JSON.stringify({ dark: theme === "dark" }) }).catch(() => {});
}

function applyTheme() {
  const theme = effectiveTheme();
  document.documentElement.dataset.theme = theme;
  const select = document.querySelector("#theme-select");
  if (select) select.value = storedTheme();
  notifyNativeTheme(theme);
}

function bindThemeEvents() {
  const select = document.querySelector("#theme-select");
  if (select) {
    select.value = storedTheme();
    select.addEventListener("change", () => {
      try { localStorage.setItem(THEME_KEY, select.value); } catch {}
      applyTheme();
    });
  }
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const onChange = () => { if (storedTheme() === "system") applyTheme(); };
  if (media.addEventListener) media.addEventListener("change", onChange);
  else if (media.addListener) media.addListener(onChange);
}

async function boot() {
  await initAuth();
  bindThemeEvents();
  applyTheme();
  bindFilterEvents();
  document.querySelector("#open-audit").addEventListener("click", openAuditDialog);
  await loadBackend();
  await loadDatasources();
}

window.addEventListener("resize", debounce(() => {
  fitDatasourceColumns();
  fitWorkspaceSelect();
}, 100));

boot().catch((error) => {
  setStatus(error.message);
  toast(error.message, "error");
});

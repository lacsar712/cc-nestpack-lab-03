/* 嵌套展开对抗台 · 深度闸 */
(function () {
  const api = "/api/depthgates";
  const title = "深度闸";
  async function refresh() {
    const rows = await NP.get(api);
    NP.renderTable(document.getElementById("data-table"), rows.items || [], ['id', 'status', 'gate_no', 'brief']);
    const sum = await NP.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    await NP.loadGateView(document.getElementById("gate-view"));
  }
  function bind() {
    NP.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => NP.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await NP.post(api, body);
        NP.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { NP.flash(ex, true); refresh().catch(() => {}); }
    };
    const pf = document.getElementById("params-form");
    if (pf) pf.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { if (v !== "") body[k] = v; });
        await NP.post("/api/depthgates/set", body);
        NP.flash("闸值改参已生效", false);
        e.target.reset();
        await refresh();
      } catch (ex) { NP.flash(ex, true); refresh().catch(() => {}); }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await NP.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        NP.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { NP.flash(ex, true); }
    };

    const bp = document.getElementById("btn-probe");
    if (bp) bp.onclick = async () => {
      try {
        const body = {
          hex: document.getElementById("probe-hex").value.trim(),
          max_depth: document.getElementById("max-depth").value
        };
        const out = await NP.post("/api/nest/depth", body);
        document.getElementById("probe-out").textContent = JSON.stringify(out, null, 2);
      } catch (ex) { NP.flash(ex, true); }
    };

  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await NP.boot(title); await refresh(); }
      catch (e) { NP.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();

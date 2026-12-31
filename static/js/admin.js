(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  function toast(msg) {
    const t = document.createElement("div");
    t.className = "toast";
    t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 3000);
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: opts.body && !(opts.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : undefined,
      ...opts,
      body: opts.body instanceof FormData ? opts.body : opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Erro");
    return data;
  }

  let currentReqId = null;
  let categories = [];

  // Auth check
  api("/api/me").then((d) => {
    if (!d.user || d.user.role !== "admin") {
      location.href = "/#conta";
      return;
    }
    $("#admin-user").textContent = d.user.first_name;
    loadDashboard();
  }).catch(() => { location.href = "/#conta"; });

  // Navigation
  $$(".sidebar nav a[data-view]").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      $$(".sidebar nav a").forEach((x) => x.classList.remove("on"));
      a.classList.add("on");
      const view = a.dataset.view;
      $$(".view").forEach((v) => (v.hidden = true));
      $(`#view-${view}`).hidden = false;
      $("#view-title").textContent = a.textContent;
      if (view === "dashboard") loadDashboard();
      if (view === "requests") loadRequests();
      if (view === "clients") loadClients();
      if (view === "products") loadProducts();
    });
  });

  $("#admin-logout")?.addEventListener("click", async (e) => {
    e.preventDefault();
    await api("/api/logout", { method: "POST" });
    location.href = "/";
  });

  async function loadDashboard() {
    const d = await api("/api/admin/dashboard");
    $("#stats").innerHTML = `
      <div class="stat"><b>${d.clients}</b><span>Clientes</span></div>
      <div class="stat"><b>${d.total_requests}</b><span>Solicitações</span></div>
      <div class="stat"><b>${d.pending}</b><span>Pendentes</span></div>
      <div class="stat"><b>${d.in_progress}</b><span>Em andamento</span></div>
      <div class="stat"><b>${d.completed}</b><span>Concluídas</span></div>
    `;
  }

  async function loadRequests() {
    const status = $("#filter-status").value;
    const q = status ? `?status=${status}` : "";
    const d = await api("/api/admin/requests" + q);
    const tb = $("#req-table tbody");
    tb.innerHTML = d.requests.map((r) => `
      <tr>
        <td>${r.protocol}</td>
        <td>${r.client_name}<br><small style="color:var(--muted)">${r.client_phone}</small></td>
        <td>${r.product_name || r.category || "—"}</td>
        <td><span class="badge">${r.status_label}</span></td>
        <td>${(r.created_at || "").slice(0, 10)}</td>
        <td><button class="btn-link" data-id="${r.id}">Abrir</button></td>
      </tr>
    `).join("") || `<tr><td colspan="6" style="text-align:center;color:var(--muted)">Nenhuma solicitação</td></tr>`;
    tb.querySelectorAll("[data-id]").forEach((btn) => {
      btn.addEventListener("click", () => openRequest(btn.dataset.id));
    });
  }

  $("#filter-status")?.addEventListener("change", loadRequests);

  async function openRequest(id) {
    currentReqId = id;
    const d = await api(`/api/admin/requests/${id}`);
    const r = d.request;
    $("#req-detail").innerHTML = `
      <p><strong>Protocolo:</strong> ${r.protocol}</p>
      <p><strong>Cliente:</strong> ${r.client_name} · ${r.client_phone} · ${r.client_email || ""}</p>
      <p><strong>Categoria / Produto:</strong> ${r.category} / ${r.product_name}</p>
      <p><strong>Descrição:</strong> ${r.description || "—"}</p>
      <p><strong>Nome no produto:</strong> ${r.custom_name || "—"}</p>
      <p><strong>Idade/Data:</strong> ${r.age_or_date || "—"}</p>
      <p><strong>Entrega:</strong> ${r.delivery_date || "—"} · Qtd: ${r.quantity}</p>
      <p><strong>Obs:</strong> ${r.notes || "—"}</p>
      ${r.ref_image_id ? `<p><img src="/img/${r.ref_image_id}" style="max-width:200px;border-radius:10px;margin-top:.5rem"></p>` : ""}
    `;
    const form = $("#req-update-form");
    form.status.value = r.status;
    form.admin_reply.value = r.admin_reply || "";
    form.budget_cents.value = r.budget_cents || "";
    $("#req-modal").hidden = false;
  }

  $("#req-modal-close")?.addEventListener("click", () => { $("#req-modal").hidden = true; });

  $("#req-update-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api(`/api/admin/requests/${currentReqId}`, {
        method: "POST",
        body: {
          status: fd.get("status"),
          admin_reply: fd.get("admin_reply"),
          budget_cents: fd.get("budget_cents") ? Number(fd.get("budget_cents")) : null,
        },
      });
      toast("Atualizado");
      $("#req-modal").hidden = true;
      loadRequests();
      loadDashboard();
    } catch (err) {
      toast(err.message);
    }
  });

  async function loadClients() {
    const d = await api("/api/admin/clients");
    $("#cli-table tbody").innerHTML = d.clients.map((c) => `
      <tr>
        <td>${c.first_name} ${c.last_name}</td>
        <td>${c.email}</td>
        <td>${c.phone || "—"}</td>
        <td>${(c.created_at || "").slice(0, 10)}</td>
      </tr>
    `).join("") || `<tr><td colspan="4" style="text-align:center;color:var(--muted)">Nenhum cliente</td></tr>`;
  }

  async function loadProducts() {
    const [pd, cd] = await Promise.all([
      api("/api/admin/products"),
      api("/api/admin/categories"),
    ]);
    categories = cd.categories;
    const sel = $("#prod-cat");
    if (sel) {
      sel.innerHTML = categories.map((c) => `<option value="${c.id}">${c.name}</option>`).join("");
    }
    $("#prod-table tbody").innerHTML = pd.products.map((p) => `
      <tr>
        <td>${p.name}</td>
        <td>${p.category_name}</td>
        <td>${p.price_cents != null ? "R$ " + (p.price_cents / 100).toFixed(2) : "—"}</td>
        <td>${p.active ? "Sim" : "Não"}</td>
        <td>${p.featured ? "Sim" : "Não"}</td>
        <td>
          <button class="btn-link" data-edit="${p.id}">Editar</button>
          <button class="btn-link" data-del="${p.id}">Excluir</button>
        </td>
      </tr>
    `).join("");
    $$("[data-edit]").forEach((b) => b.addEventListener("click", () => editProduct(b.dataset.edit, pd.products)));
    $$("[data-del]").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm("Excluir este produto?")) return;
      await api(`/api/admin/products/${b.dataset.del}`, { method: "DELETE" });
      loadProducts();
    }));
  }

  function editProduct(id, list) {
    const p = list.find((x) => String(x.id) === String(id));
    if (!p) return;
    const form = $("#prod-form");
    form.id.value = p.id;
    form.name.value = p.name;
    form.category_id.value = p.category_id;
    form.short.value = p.short || "";
    form.details.value = p.details || "";
    form.price_cents.value = p.price_cents || "";
    form.featured.checked = !!p.featured;
    form.active.checked = !!p.active;
    $("#prod-modal-title").textContent = "Editar produto";
    $("#prod-modal").hidden = false;
  }

  $("#btn-new-product")?.addEventListener("click", () => {
    const form = $("#prod-form");
    form.reset();
    form.id.value = "";
    form.active.checked = true;
    $("#prod-modal-title").textContent = "Novo produto";
    $("#prod-modal").hidden = false;
  });

  $("#prod-modal-close")?.addEventListener("click", () => { $("#prod-modal").hidden = true; });

  $("#prod-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const fd = new FormData(form);
    const id = fd.get("id");
    try {
      if (id) {
        await api(`/api/admin/products/${id}`, { method: "POST", body: fd });
      } else {
        await api("/api/admin/products", { method: "POST", body: fd });
      }
      toast("Produto salvo");
      $("#prod-modal").hidden = true;
      loadProducts();
    } catch (err) {
      toast(err.message);
    }
  });
})();

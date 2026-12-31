(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  function toast(msg) {
    const t = document.createElement("div");
    t.className = "toast";
    t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 3500);
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: opts.body && !(opts.body instanceof FormData)
        ? { "Content-Type": "application/json", ...(opts.headers || {}) }
        : opts.headers,
      ...opts,
      body: opts.body instanceof FormData ? opts.body : opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Erro na requisição");
    return data;
  }

  // Menu mobile
  const menuBtn = $("#menu-btn");
  const menu = $("#menu");
  if (menuBtn) {
    menuBtn.addEventListener("click", () => {
      menu.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", menu.classList.contains("open"));
    });
  }

  // Settings / WhatsApp
  let settings = {};
  api("/api/settings").then((s) => {
    settings = s;
    const wa = s.whatsapp || "5511999999999";
    const waUrl = `https://wa.me/${wa.replace(/\D/g, "")}`;
    const ig = s.instagram || "ateliemj";
    $("#wa-link")?.setAttribute("href", waUrl);
    $("#wa-float")?.setAttribute("href", waUrl);
    $("#ig-link")?.setAttribute("href", `https://instagram.com/${ig}`);
    if (s.phone) $("#phone-link")?.setAttribute("href", `tel:${s.phone.replace(/\D/g, "")}`);
  }).catch(() => {});

  // Products
  function renderProducts(list, containerId) {
    const el = $(containerId);
    if (!el) return;
    if (!list.length) {
      el.innerHTML = `<p style="color:var(--muted)">Em breve novos produtos.</p>`;
      return;
    }
    el.innerHTML = list.map((p) => `
      <article class="card prod-card">
        <div class="thumb">
          ${p.image_id
            ? `<img src="/img/${p.image_id}" alt="${p.name}">`
            : `<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:.85rem">Sem foto</div>`}
        </div>
        <div class="body">
          <h3>${p.name}</h3>
          <p class="short">${p.short || ""}</p>
          ${p.price_cents != null ? `<div class="price">R$ ${(p.price_cents / 100).toFixed(2).replace(".", ",")}</div>` : ""}
          <div class="actions">
            <a class="btn small" href="#solicitar" data-product="${p.name}" data-cat="${p.category || ""}">Solicitar orçamento</a>
          </div>
        </div>
      </article>
    `).join("");
    el.querySelectorAll("[data-product]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const form = $("#request-form");
        if (form) {
          form.product_name.value = btn.dataset.product || "";
          form.category.value = btn.dataset.cat || "";
        }
      });
    });
  }

  api("/api/products").then((d) => {
    const byCat = { baloes: [], topos: [], arranjos: [] };
    (d.products || []).forEach((p) => {
      const slug = (p.category_slug || "").toLowerCase();
      if (slug.includes("baloe")) byCat.baloes.push(p);
      else if (slug.includes("topo")) byCat.topos.push(p);
      else byCat.arranjos.push(p);
    });
    renderProducts(byCat.baloes, "#prod-baloes");
    renderProducts(byCat.topos, "#prod-topos");
    renderProducts(byCat.arranjos, "#prod-arranjos");
  }).catch(() => {});

  // Request form
  $("#request-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const fd = new FormData(form);
    try {
      const res = await api("/api/requests", { method: "POST", body: fd });
      form.hidden = true;
      $("#request-success").hidden = false;
      $("#protocol-num").textContent = "Protocolo: " + res.protocol;
      toast("Solicitação enviada!");
    } catch (err) {
      toast(err.message);
    }
  });

  // Contact form (simple toast)
  $("#contact-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    toast("Mensagem recebida! Responderemos em breve.");
    e.target.reset();
  });

  // Auth
  let user = null;

  function showAccount() {
    if (user) {
      $("#auth-box").hidden = true;
      $("#account-panel").hidden = false;
      $("#user-greeting").textContent = user.first_name;
      $("#account-label").textContent = user.first_name;
      loadMyRequests();
      const pf = $("#profile-form");
      if (pf) {
        pf.first_name.value = user.first_name;
        pf.last_name.value = user.last_name;
        pf.phone.value = user.phone || "";
      }
    } else {
      $("#auth-box").hidden = false;
      $("#account-panel").hidden = true;
      $("#account-label").textContent = "Minha Conta";
    }
  }

  api("/api/me").then((d) => {
    user = d.user;
    showAccount();
  }).catch(() => {});

  // Tabs login/register
  $$("#auth-box .account-tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$("#auth-box .account-tabs button").forEach((b) => b.classList.remove("on"));
      btn.classList.add("on");
      const tab = btn.dataset.tab;
      $("#login-form").hidden = tab !== "login";
      $("#register-form").hidden = tab !== "register";
    });
  });

  $("#login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api("/api/login", {
        method: "POST",
        body: { email: fd.get("email"), password: fd.get("password") },
      });
      user = res.user;
      showAccount();
      toast("Bem-vindo(a)!");
      if (user.role === "admin") location.href = "/admin";
    } catch (err) {
      toast(err.message);
    }
  });

  $("#register-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api("/api/register", {
        method: "POST",
        body: {
          first_name: fd.get("first_name"),
          last_name: fd.get("last_name"),
          email: fd.get("email"),
          phone: fd.get("phone"),
          password: fd.get("password"),
        },
      });
      user = res.user;
      showAccount();
      toast("Conta criada!");
    } catch (err) {
      toast(err.message);
    }
  });

  $("#logout-btn")?.addEventListener("click", async () => {
    await api("/api/logout", { method: "POST" });
    user = null;
    showAccount();
    toast("Sessão encerrada.");
  });

  // Account panels
  $$("#account-panel .account-tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$("#account-panel .account-tabs button").forEach((b) => b.classList.remove("on"));
      btn.classList.add("on");
      ["pedidos", "dados", "senha"].forEach((p) => {
        const el = $(`#panel-${p}`);
        if (el) el.hidden = btn.dataset.panel !== p;
      });
    });
  });

  async function loadMyRequests() {
    const box = $("#my-requests");
    if (!box) return;
    try {
      const d = await api("/api/my/requests");
      if (!d.requests.length) {
        box.innerHTML = `<p style="color:var(--muted)">Nenhuma solicitação ainda.</p>`;
        return;
      }
      box.innerHTML = d.requests.map((r) => `
        <div class="req-item">
          <div class="proto">${r.protocol}</div>
          <div>${r.product_name || r.category || "Solicitação"} · ${r.delivery_date || ""}</div>
          <div class="st"><span class="badge">${r.status_label}</span></div>
          ${r.admin_reply ? `<p style="font-size:.88rem;margin-top:.4rem;color:var(--muted)">${r.admin_reply}</p>` : ""}
          ${r.budget_cents != null ? `<p style="font-weight:600;color:var(--magenta)">Orçamento: R$ ${(r.budget_cents / 100).toFixed(2).replace(".", ",")}</p>` : ""}
        </div>
      `).join("");
    } catch {
      box.innerHTML = "";
    }
  }

  $("#profile-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/my/profile", {
        method: "POST",
        body: { first_name: fd.get("first_name"), last_name: fd.get("last_name"), phone: fd.get("phone") },
      });
      user = { ...user, first_name: fd.get("first_name"), last_name: fd.get("last_name"), phone: fd.get("phone") };
      showAccount();
      toast("Dados atualizados.");
    } catch (err) {
      toast(err.message);
    }
  });

  $("#password-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/my/password", {
        method: "POST",
        body: { current: fd.get("current"), new: fd.get("new") },
      });
      e.target.reset();
      toast("Senha alterada.");
    } catch (err) {
      toast(err.message);
    }
  });
})();

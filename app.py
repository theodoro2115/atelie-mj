"""Ateliê MJ: site, solicitações personalizadas e painel administrativo."""
import hashlib
import io
import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

def load_env(path=Path(__file__).with_name(".env")):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))

load_env()

from flask import Flask, Response, abort, jsonify, render_template, request, session  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402
from werkzeug.security import check_password_hash, generate_password_hash  # noqa: E402

import db  # noqa: E402
import seed  # noqa: E402

logging.basicConfig(level=logging.INFO)

PRODUCTION = bool(os.environ.get("RENDER")) or os.environ.get("APP_ENV") == "production"
SECRET = os.environ.get("SECRET_KEY", "")
if PRODUCTION and len(SECRET) < 32:
    raise RuntimeError("Defina SECRET_KEY com pelo menos 32 caracteres.")
SECRET = SECRET or secrets.token_hex(32)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config.update(
    SECRET_KEY=SECRET,
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=PRODUCTION,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)

with db.tx(lock=True) as q_:
    db.init_schema(q_)
    seed.run(q_)

STATUS_LABEL = {
    "nova": "Nova solicitação",
    "em_analise": "Em análise",
    "orcamento_enviado": "Orçamento enviado",
    "aguardando_aprovacao": "Aguardando aprovação",
    "aprovada": "Aprovada",
    "em_producao": "Em produção",
    "concluida": "Concluída",
    "cancelada": "Cancelada",
}

class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

@app.errorhandler(ApiError)
def api_error(e):
    return jsonify(error=str(e)), e.status

@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Imagem muito grande (máximo 8 MB)."), 413

def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def protocol():
    return "AMJ-" + datetime.now().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()

# ---------- helpers de imagem ----------
def save_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None
    raw = file_storage.read()
    if len(raw) > 8 * 1024 * 1024:
        raise ApiError("Imagem muito grande.")
    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85, optimize=True)
        data = buf.getvalue()
        mime = "image/jpeg"
    except Exception:
        raise ApiError("Arquivo de imagem inválido.")
    with db.tx() as q:
        q("INSERT INTO images (mime, data) VALUES (%s, %s)", (mime, data))
        row = q("SELECT id FROM images ORDER BY id DESC LIMIT 1")
        return row[0]["id"] if row else None

def get_image(image_id):
    if not image_id:
        return None
    with db.tx() as q:
        rows = q("SELECT mime, data FROM images WHERE id = %s", (image_id,))
    return rows[0] if rows else None

# ---------- auth ----------
def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    with db.tx() as q:
        rows = q("SELECT id, first_name, last_name, email, phone, role FROM users WHERE id = %s", (uid,))
    return rows[0] if rows else None

def login_required(f):
    @wraps(f)
    def wrapped(*a, **kw):
        if not current_user():
            raise ApiError("Faça login para continuar.", 401)
        return f(*a, **kw)
    return wrapped

def admin_required(f):
    @wraps(f)
    def wrapped(*a, **kw):
        u = current_user()
        if not u or u["role"] != "admin":
            raise ApiError("Acesso restrito a administradores.", 403)
        return f(*a, **kw)
    return wrapped

def rate_limit(key, max_attempts=8, window=60):
    now = time.time()
    with db.tx() as q:
        q("DELETE FROM attempts WHERE at < %s", (now - window,))
        rows = q("SELECT COUNT(*) AS c FROM attempts WHERE key = %s", (key,))
        if rows and rows[0]["c"] >= max_attempts:
            raise ApiError("Muitas tentativas. Aguarde um momento.")
        q("INSERT INTO attempts (key, at) VALUES (%s, %s)", (key, now))

# ---------- páginas ----------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/healthz")
def healthz():
    return "ok", 200

@app.route("/admin")
def admin_page():
    return render_template("admin.html")

@app.route("/img/<int:image_id>")
def serve_image(image_id):
    row = get_image(image_id)
    if not row:
        abort(404)
    return Response(row["data"], mimetype=row["mime"], headers={"Cache-Control": "public, max-age=86400"})

# ---------- API pública ----------
@app.get("/api/me")
def api_me():
    u = current_user()
    if not u:
        return jsonify(user=None)
    return jsonify(user={
        "id": u["id"], "first_name": u["first_name"], "last_name": u["last_name"],
        "email": u["email"], "phone": u["phone"], "role": u["role"],
    })

@app.post("/api/register")
def api_register():
    data = request.get_json(force=True, silent=True) or {}
    first = (data.get("first_name") or "").strip()
    last = (data.get("last_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    phone = (data.get("phone") or "").strip()
    if not first or not last or not email or len(password) < 6:
        raise ApiError("Preencha todos os campos obrigatórios (senha mín. 6 caracteres).")
    rate_limit("reg:" + request.remote_addr)
    with db.tx() as q:
        if q("SELECT id FROM users WHERE email = %s", (email,)):
            raise ApiError("Este e-mail já está cadastrado.")
        q(
            """INSERT INTO users (first_name, last_name, email, password_hash, phone, role, created_at, updated_at)
               VALUES (%s, %s, %s, %s, %s, 'client', %s, %s)""",
            (first, last, email, generate_password_hash(password), phone, now_iso(), now_iso()),
        )
        rows = q("SELECT id, first_name, last_name, email, phone, role FROM users WHERE email = %s", (email,))
    u = rows[0]
    session["uid"] = u["id"]
    session.permanent = True
    return jsonify(user={
        "id": u["id"], "first_name": u["first_name"], "last_name": u["last_name"],
        "email": u["email"], "phone": u["phone"], "role": u["role"],
    })

@app.post("/api/login")
def api_login():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    rate_limit("login:" + request.remote_addr)
    with db.tx() as q:
        rows = q("SELECT * FROM users WHERE email = %s", (email,))
    if not rows or not check_password_hash(rows[0]["password_hash"], password):
        raise ApiError("E-mail ou senha incorretos.")
    u = rows[0]
    session["uid"] = u["id"]
    session.permanent = True
    return jsonify(user={
        "id": u["id"], "first_name": u["first_name"], "last_name": u["last_name"],
        "email": u["email"], "phone": u["phone"], "role": u["role"],
    })

@app.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/api/categories")
def api_categories():
    with db.tx() as q:
        rows = q("SELECT id, name, slug, description FROM categories WHERE active = 1 ORDER BY sort, name")
    return jsonify(categories=rows)

@app.get("/api/products")
def api_products():
    cat = request.args.get("category")
    featured = request.args.get("featured")
    with db.tx() as q:
        sql = """SELECT p.id, p.name, p.slug, p.short, p.details, p.price_cents, p.image_id, p.featured,
                        c.name AS category, c.slug AS category_slug
                 FROM products p JOIN categories c ON c.id = p.category_id
                 WHERE p.active = 1"""
        params = []
        if cat:
            sql += " AND c.slug = %s"
            params.append(cat)
        if featured:
            sql += " AND p.featured = 1"
        sql += " ORDER BY p.sort, p.name"
        rows = q(sql, params)
    return jsonify(products=rows)

@app.get("/api/gallery")
def api_gallery():
    with db.tx() as q:
        rows = q("SELECT id, image_id, title, category FROM gallery ORDER BY sort, id DESC LIMIT 40")
    return jsonify(items=rows)

@app.get("/api/settings")
def api_settings():
    with db.tx() as q:
        rows = q("SELECT key, value FROM settings")
    return jsonify({r["key"]: r["value"] for r in rows})

@app.post("/api/requests")
def api_create_request():
    data = request.form.to_dict() if request.form else (request.get_json(force=True, silent=True) or {})
    name = (data.get("client_name") or "").strip()
    phone = (data.get("client_phone") or "").strip()
    email = (data.get("client_email") or "").strip()
    category = (data.get("category") or "").strip()
    product = (data.get("product_name") or "").strip()
    description = (data.get("description") or "").strip()
    custom_name = (data.get("custom_name") or "").strip()
    age_or_date = (data.get("age_or_date") or "").strip()
    delivery_date = (data.get("delivery_date") or "").strip()
    quantity = int(data.get("quantity") or 1)
    notes = (data.get("notes") or "").strip()
    if not name or not phone:
        raise ApiError("Nome e telefone/WhatsApp são obrigatórios.")
    if quantity < 1:
        quantity = 1
    u = current_user()
    ref_id = None
    if "ref_image" in request.files:
        ref_id = save_image(request.files["ref_image"])
    prot = protocol()
    with db.tx() as q:
        q(
            """INSERT INTO requests
               (protocol, user_id, client_name, client_email, client_phone, category, product_name,
                description, custom_name, age_or_date, delivery_date, quantity, ref_image_id, notes,
                status, created_at, updated_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'nova', %s, %s)""",
            (prot, u["id"] if u else None, name, email, phone, category, product,
             description, custom_name, age_or_date, delivery_date, quantity, ref_id, notes,
             now_iso(), now_iso()),
        )
        rows = q("SELECT id FROM requests WHERE protocol = %s", (prot,))
        rid = rows[0]["id"]
        q(
            "INSERT INTO request_history (request_id, at, actor, action, note) VALUES (%s, %s, %s, %s, %s)",
            (rid, now_iso(), name, "criada", "Solicitação recebida"),
        )
    return jsonify(ok=True, protocol=prot, message="Recebemos sua solicitação! Em breve nossa equipe entrará em contato.")

@app.get("/api/my/requests")
@login_required
def api_my_requests():
    u = current_user()
    with db.tx() as q:
        rows = q(
            """SELECT id, protocol, category, product_name, status, admin_reply, budget_cents,
                      delivery_date, created_at, updated_at
               FROM requests WHERE user_id = %s ORDER BY id DESC""",
            (u["id"],),
        )
    for r in rows:
        r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
    return jsonify(requests=rows)

@app.get("/api/my/profile")
@login_required
def api_my_profile():
    return jsonify(user=current_user())

@app.post("/api/my/profile")
@login_required
def api_update_profile():
    u = current_user()
    data = request.get_json(force=True, silent=True) or {}
    first = (data.get("first_name") or u["first_name"]).strip()
    last = (data.get("last_name") or u["last_name"]).strip()
    phone = (data.get("phone") or "").strip()
    with db.tx() as q:
        q(
            "UPDATE users SET first_name=%s, last_name=%s, phone=%s, updated_at=%s WHERE id=%s",
            (first, last, phone, now_iso(), u["id"]),
        )
    return jsonify(ok=True)

@app.post("/api/my/password")
@login_required
def api_change_password():
    u = current_user()
    data = request.get_json(force=True, silent=True) or {}
    current = data.get("current") or ""
    new = data.get("new") or ""
    if len(new) < 6:
        raise ApiError("Nova senha deve ter no mínimo 6 caracteres.")
    with db.tx() as q:
        rows = q("SELECT password_hash FROM users WHERE id = %s", (u["id"],))
        if not check_password_hash(rows[0]["password_hash"], current):
            raise ApiError("Senha atual incorreta.")
        q(
            "UPDATE users SET password_hash=%s, updated_at=%s WHERE id=%s",
            (generate_password_hash(new), now_iso(), u["id"]),
        )
    return jsonify(ok=True)

# ---------- Admin API ----------
@app.get("/api/admin/dashboard")
@admin_required
def admin_dashboard():
    with db.tx() as q:
        clients = q("SELECT COUNT(*) AS c FROM users WHERE role = 'client'")[0]["c"]
        total = q("SELECT COUNT(*) AS c FROM requests")[0]["c"]
        by_status = q("SELECT status, COUNT(*) AS c FROM requests GROUP BY status")
        status_map = {r["status"]: r["c"] for r in by_status}
    return jsonify(
        clients=clients,
        total_requests=total,
        pending=status_map.get("nova", 0) + status_map.get("em_analise", 0),
        in_progress=status_map.get("aprovada", 0) + status_map.get("em_producao", 0),
        approved=status_map.get("aprovada", 0),
        completed=status_map.get("concluida", 0),
        by_status=status_map,
    )

@app.get("/api/admin/requests")
@admin_required
def admin_list_requests():
    status = request.args.get("status")
    with db.tx() as q:
        sql = "SELECT * FROM requests"
        params = []
        if status:
            sql += " WHERE status = %s"
            params.append(status)
        sql += " ORDER BY id DESC LIMIT 200"
        rows = q(sql, params)
    for r in rows:
        r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
    return jsonify(requests=rows)

@app.get("/api/admin/requests/<int:rid>")
@admin_required
def admin_get_request(rid):
    with db.tx() as q:
        rows = q("SELECT * FROM requests WHERE id = %s", (rid,))
        if not rows:
            raise ApiError("Solicitação não encontrada.", 404)
        hist = q("SELECT * FROM request_history WHERE request_id = %s ORDER BY id", (rid,))
    r = rows[0]
    r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
    r["history"] = hist
    return jsonify(request=r)

@app.post("/api/admin/requests/<int:rid>")
@admin_required
def admin_update_request(rid):
    data = request.get_json(force=True, silent=True) or {}
    status = data.get("status")
    reply = data.get("admin_reply")
    budget = data.get("budget_cents")
    with db.tx() as q:
        rows = q("SELECT * FROM requests WHERE id = %s", (rid,))
        if not rows:
            raise ApiError("Solicitação não encontrada.", 404)
        cur = rows[0]
        new_status = status if status in STATUS_LABEL else cur["status"]
        new_reply = reply if reply is not None else cur["admin_reply"]
        new_budget = budget if budget is not None else cur["budget_cents"]
        q(
            "UPDATE requests SET status=%s, admin_reply=%s, budget_cents=%s, updated_at=%s WHERE id=%s",
            (new_status, new_reply, new_budget, now_iso(), rid),
        )
        note = f"Status: {STATUS_LABEL.get(new_status, new_status)}"
        if reply:
            note += " | Resposta atualizada"
        q(
            "INSERT INTO request_history (request_id, at, actor, action, note) VALUES (%s, %s, %s, %s, %s)",
            (rid, now_iso(), "admin", "atualizada", note),
        )
    return jsonify(ok=True)

@app.delete("/api/admin/requests/<int:rid>")
@admin_required
def admin_delete_request(rid):
    with db.tx() as q:
        q("DELETE FROM request_history WHERE request_id = %s", (rid,))
        q("DELETE FROM requests WHERE id = %s", (rid,))
    return jsonify(ok=True)

@app.get("/api/admin/clients")
@admin_required
def admin_clients():
    with db.tx() as q:
        rows = q(
            """SELECT id, first_name, last_name, email, phone, created_at
               FROM users WHERE role = 'client' ORDER BY id DESC"""
        )
    return jsonify(clients=rows)

@app.get("/api/admin/products")
@admin_required
def admin_products():
    with db.tx() as q:
        rows = q(
            """SELECT p.*, c.name AS category_name, c.slug AS category_slug
               FROM products p JOIN categories c ON c.id = p.category_id
               ORDER BY p.sort, p.name"""
        )
    return jsonify(products=rows)

@app.post("/api/admin/products")
@admin_required
def admin_create_product():
    data = request.form.to_dict() if request.form else (request.get_json(force=True, silent=True) or {})
    name = (data.get("name") or "").strip()
    cat_id = data.get("category_id")
    if not name or not cat_id:
        raise ApiError("Nome e categoria são obrigatórios.")
    slug = (data.get("slug") or name.lower().replace(" ", "-"))[:80]
    short = (data.get("short") or "").strip()
    details = (data.get("details") or "").strip()
    price = data.get("price_cents")
    featured = 1 if data.get("featured") in ("1", 1, True, "true") else 0
    image_id = None
    if "image" in request.files:
        image_id = save_image(request.files["image"])
    with db.tx() as q:
        q(
            """INSERT INTO products
               (category_id, name, slug, short, details, price_cents, image_id, featured, sort, active, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0, 1, %s)""",
            (cat_id, name, slug, short, details, price, image_id, featured, now_iso()),
        )
    return jsonify(ok=True)

@app.post("/api/admin/products/<int:pid>")
@admin_required
def admin_update_product(pid):
    data = request.form.to_dict() if request.form else (request.get_json(force=True, silent=True) or {})
    with db.tx() as q:
        rows = q("SELECT * FROM products WHERE id = %s", (pid,))
        if not rows:
            raise ApiError("Produto não encontrado.", 404)
        cur = rows[0]
        name = (data.get("name") or cur["name"]).strip()
        short = data.get("short", cur["short"])
        details = data.get("details", cur["details"])
        price = data.get("price_cents", cur["price_cents"])
        active = 1 if data.get("active", cur["active"]) in ("1", 1, True, "true") else 0
        featured = 1 if data.get("featured", cur["featured"]) in ("1", 1, True, "true") else 0
        image_id = cur["image_id"]
        if "image" in request.files:
            image_id = save_image(request.files["image"])
        q(
            """UPDATE products SET name=%s, short=%s, details=%s, price_cents=%s,
               image_id=%s, active=%s, featured=%s WHERE id=%s""",
            (name, short, details, price, image_id, active, featured, pid),
        )
    return jsonify(ok=True)

@app.delete("/api/admin/products/<int:pid>")
@admin_required
def admin_delete_product(pid):
    with db.tx() as q:
        q("DELETE FROM products WHERE id = %s", (pid,))
    return jsonify(ok=True)

@app.get("/api/admin/categories")
@admin_required
def admin_categories():
    with db.tx() as q:
        rows = q("SELECT * FROM categories ORDER BY sort, name")
    return jsonify(categories=rows)

if __name__ == "__main__":
    app.run(debug=not PRODUCTION, port=int(os.environ.get("PORT", 5000)))

"""Dados iniciais do Ateliê MJ."""
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(q):
    # Categorias
    cats = [
        ("Balões", "baloes", "Balões personalizados, bubble, confetes e buquês para todas as ocasiões.", 1),
        ("Topos de Bolos", "topos", "Topos personalizados, infantis, temáticos e exclusivos.", 2),
        ("Arranjos", "arranjos", "Arranjos com balões, românticos, para presentes e kits comemorativos.", 3),
    ]
    for name, slug, desc, sort in cats:
        exists = q("SELECT id FROM categories WHERE slug = %s", (slug,))
        if not exists:
            q(
                "INSERT INTO categories (name, slug, description, sort, active) VALUES (%s, %s, %s, %s, 1)",
                (name, slug, desc, sort),
            )

    # Produtos de exemplo
    products = [
        ("baloes", "Balões personalizados com nome", "baloes-personalizados",
         "Balões com nome e idade em destaque.", "Ideal para aniversários e datas especiais.", None, 1),
        ("baloes", "Balão bubble com confetes", "balao-bubble",
         "Bubble transparente com confetes coloridos.", "Efeito sofisticado e delicado.", None, 1),
        ("baloes", "Buquê de balões", "buque-baloes",
         "Buquê elegante de balões em tons coordenados.", "Perfeito para presentes e surpresas.", None, 1),
        ("topos", "Topo de bolo personalizado", "topo-personalizado",
         "Topo com nome, idade e tema à escolha.", "Acabamento profissional e exclusivo.", None, 1),
        ("topos", "Topo infantil temático", "topo-infantil",
         "Personagens e temas infantis.", "Para aniversários infantis inesquecíveis.", None, 1),
        ("arranjos", "Arranjo de mesa com balões", "arranjo-mesa",
         "Composição delicada para mesa de festa.", "Harmonia de cores e volumes.", None, 1),
        ("arranjos", "Arranjo romântico", "arranjo-romantico",
         "Tons de rosa, vermelho e prata.", "Ideal para datas especiais a dois.", None, 1),
        ("arranjos", "Kit comemorativo", "kit-comemorativo",
         "Kit completo com balões e detalhes.", "Tudo pronto para a celebração.", None, 1),
    ]
    for cat_slug, name, slug, short, details, price, featured in products:
        cat = q("SELECT id FROM categories WHERE slug = %s", (cat_slug,))
        if not cat:
            continue
        exists = q("SELECT id FROM products WHERE slug = %s", (slug,))
        if not exists:
            q(
                """INSERT INTO products
                   (category_id, name, slug, short, details, price_cents, featured, sort, active, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 1, %s)""",
                (cat[0]["id"], name, slug, short, details, price, featured, NOW),
            )

    # Admin padrão (senha: atelieadmin123)
    admin = q("SELECT id FROM users WHERE email = %s", ("admin@ateliemj.com",))
    if not admin:
        q(
            """INSERT INTO users (first_name, last_name, email, password_hash, phone, role, created_at, updated_at)
               VALUES (%s, %s, %s, %s, %s, 'admin', %s, %s)""",
            ("Admin", "Ateliê MJ", "admin@ateliemj.com",
             generate_password_hash("atelieadmin123"), "", NOW, NOW),
        )

    # Settings
    defaults = {
        "site_name": "Ateliê MJ",
        "slogan": "Criamos momentos, transformamos emoções.",
        "whatsapp": "5511999999999",
        "instagram": "ateliemj",
        "phone": "(11) 99999-9999",
        "email": "contato@ateliemj.com",
    }
    for k, v in defaults.items():
        exists = q("SELECT key FROM settings WHERE key = %s", (k,))
        if not exists:
            q("INSERT INTO settings (key, value) VALUES (%s, %s)", (k, v))

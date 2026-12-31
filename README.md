# Ateliê MJ — Site e Painel

Site profissional para o Ateliê MJ (balões, topos de bolos e arranjos personalizados).

## Funcionalidades

- Página inicial elegante com identidade visual (azul-marinho, magenta, prata)
- Categorias e produtos com cards
- Formulário de solicitação personalizada com upload de imagem e protocolo
- Cadastro / login de clientes
- Área do cliente: solicitações, dados e senha
- Painel administrativo protegido:
  - Dashboard com indicadores
  - Gestão de solicitações (status, resposta, orçamento)
  - Clientes
  - Produtos (CRUD)

## Como rodar localmente

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Acesse: http://127.0.0.1:5000

### Admin padrão
- E-mail: `admin@ateliemj.com`
- Senha: `atelieadmin123`

## Variáveis de ambiente

Copie `.env.example` para `.env`:

- `SECRET_KEY` — chave de sessão (obrigatória em produção)
- `DATABASE_URL` — PostgreSQL em produção (opcional local: SQLite)
- `ADMIN_PASSWORD` — (legado; admin é criado via seed)

## Deploy (Render)

Use o `render.yaml` incluso. Defina `SECRET_KEY` e `DATABASE_URL`.

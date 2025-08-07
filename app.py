import sqlite3
import requests
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, g, url_for, flash, jsonify, session
from functools import wraps
from werkzeug.security import check_password_hash

# --- NOVAS IMPORTAÇÕES PARA GERAR CÓDIGOS DE BARRAS ---
import barcode
from barcode.writer import SVGWriter
import io

app = Flask(__name__)
app.secret_key = 'sua-chave-secreta-muito-segura-para-producao'

# --- Gestão do Banco de Dados ---
DATABASE = 'ModaEstilo.db'

def get_db():
    """Abre uma nova conexão com o banco de dados se não existir uma para a requisição atual."""
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    """Fecha a conexão com o banco de dados no final da requisição."""
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# --- Decorador de Login Obrigatório ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Por favor, faça login para aceder a esta página.", "warning")
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

# --- Contexto para Todas as Páginas ---
@app.context_processor
def inject_user_and_stock_alert():
    try:
        db = get_db()
        limite_stock_baixo = 5
        count = db.execute(
            "SELECT COUNT(ID) FROM Produtos WHERE Estoque <= ?", (limite_stock_baixo,)
        ).fetchone()[0]
        return dict(low_stock_count=count, session=session)
    except Exception:
        return dict(low_stock_count=0, session=session)

# --- Rotas de Autenticação ---
@app.route('/')
def login_page():
    return render_template('Login.html', titulo='Login')

@app.route('/login', methods=['POST'])
def process_login():
    db = get_db()
    username = request.form['username']
    password = request.form['password']
    user = db.execute("SELECT * FROM Usuarios WHERE Username = ?", (username,)).fetchone()
    if user and check_password_hash(user['PasswordHash'], password):
        session.clear()
        session['user_id'] = user['ID']
        session['username'] = user['Username']
        return redirect(url_for('home_page'))
    else:
        flash("Utilizador ou palavra-passe incorretos. Tente novamente.", "error")
        return redirect(url_for('login_page'))

@app.route('/logout')
def logout():
    session.clear()
    flash("Sessão terminada com sucesso.", "success")
    return redirect(url_for('login_page'))

# --- Rotas Principais (Protegidas) ---
@app.route('/home')
@login_required
def home_page():
    db = get_db()
    total_produtos = db.execute("SELECT COUNT(ID) FROM Produtos").fetchone()[0] or 0
    itens_em_estoque = db.execute("SELECT SUM(Estoque) FROM Produtos").fetchone()[0] or 0
    valor_total_estoque = db.execute("SELECT SUM(Preco * Estoque) FROM Produtos").fetchone()[0] or 0
    total_vendas = db.execute("SELECT COUNT(ID) FROM Vendas").fetchone()[0] or 0
    return render_template('Home.html',
                           titulo='Dashboard',
                           total_produtos=total_produtos,
                           itens_em_estoque=itens_em_estoque,
                           valor_total_estoque=valor_total_estoque,
                           total_vendas=total_vendas)

@app.route('/analise_vendas')
@login_required
def analise_vendas():
    return render_template('analise_vendas.html', titulo="Análise de Vendas")

# --- ROTA PARA GERAR ETIQUETAS ---
@app.route('/gerar_etiquetas', methods=['POST'])
@login_required
def gerar_etiquetas():
    product_ids = request.form.getlist('product_ids')

    if not product_ids:
        flash("Nenhum produto selecionado para gerar etiquetas.", "warning")
        return redirect(url_for('lista_produtos'))

    db = get_db()
    placeholders = ','.join('?' for _ in product_ids)
    produtos = db.execute(
        f"SELECT ID, Produto, Preco FROM Produtos WHERE ID IN ({placeholders})",
        product_ids
    ).fetchall()

    produtos_com_etiqueta = []
    for produto in produtos:
        product_code = str(produto['ID']).zfill(12)

        ean = barcode.get('ean13', product_code, writer=SVGWriter())
        buffer = io.BytesIO()
        ean.write(buffer)
        svg_barcode = buffer.getvalue().decode('utf-8')

        produtos_com_etiqueta.append({
            'nome': produto['Produto'],
            'preco': produto['Preco'],
            'barcode_svg': svg_barcode
        })

    return render_template('etiquetas.html', produtos=produtos_com_etiqueta)

# --- Gestão de Produtos ---
@app.route('/produtos')
@login_required
def lista_produtos():
    db = get_db()
    search_query = request.args.get('q', '')
    if search_query:
        produtos = db.execute("SELECT ID, Produto as Nome, Estoque as Quantidade, Preco, Categoria, Tamanho FROM Produtos WHERE Produto LIKE ? ORDER BY ID DESC", ('%' + search_query + '%',)).fetchall()
    else:
        produtos = db.execute("SELECT ID, Produto as Nome, Estoque as Quantidade, Preco, Categoria, Tamanho FROM Produtos ORDER BY ID DESC").fetchall()
    return render_template('TabelaProdutos.html', produtos=produtos, search_query=search_query)

@app.route('/produtos/estoque_baixo')
@login_required
def lista_produtos_estoque_baixo():
    db = get_db()
    limite_stock_baixo = 5
    produtos = db.execute("SELECT ID, Produto as Nome, Estoque as Quantidade, Preco, Categoria, Tamanho FROM Produtos WHERE Estoque <= ? ORDER BY Estoque ASC", (limite_stock_baixo,)).fetchall()
    return render_template('TabelaProdutos.html', produtos=produtos, titulo_especial="Produtos com Stock Baixo")

@app.route('/cadastrarProdutos', methods=['GET', 'POST'])
@login_required
def cadastrar_produto():
    if request.method == 'POST':
        db = get_db()
        db.execute('INSERT INTO Produtos(Produto, Estoque, Preco, Categoria, Tamanho) VALUES (?,?,?,?,?)',
                      (request.form['produto'], request.form['estoque'], request.form['preco'], request.form['categoria'], request.form['tamanho']))
        db.commit()
        flash("Produto cadastrado com sucesso!", "success")
        return redirect(url_for('lista_produtos'))
    return render_template('CadastroP.html', titulo='Cadastro de Produto')

@app.route('/editar_produto/<int:id>', methods=['GET'])
@login_required
def editar_produto(id):
    db = get_db()
    produto = db.execute("SELECT * FROM Produtos WHERE ID = ?", (id,)).fetchone()
    if produto is None:
        flash("Produto não encontrado!", "error")
        return redirect(url_for('lista_produtos'))
    return render_template('editarProduto.html', titulo='Editar Produto', produto=produto)

@app.route('/atualizar_produto/<int:id>', methods=['POST'])
@login_required
def atualizar_produto(id):
    db = get_db()
    db.execute("UPDATE Produtos SET Produto = ?, Estoque = ?, Preco = ?, Categoria = ?, Tamanho = ? WHERE ID = ?",
               (request.form['produto'], request.form['estoque'], request.form['preco'], request.form['categoria'], request.form['tamanho'], id))
    db.commit()
    flash("Produto atualizado com sucesso!", "success")
    return redirect(url_for('lista_produtos'))

@app.route('/excluir_produto/<int:id>', methods=['POST'])
@login_required
def excluir_produto(id):
    db = get_db()
    db.execute("DELETE FROM Produtos WHERE ID = ?", (id,))
    db.commit()
    flash("Produto excluído com sucesso!", "warning")
    return redirect(url_for('lista_produtos'))

# --- Gestão de Vendas ---
@app.route('/vendas')
@login_required
def listar_vendas():
    db = get_db()
    vendas_raw = db.execute("""
        SELECT V.ID, P.Produto, V.QuantidadeVendida, V.PrecoUnitario, 
               (V.QuantidadeVendida * V.PrecoUnitario) as TotalVenda, V.DataVenda
        FROM Vendas V LEFT JOIN Produtos P ON V.ProdutoID = P.ID ORDER BY V.DataVenda DESC
    """).fetchall()
    vendas = [dict(row) for row in vendas_raw]
    for venda in vendas:
        if venda['DataVenda']:
            venda['DataVenda'] = datetime.strptime(venda['DataVenda'], '%Y-%m-%d %H:%M:%S')
    return render_template('TabelaVendas.html', titulo='Histórico de Vendas', vendas=vendas)

@app.route('/registrar_venda', methods=['GET', 'POST'])
@login_required
def registrar_venda():
    db = get_db()
    if request.method == 'POST':
        produto_id = request.form['produto_id']
        quantidade_vendida = int(request.form['quantidade'])
        produto = db.execute("SELECT Preco, Estoque FROM Produtos WHERE ID = ?", (produto_id,)).fetchone()
        if produto is None:
            flash("Produto não encontrado.", "error")
            return redirect(url_for('registrar_venda'))
        if quantidade_vendida > produto['Estoque']:
            flash(f"Não é possível vender {quantidade_vendida} unidades. Apenas {produto['Estoque']} em stock.", "error")
            return redirect(url_for('registrar_venda'))
        db.execute("INSERT INTO Vendas (ProdutoID, QuantidadeVendida, PrecoUnitario) VALUES (?, ?, ?)",
                      (produto_id, quantidade_vendida, produto['Preco']))
        db.execute("UPDATE Produtos SET Estoque = Estoque - ? WHERE ID = ?", (quantidade_vendida, produto_id))
        db.commit()
        flash("Venda registada com sucesso!", "success")
        return redirect(url_for('listar_vendas'))
    produtos_disponiveis = db.execute("SELECT ID, Produto, Estoque FROM Produtos WHERE Estoque > 0 ORDER BY Produto").fetchall()
    return render_template('registrarVenda.html', titulo='Registar Nova Venda', produtos=produtos_disponiveis)

# --- Rotas de API ---
@app.route('/api/dados_grafico_categorias')
def dados_grafico_categorias():
    db = get_db()
    dados_brutos = db.execute("SELECT Categoria, COUNT(ID) as Quantidade FROM Produtos GROUP BY Categoria").fetchall()
    return jsonify(labels=[d['Categoria'] for d in dados_brutos], data=[d['Quantidade'] for d in dados_brutos])

@app.route('/api/clima')
def get_clima():
    codigo_cidade = "4163" # Penápolis, SP
    try:
        response = requests.get(f"https://brasilapi.com.br/api/cptec/v1/clima/previsao/{codigo_cidade}")
        response.raise_for_status()
        dados = response.json()
        return jsonify(dados.get('clima', []))
    except requests.exceptions.RequestException as e:
        print(f"Erro ao buscar dados do clima: {e}")
        return jsonify({"erro": "Não foi possível obter a previsão do tempo."}), 500

@app.route('/api/vendas_por_dia')
@login_required
def api_vendas_por_dia():
    db = get_db()
    data_limite = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

    vendas = db.execute("""
        SELECT date(DataVenda) as dia, SUM(QuantidadeVendida * PrecoUnitario) as receita
        FROM Vendas
        WHERE date(DataVenda) >= ?
        GROUP BY dia
        ORDER BY dia ASC
    """, (data_limite,)).fetchall()

    return jsonify(
        labels=[datetime.strptime(v['dia'], '%Y-%m-%d').strftime('%d/%m') for v in vendas],
        data=[v['receita'] for v in vendas]
    )

@app.route('/api/vendas_por_categoria')
@login_required
def api_vendas_por_categoria():
    db = get_db()
    vendas = db.execute("""
        SELECT P.Categoria, SUM(V.QuantidadeVendida * V.PrecoUnitario) as receita
        FROM Vendas V
        JOIN Produtos P ON V.ProdutoID = P.ID
        GROUP BY P.Categoria
        ORDER BY receita DESC
    """).fetchall()

    return jsonify(
        labels=[v['Categoria'] for v in vendas],
        data=[v['receita'] for v in vendas]
    )

if __name__ == '__main__':
    app.run(debug=True)

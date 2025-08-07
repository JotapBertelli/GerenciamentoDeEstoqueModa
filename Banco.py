import sqlite3
from werkzeug.security import generate_password_hash

conexao = sqlite3.connect('ModaEstilo.db')
cursor = conexao.cursor()

# --- Tabela de Produtos (já existente) ---
cursor.execute('CREATE TABLE IF NOT EXISTS Produtos '
               '(ID INTEGER PRIMARY KEY AUTOINCREMENT, '
               'Produto TEXT, '
               'Estoque INTEGER,'
               ' Preco REAL,'
               'Categoria TEXT,'
               'Tamanho TEXT)'
)

# --- Tabela de Usuários (já existente) ---
cursor.execute('CREATE TABLE IF NOT EXISTS Usuarios ('
               'ID INTEGER PRIMARY KEY AUTOINCREMENT,'
               'Username TEXT UNIQUE NOT NULL,'
               'PasswordHash TEXT NOT NULL)'
)

# --- NOVA Tabela de Vendas ---
cursor.execute("""
    CREATE TABLE IF NOT EXISTS Vendas (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        ProdutoID INTEGER,
        QuantidadeVendida INTEGER NOT NULL,
        PrecoUnitario REAL NOT NULL,
        DataVenda TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (ProdutoID) REFERENCES Produtos (ID)
    )
""")

# ... (resto do seu código para inserir o usuário admin) ...
try:
    cursor.execute("INSERT INTO Usuarios (Username, PasswordHash) VALUES (?, ?)",
                   ('admin', generate_password_hash('admin@admin', method='pbkdf2:sha256'))
    )
    print("Usuário 'admin' criado com sucesso!")
except sqlite3.IntegrityError:
    print("Usuário 'admin' já existe.")


conexao.commit()
conexao.close()
print("Banco de dados configurado com sucesso com a tabela de Vendas.")
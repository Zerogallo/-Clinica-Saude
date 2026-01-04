import sqlite3
import os
from flask import g

DATABASE = os.path.join(os.path.dirname(__file__), 'instance', 'clinica.db')

def get_db():
    """Obtém conexão com o banco de dados"""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    """Fecha conexão com o banco de dados"""
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    """Inicializa o banco de dados"""
    db = get_db()
    
    # Executar schema.sql
    with open('schema.sql', 'r') as f:
        db.executescript(f.read())
    
    # Inserir usuário admin padrão
    from werkzeug.security import generate_password_hash
    db.execute(
        "INSERT OR IGNORE INTO usuario (nome, email, senha, tipo) VALUES (?, ?, ?, ?)",
        ("Administrador", "admin@clinica.com", generate_password_hash("admin123"), "admin")
    )
    
    db.commit()

def init_app(app):
    """Registra funções de banco de dados no app Flask"""
    app.teardown_appcontext(close_db)
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, date
import json
import database

app = Flask(__name__)
app.secret_key = 'sua_chave_secreta_aqui'  # Altere para uma chave segura em produção

# Configuração do Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Inicializar banco de dados
database.init_app(app)

# Modelo de Usuário para Flask-Login
class User(UserMixin):
    def __init__(self, user_dict):
        self.id = user_dict['id']
        self.nome = user_dict['nome']
        self.email = user_dict['email']
        self.tipo = user_dict['tipo']
        self.especialidade = user_dict.get('especialidade')

@login_manager.user_loader
def load_user(user_id):
    db = database.get_db()
    user = db.execute('SELECT * FROM usuario WHERE id = ?', (user_id,)).fetchone()
    if user:
        return User(dict(user))
    return None

# Rotas de Autenticação
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        senha = request.form['senha']
        
        db = database.get_db()
        user = db.execute('SELECT * FROM usuario WHERE email = ?', (email,)).fetchone()
        
        if user and check_password_hash(user['senha'], senha):
            user_obj = User(dict(user))
            login_user(user_obj)
            flash('Login realizado com sucesso!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Email ou senha incorretos!', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        nome = request.form['nome']
        email = request.form['email']
        senha = request.form['senha']
        tipo = request.form['tipo']
        especialidade = request.form.get('especialidade', '')
        
        db = database.get_db()
        
        # Verificar se email já existe
        existing_user = db.execute('SELECT id FROM usuario WHERE email = ?', (email,)).fetchone()
        if existing_user:
            flash('Email já cadastrado!', 'danger')
            return redirect(url_for('register'))
        
        # Criar novo usuário
        hashed_password = generate_password_hash(senha)
        db.execute(
            'INSERT INTO usuario (nome, email, senha, tipo, especialidade) VALUES (?, ?, ?, ?, ?)',
            (nome, email, hashed_password, tipo, especialidade)
        )
        db.commit()
        
        flash('Usuário registrado com sucesso! Faça login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Você foi desconectado!', 'info')
    return redirect(url_for('login'))

# Dashboard
@app.route('/dashboard')
@login_required
def dashboard():
    db = database.get_db()
    
    # Estatísticas
    hoje = date.today().isoformat()
    
    if current_user.tipo == 'medico':
        # Para médicos: mostrar apenas seus agendamentos
        agendamentos_hoje = db.execute('''
            SELECT COUNT(*) FROM agendamento 
            WHERE medico_id = ? AND data_agendamento = ? AND status != 'cancelado'
        ''', (current_user.id, hoje)).fetchone()[0]
        
        total_agendamentos = db.execute('''
            SELECT COUNT(*) FROM agendamento 
            WHERE medico_id = ? AND status != 'cancelado'
        ''', (current_user.id,)).fetchone()[0]
        
        proximos_agendamentos = db.execute('''
            SELECT a.*, p.nome as paciente_nome 
            FROM agendamento a 
            JOIN paciente p ON a.paciente_id = p.id 
            WHERE a.medico_id = ? AND a.data_agendamento >= ? 
            AND a.status != 'cancelado'
            ORDER BY a.data_agendamento, a.hora_agendamento 
            LIMIT 5
        ''', (current_user.id, hoje)).fetchall()
    
    else:
        # Para admin/secretária: mostrar todos os agendamentos
        agendamentos_hoje = db.execute('''
            SELECT COUNT(*) FROM agendamento 
            WHERE data_agendamento = ? AND status != 'cancelado'
        ''', (hoje,)).fetchone()[0]
        
        total_agendamentos = db.execute('''
            SELECT COUNT(*) FROM agendamento WHERE status != 'cancelado'
        ''').fetchone()[0]
        
        proximos_agendamentos = db.execute('''
            SELECT a.*, p.nome as paciente_nome, u.nome as medico_nome 
            FROM agendamento a 
            JOIN paciente p ON a.paciente_id = p.id 
            JOIN usuario u ON a.medico_id = u.id
            WHERE a.data_agendamento >= ? AND a.status != 'cancelado'
            ORDER BY a.data_agendamento, a.hora_agendamento 
            LIMIT 5
        ''', (hoje,)).fetchall()
    
    return render_template('dashboard.html', 
                         agendamentos_hoje=agendamentos_hoje,
                         total_agendamentos=total_agendamentos,
                         proximos_agendamentos=proximos_agendamentos)

# Calendário
@app.route('/calendario')
@login_required
def calendario():
    db = database.get_db()
    
    # Obter médicos para filtro
    medicos = db.execute('SELECT id, nome FROM usuario WHERE tipo = "medico"').fetchall()
    
    return render_template('calendario.html', medicos=medicos)

@app.route('/api/agendamentos')
@login_required
def api_agendamentos():
    db = database.get_db()
    
    medico_id = request.args.get('medico_id')
    data_inicio = request.args.get('start')
    data_fim = request.args.get('end')
    
    query = '''
        SELECT a.*, p.nome as paciente_nome, p.telefone,
               u.nome as medico_nome, u.especialidade,
               pg.status as status_pagamento
        FROM agendamento a
        JOIN paciente p ON a.paciente_id = p.id
        JOIN usuario u ON a.medico_id = u.id
        LEFT JOIN pagamento pg ON a.id = pg.agendamento_id
        WHERE a.status != 'cancelado'
    '''
    
    params = []
    
    if medico_id and medico_id != 'todos' and current_user.tipo != 'medico':
        query += ' AND a.medico_id = ?'
        params.append(medico_id)
    elif current_user.tipo == 'medico':
        query += ' AND a.medico_id = ?'
        params.append(current_user.id)
    
    if data_inicio and data_fim:
        query += ' AND a.data_agendamento BETWEEN ? AND ?'
        params.extend([data_inicio, data_fim])
    
    agendamentos = db.execute(query, params).fetchall()
    
    eventos = []
    for agendamento in agendamentos:
        # Definir cor baseada no status
        if agendamento['status'] == 'confirmado':
            color = '#00d97e'  # Verde
        elif agendamento['status'] == 'realizado':
            color = '#2c7be5'  # Azul
        elif agendamento['status'] == 'falta':
            color = '#e63757'  # Vermelho
        else:
            color = '#f6c343'  # Amarelo
        
        # Adicionar status de pagamento ao título
        titulo = f"{agendamento['paciente_nome']} - {agendamento['procedimento']}"
        if agendamento['status_pagamento'] == 'confirmado':
            titulo += " (Pago)"
        
        eventos.append({
            'id': agendamento['id'],
            'title': titulo,
            'start': f"{agendamento['data_agendamento']}T{agendamento['hora_agendamento']}",
            'end': calcular_fim_consulta(agendamento['data_agendamento'], agendamento['hora_agendamento']),
            'color': color,
            'extendedProps': {
                'paciente': agendamento['paciente_nome'],
                'medico': agendamento['medico_nome'],
                'procedimento': agendamento['procedimento'],
                'status': agendamento['status'],
                'valor': agendamento['valor'],
                'telefone': agendamento['telefone'],
                'status_pagamento': agendamento['status_pagamento']
            }
        })
    
    return jsonify(eventos)

def calcular_fim_consulta(data, hora):
    """Calcula o horário de fim da consulta (30 minutos por padrão)"""
    db = database.get_db()
    duracao = db.execute('SELECT valor FROM configuracao WHERE chave = "duracao_consulta"').fetchone()
    duracao_minutos = int(duracao['valor']) if duracao else 30
    
    dt = datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M")
    dt_fim = dt + timedelta(minutes=duracao_minutos)
    
    return dt_fim.isoformat()

# Pacientes
@app.route('/pacientes')
@login_required
def pacientes():
    db = database.get_db()
    
    # Busca
    busca = request.args.get('busca', '')
    pagina = request.args.get('pagina', 1, type=int)
    limite = 10
    offset = (pagina - 1) * limite
    
    query = 'SELECT * FROM paciente'
    count_query = 'SELECT COUNT(*) as total FROM paciente'
    params = []
    
    if busca:
        query += ' WHERE nome LIKE ? OR telefone LIKE ? OR email LIKE ? OR cpf LIKE ?'
        count_query += ' WHERE nome LIKE ? OR telefone LIKE ? OR email LIKE ? OR cpf LIKE ?'
        params = [f'%{busca}%', f'%{busca}%', f'%{busca}%', f'%{busca}%']
    
    query += ' ORDER BY nome LIMIT ? OFFSET ?'
    params.extend([limite, offset])
    
    # Contar total
    if busca:
        total = db.execute(count_query, params[:-2]).fetchone()['total']
    else:
        total = db.execute(count_query).fetchone()['total']
    
    total_paginas = (total + limite - 1) // limite
    
    # Buscar pacientes
    pacientes_lista = db.execute(query, params).fetchall()
    
    return render_template('pacientes.html', 
                         pacientes=pacientes_lista,
                         pagina=pagina,
                         total_paginas=total_paginas,
                         busca=busca,
                         now=datetime.now())

@app.route('/paciente/novo', methods=['GET', 'POST'])
@login_required
def novo_paciente():
    if request.method == 'POST':
        nome = request.form['nome']
        email = request.form.get('email', '')
        telefone = request.form['telefone']
        cpf = request.form.get('cpf', '')
        data_nascimento = request.form.get('data_nascimento', '')
        endereco = request.form.get('endereco', '')
        convenio = request.form.get('convenio', '')
        numero_convenio = request.form.get('numero_convenio', '')
        observacoes = request.form.get('observacoes', '')
        
        # Remover formatação do CPF
        cpf = cpf.replace('.', '').replace('-', '') if cpf else ''
        
        db = database.get_db()
        
        # Verificar se CPF já existe
        if cpf:
            paciente_existente = db.execute(
                'SELECT id FROM paciente WHERE cpf = ?',
                (cpf,)
            ).fetchone()
            if paciente_existente:
                flash('CPF já cadastrado!', 'danger')
                return redirect(url_for('novo_paciente'))
        
        # Verificar se email já existe
        if email:
            paciente_existente = db.execute(
                'SELECT id FROM paciente WHERE email = ?',
                (email,)
            ).fetchone()
            if paciente_existente:
                flash('Email já cadastrado!', 'danger')
                return redirect(url_for('novo_paciente'))
        
        db.execute('''
            INSERT INTO paciente (nome, email, telefone, cpf, data_nascimento, endereco, 
                                convenio, numero_convenio, observacoes) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (nome, email, telefone, cpf, data_nascimento, endereco, 
              convenio, numero_convenio, observacoes))
        db.commit()
        
        flash('Paciente cadastrado com sucesso!', 'success')
        return redirect(url_for('pacientes'))
    
    return render_template('novo_paciente.html')

@app.route('/paciente/<int:id>/editar', methods=['GET', 'POST'])
@login_required
def editar_paciente(id):
    db = database.get_db()
    
    if request.method == 'POST':
        nome = request.form['nome']
        telefone = request.form['telefone']
        email = request.form.get('email', '')
        cpf = request.form.get('cpf', '')
        data_nascimento = request.form.get('data_nascimento', '')
        endereco = request.form.get('endereco', '')
        convenio = request.form.get('convenio', '')
        numero_convenio = request.form.get('numero_convenio', '')
        observacoes = request.form.get('observacoes', '')
        
        # Remover formatação do CPF
        cpf = cpf.replace('.', '').replace('-', '') if cpf else ''
        
        # Verificar se CPF já existe para outro paciente
        if cpf:
            paciente_existente = db.execute(
                'SELECT id FROM paciente WHERE cpf = ? AND id != ?',
                (cpf, id)
            ).fetchone()
            if paciente_existente:
                flash('CPF já cadastrado para outro paciente!', 'danger')
                return redirect(url_for('editar_paciente', id=id))
        
        # Verificar se email já existe para outro paciente
        if email:
            paciente_existente = db.execute(
                'SELECT id FROM paciente WHERE email = ? AND id != ?',
                (email, id)
            ).fetchone()
            if paciente_existente:
                flash('Email já cadastrado para outro paciente!', 'danger')
                return redirect(url_for('editar_paciente', id=id))
        
        db.execute('''
            UPDATE paciente SET 
            nome = ?, telefone = ?, email = ?, cpf = ?, 
            data_nascimento = ?, endereco = ?, convenio = ?,
            numero_convenio = ?, observacoes = ?
            WHERE id = ?
        ''', (nome, telefone, email, cpf, data_nascimento, endereco, 
              convenio, numero_convenio, observacoes, id))
        db.commit()
        
        flash('Paciente atualizado com sucesso!', 'success')
        return redirect(url_for('pacientes'))
    
    # GET: Carregar dados do paciente
    paciente = db.execute('SELECT * FROM paciente WHERE id = ?', (id,)).fetchone()
    
    if not paciente:
        flash('Paciente não encontrado!', 'danger')
        return redirect(url_for('pacientes'))
    
    return render_template('editar_paciente.html', paciente=paciente)

@app.route('/paciente/<int:id>/excluir', methods=['POST'])
@login_required
def excluir_paciente(id):
    db = database.get_db()
    
    # Verificar se paciente existe
    paciente = db.execute('SELECT nome FROM paciente WHERE id = ?', (id,)).fetchone()
    if not paciente:
        flash('Paciente não encontrado!', 'danger')
        return redirect(url_for('pacientes'))
    
    # Verificar se paciente tem agendamentos futuros
    agendamentos_futuros = db.execute('''
        SELECT COUNT(*) FROM agendamento 
        WHERE paciente_id = ? AND data_agendamento >= date('now') 
        AND status != 'cancelado'
    ''', (id,)).fetchone()[0]
    
    if agendamentos_futuros > 0:
        flash('Não é possível excluir paciente com agendamentos futuros!', 'danger')
        return redirect(url_for('pacientes'))
    
    # Verificar se paciente tem agendamentos no passado (marcar como inativo em vez de excluir)
    agendamentos_passado = db.execute('''
        SELECT COUNT(*) FROM agendamento 
        WHERE paciente_id = ? AND data_agendamento < date('now')
    ''', (id,)).fetchone()[0]
    
    if agendamentos_passado > 0:
        # Marcar como inativo em vez de excluir
        db.execute('UPDATE paciente SET ativo = 0 WHERE id = ?', (id,))
        db.commit()
        flash(f'Paciente {paciente["nome"]} marcado como inativo (possui histórico de agendamentos).', 'warning')
    else:
        # Excluir completamente
        db.execute('DELETE FROM paciente WHERE id = ?', (id,))
        db.commit()
        flash(f'Paciente {paciente["nome"]} excluído com sucesso!', 'success')
    
    return redirect(url_for('pacientes'))

# API para buscar pacientes
@app.route('/api/pacientes')
@login_required
def api_pacientes():
    db = database.get_db()
    
    termo = request.args.get('q', '')
    
    if termo:
        pacientes = db.execute('''
            SELECT id, nome, telefone, email 
            FROM paciente 
            WHERE nome LIKE ? OR telefone LIKE ? OR email LIKE ?
            ORDER BY nome 
            LIMIT 10
        ''', (f'%{termo}%', f'%{termo}%', f'%{termo}%')).fetchall()
    else:
        pacientes = db.execute('''
            SELECT id, nome, telefone, email 
            FROM paciente 
            ORDER BY nome 
            LIMIT 10
        ''').fetchall()
    
    return jsonify([dict(p) for p in pacientes])

# API para obter informações de um paciente específico
@app.route('/api/paciente/<int:id>')
@login_required
def api_paciente(id):
    db = database.get_db()
    paciente = db.execute('SELECT * FROM paciente WHERE id = ?', (id,)).fetchone()
    
    if paciente:
        return jsonify(dict(paciente))
    else:
        return jsonify({'error': 'Paciente não encontrado'}), 404

# Agendamentos
@app.route('/agendamento/novo', methods=['GET', 'POST'])
@login_required
def novo_agendamento():
    db = database.get_db()
    
    if request.method == 'POST':
        paciente_id = request.form['paciente_id']
        medico_id = request.form['medico_id']
        data_agendamento = request.form['data_agendamento']
        hora_agendamento = request.form['hora_agendamento']
        procedimento = request.form['procedimento']
        valor = request.form.get('valor', 0)
        observacoes = request.form.get('observacoes', '')
        status = request.form.get('status', 'agendado')
        
        # Verificar se horário está disponível
        conflito = db.execute('''
            SELECT id FROM agendamento 
            WHERE medico_id = ? AND data_agendamento = ? 
            AND hora_agendamento = ? AND status != 'cancelado'
        ''', (medico_id, data_agendamento, hora_agendamento)).fetchone()
        
        if conflito:
            flash('Horário já agendado para este médico!', 'danger')
        else:
            db.execute('''
                INSERT INTO agendamento 
                (paciente_id, medico_id, data_agendamento, hora_agendamento, 
                 procedimento, valor, observacoes, status) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (paciente_id, medico_id, data_agendamento, hora_agendamento, 
                  procedimento, valor, observacoes, status))
            db.commit()
            
            flash('Agendamento realizado com sucesso!', 'success')
            return redirect(url_for('calendario'))
    
    # Obter dados para os selects
    pacientes = db.execute('SELECT id, nome FROM paciente ORDER BY nome').fetchall()
    medicos = db.execute('SELECT id, nome, especialidade FROM usuario WHERE tipo = "medico" ORDER BY nome').fetchall()
    
    return render_template('novo_agendamento.html', pacientes=pacientes, medicos=medicos)

@app.route('/agendamento/<int:id>/editar', methods=['GET', 'POST'])
@login_required
def editar_agendamento(id):
    db = database.get_db()
    
    if request.method == 'POST':
        status = request.form['status']
        observacoes = request.form.get('observacoes', '')
        
        db.execute(
            'UPDATE agendamento SET status = ?, observacoes = ? WHERE id = ?',
            (status, observacoes, id)
        )
        db.commit()
        
        flash('Agendamento atualizado com sucesso!', 'success')
        return redirect(url_for('calendario'))
    
    agendamento = db.execute('''
        SELECT a.*, p.nome as paciente_nome, u.nome as medico_nome
        FROM agendamento a
        JOIN paciente p ON a.paciente_id = p.id
        JOIN usuario u ON a.medico_id = u.id
        WHERE a.id = ?
    ''', (id,)).fetchone()
    
    if not agendamento:
        flash('Agendamento não encontrado!', 'danger')
        return redirect(url_for('calendario'))
    
    return render_template('editar_agendamento.html', agendamento=agendamento)

# Pagamentos
@app.route('/pagamento/<int:agendamento_id>', methods=['GET', 'POST'])
@login_required
def pagamento(agendamento_id):
    db = database.get_db()
    
    if request.method == 'POST':
        valor_pago = request.form['valor_pago']
        forma_pagamento = request.form['forma_pagamento']
        status = request.form['status']
        comprovante = request.form.get('comprovante', '')
        
        # Verificar se já existe pagamento para este agendamento
        pagamento_existente = db.execute(
            'SELECT id FROM pagamento WHERE agendamento_id = ?',
            (agendamento_id,)
        ).fetchone()
        
        if pagamento_existente:
            # Atualizar pagamento existente
            db.execute('''
                UPDATE pagamento SET 
                valor_pago = ?, forma_pagamento = ?, status = ?, 
                comprovante = ?, data_pagamento = CURRENT_TIMESTAMP 
                WHERE agendamento_id = ?
            ''', (valor_pago, forma_pagamento, status, comprovante, agendamento_id))
        else:
            # Criar novo pagamento
            db.execute('''
                INSERT INTO pagamento 
                (agendamento_id, valor_pago, forma_pagamento, status, comprovante) 
                VALUES (?, ?, ?, ?, ?)
            ''', (agendamento_id, valor_pago, forma_pagamento, status, comprovante))
        
        # Se pagamento confirmado, marcar agendamento como confirmado
        if status == 'confirmado':
            db.execute(
                'UPDATE agendamento SET status = "confirmado" WHERE id = ?',
                (agendamento_id,)
            )
        
        db.commit()
        flash('Pagamento registrado com sucesso!', 'success')
        return redirect(url_for('calendario'))
    
    # Obter dados do agendamento
    agendamento = db.execute('''
        SELECT a.*, p.nome as paciente_nome, p.telefone,
               u.nome as medico_nome, u.especialidade
        FROM agendamento a
        JOIN paciente p ON a.paciente_id = p.id
        JOIN usuario u ON a.medico_id = u.id
        WHERE a.id = ?
    ''', (agendamento_id,)).fetchone()
    
    if not agendamento:
        flash('Agendamento não encontrado!', 'danger')
        return redirect(url_for('calendario'))
    
    # Verificar se já existe pagamento
    pagamento_info = db.execute(
        'SELECT * FROM pagamento WHERE agendamento_id = ?',
        (agendamento_id,)
    ).fetchone()
    
    return render_template('pagamento.html', 
                         agendamento=agendamento,
                         pagamento=pagamento_info)

# API para horários disponíveis
@app.route('/api/horarios_disponiveis')
@login_required
def horarios_disponiveis():
    medico_id = request.args.get('medico_id')
    data = request.args.get('data')
    
    if not medico_id or not data:
        return jsonify({'error': 'Parâmetros faltando'}), 400
    
    db = database.get_db()
    
    # Obter configurações de horário
    config = db.execute(
        'SELECT chave, valor FROM configuracao WHERE chave IN ("horario_inicio", "horario_fim", "duracao_consulta")'
    ).fetchall()
    
    config_dict = {row['chave']: row['valor'] for row in config}
    
    horario_inicio = datetime.strptime(config_dict.get('horario_inicio', '08:00'), '%H:%M')
    horario_fim = datetime.strptime(config_dict.get('horario_fim', '18:00'), '%H:%M')
    duracao = int(config_dict.get('duracao_consulta', '30'))
    
    # Verificar se é dia útil
    dias_uteis_config = db.execute(
        'SELECT valor FROM configuracao WHERE chave = "dias_uteis"'
    ).fetchone()
    
    dias_uteis = dias_uteis_config['valor'].split(',') if dias_uteis_config else ['1', '2', '3', '4', '5']
    
    data_obj = datetime.strptime(data, '%Y-%m-%d')
    dia_semana = str(data_obj.weekday() + 1)  # 1=Segunda, 2=Terça, etc.
    
    if dia_semana not in dias_uteis:
        return jsonify([])
    
    # Obter agendamentos existentes
    agendamentos = db.execute('''
        SELECT hora_agendamento FROM agendamento 
        WHERE medico_id = ? AND data_agendamento = ? AND status != 'cancelado'
        ORDER BY hora_agendamento
    ''', (medico_id, data)).fetchall()
    
    horarios_ocupados = [ag['hora_agendamento'] for ag in agendamentos]
    
    # Gerar horários disponíveis
    horarios_disponiveis = []
    hora_atual = horario_inicio
    
    while hora_atual < horario_fim:
        hora_str = hora_atual.strftime('%H:%M')
        
        if hora_str not in horarios_ocupados:
            horarios_disponiveis.append(hora_str)
        
        hora_atual += timedelta(minutes=duracao)
    
    return jsonify(horarios_disponiveis)

# Configurações
@app.route('/configuracoes', methods=['GET', 'POST'])
@login_required
def configuracoes():
    if current_user.tipo != 'admin':
        flash('Acesso negado! Apenas administradores podem acessar configurações.', 'danger')
        return redirect(url_for('dashboard'))
    
    db = database.get_db()
    
    if request.method == 'POST':
        horario_inicio = request.form['horario_inicio']
        horario_fim = request.form['horario_fim']
        duracao_consulta = request.form['duracao_consulta']
        dias_uteis = ','.join(request.form.getlist('dias_uteis'))
        
        # Atualizar configurações
        configuracoes = [
            ('horario_inicio', horario_inicio),
            ('horario_fim', horario_fim),
            ('duracao_consulta', duracao_consulta),
            ('dias_uteis', dias_uteis)
        ]
        
        for chave, valor in configuracoes:
            db.execute(
                'INSERT OR REPLACE INTO configuracao (chave, valor) VALUES (?, ?)',
                (chave, valor)
            )
        
        db.commit()
        flash('Configurações atualizadas com sucesso!', 'success')
        return redirect(url_for('configuracoes'))
    
    # Carregar configurações atuais
    configs = db.execute('SELECT chave, valor FROM configuracao').fetchall()
    config_dict = {row['chave']: row['valor'] for row in configs}
    
    return render_template('configuracoes.html', configs=config_dict)

# Relatórios
@app.route('/relatorios')
@login_required
def relatorios():
    db = database.get_db()
    
    # Estatísticas básicas
    total_pacientes = db.execute('SELECT COUNT(*) FROM paciente').fetchone()[0]
    total_medicos = db.execute('SELECT COUNT(*) FROM usuario WHERE tipo = "medico"').fetchone()[0]
    total_agendamentos = db.execute('SELECT COUNT(*) FROM agendamento').fetchone()[0]
    
    # Receita total
    receita_total = db.execute('''
        SELECT COALESCE(SUM(valor_pago), 0) FROM pagamento 
        WHERE status = 'confirmado'
    ''').fetchone()[0] or 0
    
    # Agendamentos por status
    agendamentos_status = db.execute('''
        SELECT status, COUNT(*) as quantidade 
        FROM agendamento 
        GROUP BY status
    ''').fetchall()
    
    return render_template('relatorios.html',
                         total_pacientes=total_pacientes,
                         total_medicos=total_medicos,
                         total_agendamentos=total_agendamentos,
                         receita_total=receita_total,
                         agendamentos_status=agendamentos_status)

# API para relatórios
@app.route('/api/relatorio/mensal')
@login_required
def relatorio_mensal():
    db = database.get_db()
    
    ano = request.args.get('ano', datetime.now().year)
    mes = request.args.get('mes', datetime.now().month)
    
    # Agendamentos por dia
    agendamentos_dia = db.execute('''
        SELECT data_agendamento, COUNT(*) as quantidade,
               SUM(CASE WHEN status = 'realizado' THEN 1 ELSE 0 END) as realizados,
               SUM(CASE WHEN status = 'cancelado' THEN 1 ELSE 0 END) as cancelados
        FROM agendamento
        WHERE strftime('%Y', data_agendamento) = ? 
          AND strftime('%m', data_agendamento) = ?
        GROUP BY data_agendamento
        ORDER BY data_agendamento
    ''', (str(ano), str(mes).zfill(2))).fetchall()
    
    # Receita por dia
    receita_dia = db.execute('''
        SELECT DATE(p.data_pagamento) as data, 
               COALESCE(SUM(p.valor_pago), 0) as receita
        FROM pagamento p
        JOIN agendamento a ON p.agendamento_id = a.id
        WHERE p.status = 'confirmado'
          AND strftime('%Y', p.data_pagamento) = ? 
          AND strftime('%m', p.data_pagamento) = ?
        GROUP BY DATE(p.data_pagamento)
        ORDER BY data
    ''', (str(ano), str(mes).zfill(2))).fetchall()
    
    return jsonify({
        'agendamentos_dia': [dict(row) for row in agendamentos_dia],
        'receita_dia': [dict(row) for row in receita_dia]
    })

# Inicialização do banco de dados
@app.cli.command('init-db')
def init_db_command():
    """Limpa e cria novas tabelas"""
    database.init_db()
    print('Banco de dados inicializado com sucesso!')

if __name__ == '__main__':
    # Criar diretórios necessários
    import os
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static/css', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    os.makedirs('instance', exist_ok=True)
    
    # Inicializar banco de dados
    with app.app_context():
        database.init_db()
    
    app.run(debug=True, host='0.0.0.0', port=5000)
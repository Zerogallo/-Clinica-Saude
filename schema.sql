-- Tabela de usuários (médicos/secretárias)
CREATE TABLE IF NOT EXISTS usuario (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    senha TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK(tipo IN ('medico', 'secretaria', 'admin')),
    especialidade TEXT,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabela de pacientes
CREATE TABLE IF NOT EXISTS paciente (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    email TEXT UNIQUE,
    telefone TEXT NOT NULL,
    cpf TEXT UNIQUE,
    data_nascimento DATE,
    endereco TEXT,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabela de agendamentos
CREATE TABLE IF NOT EXISTS agendamento (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    paciente_id INTEGER NOT NULL,
    medico_id INTEGER NOT NULL,
    data_agendamento DATE NOT NULL,
    hora_agendamento TIME NOT NULL,
    procedimento TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'agendado' CHECK(status IN ('agendado', 'confirmado', 'realizado', 'cancelado', 'falta')),
    valor DECIMAL(10, 2),
    observacoes TEXT,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (paciente_id) REFERENCES paciente (id),
    FOREIGN KEY (medico_id) REFERENCES usuario (id)
);

-- Tabela de pagamentos
CREATE TABLE IF NOT EXISTS pagamento (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agendamento_id INTEGER NOT NULL,
    valor_pago DECIMAL(10, 2) NOT NULL,
    forma_pagamento TEXT NOT NULL CHECK(forma_pagamento IN ('dinheiro', 'cartao_credito', 'cartao_debito', 'pix', 'convenio')),
    status TEXT NOT NULL DEFAULT 'pendente' CHECK(status IN ('pendente', 'confirmado', 'cancelado')),
    data_pagamento TIMESTAMP,
    comprovante TEXT,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (agendamento_id) REFERENCES agendamento (id)
);

-- Tabela de configurações
CREATE TABLE IF NOT EXISTS configuracao (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chave TEXT UNIQUE NOT NULL,
    valor TEXT NOT NULL
);

-- Inserir configurações padrão
INSERT OR IGNORE INTO configuracao (chave, valor) VALUES 
('horario_inicio', '08:00'),
('horario_fim', '18:00'),
('duracao_consulta', '30'),
('dias_uteis', '1,2,3,4,5');

-- Tabela de pacientes (atualizada)
CREATE TABLE IF NOT EXISTS paciente (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    email TEXT UNIQUE,
    telefone TEXT NOT NULL,
    cpf TEXT UNIQUE,
    data_nascimento DATE,
    endereco TEXT,
    convenio TEXT,
    numero_convenio TEXT,
    observacoes TEXT,
    ativo BOOLEAN DEFAULT 1,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
import os
import sqlite3
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, session

app = Flask(__name__)
app.secret_key = "projeto_zona_azul_chave"

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, 'estacionamento.db')

def conectar_banco():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def inicializar_banco():
    conn = conectar_banco()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            identificador TEXT UNIQUE NOT NULL, 
            senha TEXT NOT NULL,
            papel TEXT DEFAULT 'motorista'
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS meus_carros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER,
            placa TEXT NOT NULL,
            modelo TEXT NOT NULL,
            cor TEXT,
            FOREIGN KEY(usuario_id) REFERENCES usuarios(id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tickets_vagas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vaga TEXT NOT NULL,
            placa TEXT NOT NULL,
            modelo TEXT NOT NULL,
            inicio TEXT NOT NULL,
            fim TEXT NOT NULL,
            status TEXT DEFAULT 'Ativo',
            cpf_motorista TEXT
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS multas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vaga TEXT NOT NULL,
            placa TEXT NOT NULL,
            data_hora TEXT NOT NULL,
            fiscal_responsavel TEXT,
            valor REAL DEFAULT 195.23 
        )
    ''')

    cursor.execute("SELECT COUNT(*) FROM usuarios")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO usuarios (identificador, senha, papel) VALUES (?, ?, ?)", ('detran', '123', 'detran'))
        cursor.execute("INSERT INTO usuarios (identificador, senha, papel) VALUES (?, ?, ?)", ('fiscal01', '123', 'operador'))
        cursor.execute("INSERT INTO usuarios (identificador, senha, papel) VALUES (?, ?, ?)", ('123.456.789-00', '123', 'motorista'))
        
    conn.commit()
    conn.close()

def verificar_situacao_ticket(fim_str, status_atual):
    if status_atual == 'Pago':
        return "Pago / Finalizado"
    if status_atual == 'Multado':
        return "Autuado"
        
    agora = datetime.now()
    fim = datetime.strptime(fim_str, '%Y-%m-%d %H:%M:%S')
    
    if agora <= fim:
        return "Regular"
    
    diferenca = agora - fim
    minutos_atraso = diferenca.total_seconds() / 60
    
    if minutos_atraso <= 5:
        return "Tolerância (Até 5 min)"
    else:
        return "Irregular (Sujeito à Multa)"

@app.route('/', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('painel'))
        
    if request.method == 'POST':
        identificador = request.form.get('identificador').strip()
        senha = request.form.get('senha').strip()
        
        conn = conectar_banco()
        user = conn.execute("SELECT * FROM usuarios WHERE identificador = ? AND senha = ?", (identificador, senha)).fetchone()
        conn.close()
        
        if user:
            session.clear()
            session['user_id'] = user['id']
            session['user_identificador'] = user['identificador']
            session['user_papel'] = user['papel']
            return redirect(url_for('painel'))
            
        flash("Identificador ou senha incorretos.", "danger")
    return render_template('login.html')

@app.route('/registrar-se', methods=['GET', 'POST'])
def registrar():
    if request.method == 'POST':
        cpf = request.form.get('cpf').strip()
        senha = request.form.get('senha').strip()
        
        conn = conectar_banco()
        try:
            conn.execute("INSERT INTO usuarios (identificador, senha, papel) VALUES (?, ?, 'motorista')", (cpf, senha))
            conn.commit()
            flash("Cadastro realizado com sucesso! Faça o seu login.", "success")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Este CPF já está cadastrado no sistema.", "danger")
        finally:
            conn.close()
    return render_template('registrar.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("Sessão encerrada com sucesso.", "info")
    return redirect(url_for('login'))

@app.route('/painel')
def painel():
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    conn = conectar_banco()
    papel = session.get('user_papel')
    
    if papel == 'motorista':
        carros = conn.execute("SELECT * FROM meus_carros WHERE usuario_id = ?", (session['user_id'],)).fetchall()
        tickets = conn.execute("SELECT * FROM tickets_vagas WHERE cpf_motorista = ? ORDER BY id DESC", (session['user_identificador'],)).fetchall()
        
        tickets_processados = []
        for t in tickets:
            t_dict = dict(t)
            t_dict['situacao'] = verificar_situacao_ticket(t['fim'], t['status'])
            tickets_processados.append(t_dict)
            
        conn.close()
        return render_template('painel_motorista.html', carros=carros, tickets=tickets_processados)
        
    elif papel == 'operador':
        vagas = conn.execute("SELECT * FROM tickets_vagas WHERE status = 'Ativo' ORDER BY id DESC").fetchall()
        
        vagas_processadas = []
        for v in vagas:
            v_dict = dict(v)
            v_dict['situacao'] = verificar_situacao_ticket(v['fim'], v['status'])
            vagas_processadas.append(v_dict)
            
        multas_aplicadas = conn.execute("SELECT * FROM multas ORDER BY id DESC").fetchall()
        conn.close()
        return render_template('painel_fiscal.html', vagas=vagas_processadas, multas=multas_aplicadas)
        
    elif papel == 'detran':
        usuarios = conn.execute("SELECT * FROM usuarios ORDER BY id DESC").fetchall()
        carros = conn.execute("SELECT * FROM meus_carros ORDER BY id DESC").fetchall()
        tickets = conn.execute("SELECT * FROM tickets_vagas ORDER BY id DESC").fetchall()
        multas = conn.execute("SELECT * FROM multas ORDER BY id DESC").fetchall()
        
        tickets_processados = []
        for t in tickets:
            t_dict = dict(t)
            t_dict['situacao'] = verificar_situacao_ticket(t['fim'], t['status'])
            tickets_processados.append(t_dict)
            
        conn.close()
        return render_template('painel_dev.html', usuarios=usuarios, carros=carros, tickets=tickets_processados, multas=multas)
    
    session.clear()
    return redirect(url_for('login'))

@app.route('/dev-adicionar-usuario', methods=['POST'])
def dev_adicionar_usuario():
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    identificador = request.form.get('identificador').strip()
    senha = request.form.get('senha').strip()
    papel = request.form.get('papel')
    
    conn = conectar_banco()
    try:
        conn.execute("INSERT INTO usuarios (identificador, senha, papel) VALUES (?, ?, ?)", (identificador, senha, papel))
        conn.commit()
        flash(f"Usuário '{identificador}' ({papel}) criado com sucesso!", "success")
    except sqlite3.IntegrityError:
        flash("Este Identificador/CPF já existe no sistema.", "danger")
    finally:
        conn.close()
    return redirect(url_for('painel'))

@app.route('/dev-editar-usuario/<int:user_id>', methods=['POST'])
def dev_editar_usuario(user_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    novo_identificador = request.form.get('identificador').strip()
    novo_papel = request.form.get('papel')
    
    conn = conectar_banco()
    usuario_antigo = conn.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,)).fetchone()
    
    if not usuario_antigo:
        conn.close()
        flash("Usuário não encontrado.", "danger")
        return redirect(url_for('painel'))
    
    if user_id == session.get('user_id') and usuario_antigo['identificador'] != novo_identificador:
        conn.close()
        flash("Por segurança, você não pode alterar seu próprio identificador enquanto estiver logado.", "warning")
        return redirect(url_for('painel'))
        
    try:
        conn.execute("UPDATE usuarios SET identificador = ?, papel = ? WHERE id = ?", (novo_identificador, novo_papel, user_id))
        conn.execute("UPDATE tickets_vagas SET cpf_motorista = ? WHERE cpf_motorista = ?", (novo_identificador, usuario_antigo['identificador']))
        
        conn.commit()
        flash("Dados do usuário atualizados com sucesso!", "success")
    except sqlite3.IntegrityError:
        flash("Erro: Este novo Identificador/CPF já está sendo usado por outra conta.", "danger")
    finally:
        conn.close()
    return redirect(url_for('painel'))

@app.route('/dev-alterar-senha/<int:user_id>', methods=['POST'])
def dev_alterar_senha(user_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    nova_senha = request.form.get('nova_senha').strip()
    
    conn = conectar_banco()
    conn.execute("UPDATE usuarios SET senha = ? WHERE id = ?", (nova_senha, user_id))
    conn.commit()
    conn.close()

    flash("Senha do usuário updated com sucesso!", "success")
    return redirect(url_for('painel'))

@app.route('/dev-remover-usuario/<int:user_id>', methods=['POST'])
def dev_remover_usuario(user_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    if user_id == session.get('user_id'):
        flash("Operação cancelada: Não pode remover a sua própria conta administrativa.", "warning")
        return redirect(url_for('painel'))
        
    conn = conectar_banco()
    conn.execute("DELETE FROM usuarios WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()

    flash("Usuário removido com sucesso.", "success")
    return redirect(url_for('painel'))

@app.route('/dev-editar-veiculo/<int:carro_id>', methods=['POST'])
def dev_editar_veiculo(carro_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    placa = request.form.get('placa').upper().strip()
    modelo = request.form.get('modelo').strip()
    cor = request.form.get('cor').strip()
    
    conn = conectar_banco()
    conn.execute("UPDATE meus_carros SET placa = ?, modelo = ?, cor = ? WHERE id = ?", (placa, modelo, cor, carro_id))
    conn.commit()
    conn.close()
    flash("Dados do veículo atualizados com sucesso!", "success")
    return redirect(url_for('painel'))

@app.route('/dev-remover-veiculo/<int:carro_id>', methods=['POST'])
def dev_remover_veiculo(carro_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    conn = conectar_banco()
    conn.execute("DELETE FROM meus_carros WHERE id = ?", (carro_id,))
    conn.commit()
    conn.close()
    
    flash("Veículo excluído do banco de dados com sucesso!", "success")
    return redirect(url_for('painel'))

@app.route('/dev-pagar-ticket/<int:ticket_id>', methods=['POST'])
def dev_pagar_ticket(ticket_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    conn = conectar_banco()
    conn.execute("UPDATE tickets_vagas SET status = 'Pago' WHERE id = ?", (ticket_id,))
    conn.commit()
    conn.close()
    
    flash("Status do ticket alterado para PAGO!", "success")
    return redirect(url_for('painel'))

@app.route('/dev-multar-ticket/<int:ticket_id>', methods=['POST'])
def dev_multar_ticket(ticket_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    conn = conectar_banco()
    ticket = conn.execute("SELECT * FROM tickets_vagas WHERE id = ?", (ticket_id,)).fetchone()
    
    if ticket:
        agora_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        conn.execute('''
            INSERT INTO multas (vaga, placa, data_hora, fiscal_responsavel)
            VALUES (?, ?, ?, ?)
        ''', (ticket['vaga'], ticket['placa'], agora_str, f"DETRAN ({session['user_identificador']})"))
        
        conn.execute("UPDATE tickets_vagas SET status = 'Multado' WHERE id = ?", (ticket_id,))
        conn.commit()
        flash(f"Ação Direta DETRAN: Veículo {ticket['placa']} autuado!", "success")
    
    conn.close()
    return redirect(url_for('painel'))

@app.route('/dev-remover-ticket/<int:ticket_id>', methods=['POST'])
def dev_remover_ticket(ticket_id):
    if 'user_id' not in session or session.get('user_papel') != 'detran':
        return redirect(url_for('login'))
        
    conn = conectar_banco()
    conn.execute("DELETE FROM tickets_vagas WHERE id = ?", (ticket_id,))
    conn.commit()
    conn.close()
    
    flash("Registro de ticket removido permanentemente da base de dados.", "success")
    return redirect(url_for('painel'))

@app.route('/pagar-ticket/<int:ticket_id>', methods=['POST'])
def pagar_ticket(ticket_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    papel = session.get('user_papel')
    
    # REGRA DE SEGURANÇA: Bloqueia totalmente o motorista
    if papel == 'motorista':
        flash("Acesso negado: Apenas fiscais de rua ou o DETRAN podem dar baixa em tickets.", "danger")
        return redirect(url_for('painel'))
        
    conn = conectar_banco()
    # Altera o estado do ticket para Pago (Apenas permitido para 'operador' ou 'detran')
    conn.execute("UPDATE tickets_vagas SET status = 'Pago' WHERE id = ?", (ticket_id,))
    conn.commit()
    conn.close()
    
    flash("Baixa efetuada com sucesso!", "success")
    return redirect(url_for('painel'))

@app.route('/cadastrar-veiculo', methods=['POST'])
def cadastrar_veiculo():
    if 'user_id' not in session or session.get('user_papel') != 'motorista': 
        return redirect(url_for('login'))
        
    placa = request.form.get('placa').upper().strip()
    modelo = request.form.get('modelo').strip()
    cor = request.form.get('cor').strip()
    
    conn = conectar_banco()
    conn.execute("INSERT INTO meus_carros (usuario_id, placa, modelo, cor) VALUES (?, ?, ?, ?)", 
                 (session['user_id'], placa, modelo, cor))
    conn.commit()
    conn.close()
    flash("Veículo cadastrado com sucesso!", "success")
    return redirect(url_for('painel'))

@app.route('/remover-veiculo/<int:carro_id>', methods=['POST'])
def remover_veiculo(carro_id):
    if 'user_id' not in session or session.get('user_papel') != 'motorista': 
        return redirect(url_for('login'))
        
    conn = conectar_banco()
    conn.execute("DELETE FROM meus_carros WHERE id = ? AND usuario_id = ?", (carro_id, session['user_id']))
    conn.commit()
    conn.close()
    flash("Veículo removido da sua lista.", "success")
    return redirect(url_for('painel'))

@app.route('/estacionar', methods=['POST'])
def estacionar():
    if 'user_id' not in session or session.get('user_papel') != 'motorista': 
        return redirect(url_for('login'))
        
    vaga = request.form.get('vaga').upper().strip()
    carro_id = request.form.get('carro_id')
    minutos = int(request.form.get('tempo'))
    
    conn = conectar_banco()
    vaga_ocupada = conn.execute("SELECT * FROM tickets_vagas WHERE vaga = ? AND status = 'Ativo'", (vaga,)).fetchone()
    
    if vaga_ocupada:
        conn.close()
        flash(f"A vaga {vaga} encontra-se ocupada no momento.", "danger")
        return redirect(url_for('painel'))
        
    carro = conn.execute("SELECT * FROM meus_carros WHERE id = ? AND usuario_id = ?", (carro_id, session['user_id'])).fetchone()
    if carro:
        inicio = datetime.now()
        fim = inicio + timedelta(minutes=minutos)
        conn.execute('''
            INSERT INTO tickets_vagas (vaga, placa, modelo, inicio, fim, cpf_motorista, status)
            VALUES (?, ?, ?, ?, ?, ?, 'Ativo')
        ''', (vaga, carro['placa'], carro['modelo'], inicio.strftime('%Y-%m-%d %H:%M:%S'), fim.strftime('%Y-%m-%d %H:%M:%S'), session['user_identificador']))
        conn.commit()
        flash(f"Vaga {vaga} reservada com sucesso!", "success")
    conn.close()
    return redirect(url_for('painel'))

@app.route('/aplicar-multa/<int:ticket_id>', methods=['POST'])
def aplicar_multa(ticket_id):
    if 'user_id' not in session or session.get('user_papel') != 'operador':
        flash("Apenas fiscais em patrulha de rua podem aplicar autuações.", "danger")
        return redirect(url_for('painel'))
        
    conn = conectar_banco()
    ticket = conn.execute("SELECT * FROM tickets_vagas WHERE id = ?", (ticket_id,)).fetchone()
    
    if ticket:
        agora_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        conn.execute('''
            INSERT INTO multas (vaga, placa, data_hora, fiscal_responsavel)
            VALUES (?, ?, ?, ?)
        ''', (ticket['vaga'], ticket['placa'], agora_str, session['user_identificador']))
        
        conn.execute("UPDATE tickets_vagas SET status = 'Multado' WHERE id = ?", (ticket_id,))
        conn.commit()
        flash(f"Autuação Manual de Rua efetuada! Veículo {ticket['placa']} multado com sucesso.", "success")
    
    conn.close()
    return redirect(url_for('painel'))

inicializar_banco()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
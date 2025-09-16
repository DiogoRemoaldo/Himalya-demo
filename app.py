from flask import Flask, request, jsonify, render_template, Response, session, redirect, url_for
from flask_cors import CORS
import sqlite3
import os
import csv
import io
from datetime import datetime, timezone, timedelta

app = Flask(__name__)
app.secret_key = 'uma-chave-secreta-muito-segura-e-dificil-de-adivinhar' # Importante para usar sessões
CORS(app)  # Permite requisições do frontend

# Configuração do banco de dados
DATABASE = 'dados.db'

def get_db():
    """Conecta ao banco de dados"""
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    """Inicializa o banco de dados criando a tabela se não existir"""
    with app.app_context():
        db = get_db()

        # Verifica se a tabela antiga existe
        cursor = db.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='textos'")
        tabela_antiga_existe = cursor.fetchone()

        # Cria nova tabela
        db.execute('''
            CREATE TABLE IF NOT EXISTS registos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                email TEXT NOT NULL,
                contacto TEXT NOT NULL,
                profissao TEXT,
                data_nascimento TEXT NOT NULL,
                projeto TEXT,
                data_criacao DATETIME,
                is_test INTEGER DEFAULT 0
            )
        ''')

        # Verifica se a coluna projeto existe, se não, adiciona
        try:
            cursor.execute("SELECT projeto FROM registos LIMIT 1")
        except sqlite3.OperationalError:
            # Coluna projeto não existe, vamos adicioná-la
            db.execute("ALTER TABLE registos ADD COLUMN projeto TEXT")
            print("Coluna 'projeto' adicionada à tabela registos")

        # Verifica se a coluna prefixo_pais existe, se não, adiciona
        try:
            cursor.execute("SELECT prefixo_pais FROM registos LIMIT 1")
        except sqlite3.OperationalError:
            # Coluna prefixo_pais não existe, vamos adicioná-la
            db.execute("ALTER TABLE registos ADD COLUMN prefixo_pais TEXT NOT NULL DEFAULT '+351'")
            print("Coluna 'prefixo_pais' adicionada à tabela registos")

        # Verifica se a coluna is_test existe (para compatibilidade com tabelas antigas)
        try:
            cursor.execute("SELECT is_test FROM registos LIMIT 1")
        except sqlite3.OperationalError:
            # Coluna is_test não existe, vamos adicioná-la (para tabelas antigas)
            db.execute("ALTER TABLE registos ADD COLUMN is_test INTEGER DEFAULT 0")
            print("Coluna 'is_test' adicionada à tabela registos")
            # Marca registos de teste existentes
            cursor.execute('UPDATE registos SET is_test = 1 WHERE email = "email@exemplo.com"')
            print(f"Marcados {cursor.rowcount} registos como teste")

        # Verifica se a coluna servico_pretendido existe
        try:
            cursor.execute("SELECT servico_pretendido FROM registos LIMIT 1")
        except sqlite3.OperationalError:
            # Coluna servico_pretendido não existe, vamos adicioná-la
            db.execute("ALTER TABLE registos ADD COLUMN servico_pretendido TEXT")
            print("Coluna 'servico_pretendido' adicionada à tabela registos")

        # Migra dados da tabela antiga se existir
        if tabela_antiga_existe:
            try:
                # Migra dados existentes para a nova estrutura (com valores padrão)
                db.execute('''
                    INSERT INTO registos (nome, email, contacto, profissao, data_nascimento, projeto, is_test)
                    SELECT
                        'Nome não informado' as nome,
                        'email@exemplo.com' as email,
                        '000000000' as contacto,
                        NULL as profissao,
                        '01/01/0000' as data_nascimento,
                        texto as projeto,
                        1 as is_test  -- Marca como teste pois são dados de migração
                    FROM textos
                ''')
                db.commit()

                # Remove a tabela antiga após migração bem-sucedida
                db.execute("DROP TABLE textos")
                db.commit()

                print("Dados migrados da tabela antiga para a nova estrutura (todos marcados como teste)")
                print("Tabela antiga 'textos' removida para evitar migrações futuras")

            except Exception as e:
                print(f"Aviso: Não foi possível migrar dados antigos: {e}")

        db.commit()

@app.route('/')
def index():
    """Serve a página principal"""
    return render_template('Himalaya.html')

@app.route('/login')
def login_page():
    """Serve a página de login"""
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Endpoint para terminar a sessão do utilizador"""
    session.pop('logged_in', None)
    return redirect(url_for('login_page'))

@app.route('/admin')
def admin():
    """Serve a página de administração, protegida por login"""
    if not session.get('logged_in'):
        return redirect(url_for('login_page'))
    return render_template('admin.html')

@app.route('/api/login', methods=['POST'])
def api_login():
    """Endpoint para processar o login"""
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    # ATENÇÃO: Para uma aplicação real, estas credenciais devem ser geridas de forma segura
    # (ex: hash de passwords, guardadas numa base de dados ou variáveis de ambiente)
    if username == 'DR13' and password == 'nieh@13':
        session['logged_in'] = True
        return jsonify({'success': True})
    else:
        return jsonify({'success': False, 'message': 'Nome de utilizador ou palavra-passe incorretos'}), 401

@app.route('/api/salvar', methods=['POST'])
def salvar_registo():
    """Endpoint para salvar registo na base de dados"""
    try:
        data = request.get_json()

        # Extrair campos obrigatórios
        nome = data.get('nome', '').strip()
        email = data.get('email', '').strip()
        prefixo_pais = data.get('prefixo_pais', '').strip()
        numero_telefone = data.get('numero_telefone', '').strip()
        data_nascimento = data.get('data_nascimento', '').strip()

        # Campos opcionais
        profissao = data.get('profissao', '').strip() or None
        servico_pretendido = data.get('servico_pretendido', [])
        if servico_pretendido:
            servico_pretendido = ', '.join(servico_pretendido)  # Converter lista para string separada por vírgula
        else:
            servico_pretendido = None
        projeto = data.get('projeto', '').strip() or None

        # Combinar prefixo + número para formar contacto completo
        contacto = prefixo_pais + numero_telefone

        # Verificar se foi explicitamente marcado como teste
        is_test_explicit = data.get('is_test', 0)
        if is_test_explicit == 1:
            is_test = 1
        else:
            # Determinar se é registo de teste (baseado em padrões comuns)
            is_test = (
                # Padrões de email de teste
                "@teste." in email.lower() or
                "@exemplo." in email.lower() or
                "teste" in email.lower() or
                email == "email@exemplo.com" or

                # Padrões de contacto de teste
                contacto == "000000000" or
                numero_telefone == "000000000" or
                numero_telefone == "999888777" or
                numero_telefone.startswith("999") or

                # Padrões de nome de teste
                nome.lower() in ["nome não informado", "teste", "test", "teste automático", "test automático"] or
                nome.lower().startswith("teste ") or
                nome.lower().startswith("test ") or
                "teste" in nome.lower() or
                "test" in nome.lower() or
                "funcionalidade" in nome.lower() or
                "automático" in nome.lower() or
                "automatizado" in nome.lower() or

                # Padrões de profissão de teste
                profissao and ("teste" in profissao.lower() or "tester" in profissao.lower()) or

                # Padrões de projeto de teste
                projeto and (
                    "teste" in projeto.lower() or
                    "test" in projeto.lower() or
                    "script de teste" in projeto.lower() or
                    "automático" in projeto.lower() or
                    "automatizado" in projeto.lower()
                )
            )

        # Validações
        if not nome:
            return jsonify({'success': False, 'message': 'Nome é obrigatório'}), 400

        if not email:
            return jsonify({'success': False, 'message': 'Email é obrigatório'}), 400

        if not prefixo_pais:
            return jsonify({'success': False, 'message': 'Prefixo do país é obrigatório'}), 400

        if not numero_telefone:
            return jsonify({'success': False, 'message': 'Número telefónico é obrigatório'}), 400

        if not data_nascimento:
            return jsonify({'success': False, 'message': 'Data de nascimento é obrigatória'}), 400

        # Validar formato da data
        try:
            dia, mes, ano = data_nascimento.split('/')
            if len(dia) != 2 or len(mes) != 2 or len(ano) != 4:
                raise ValueError("Formato inválido")
            datetime(int(ano), int(mes), int(dia))
        except:
            return jsonify({'success': False, 'message': 'Data deve estar no formato DD/MM/AAAA'}), 400

        # Validar formato do prefixo
        import re
        if not re.match(r'^\+\d{1,4}$', prefixo_pais):
            return jsonify({'success': False, 'message': 'Prefixo do país deve estar no formato +XXX'}), 400

        # Validar número telefónico (apenas números)
        if not numero_telefone.isdigit():
            return jsonify({'success': False, 'message': 'Número telefónico deve conter apenas números'}), 400

        # Criar timestamp em Lisbon time (UTC+1)
        lisbon_tz = timezone(timedelta(hours=1))  # Europe/Lisbon UTC+1
        timestamp_lisbon = datetime.now(lisbon_tz).strftime('%Y-%m-%d %H:%M:%S')

        db = get_db()
        db.execute('''
            INSERT INTO registos (nome, email, contacto, prefixo_pais, profissao, servico_pretendido, data_nascimento, projeto, data_criacao, is_test)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (nome, email, contacto, prefixo_pais, profissao, servico_pretendido, data_nascimento, projeto, timestamp_lisbon, is_test))
        db.commit()

        return jsonify({'success': True, 'message': 'Registo salvo com sucesso!'})

    except Exception as e:
        return jsonify({'success': False, 'message': f'Erro ao salvar: {str(e)}'}), 500

@app.route('/api/listar', methods=['GET'])
def listar_registos():
    """Endpoint para listar todos os registos"""
    try:
        db = get_db()
        registos = db.execute('SELECT * FROM registos ORDER BY data_criacao DESC').fetchall()

        result = []
        for registo in registos:
            result.append({
                'id': registo['id'],
                'nome': registo['nome'],
                'email': registo['email'],
                'contacto': registo['contacto'],
                'prefixo_pais': registo['prefixo_pais'],
                'profissao': registo['profissao'],
                'servico_pretendido': registo['servico_pretendido'],
                'data_nascimento': registo['data_nascimento'],
                'projeto': registo['projeto'],
                'data_criacao': registo['data_criacao'],
                'is_test': registo['is_test']
            })

        return jsonify({'success': True, 'dados': result})

    except Exception as e:
        return jsonify({'success': False, 'message': f'Erro ao listar: {str(e)}'}), 500

@app.route('/api/apagar/<int:id>', methods=['DELETE'])
def apagar_registo(id):
    """Endpoint para apagar um registo específico"""
    try:
        db = get_db()
        db.execute('DELETE FROM registos WHERE id = ?', (id,))
        db.commit()

        return jsonify({'success': True, 'message': 'Registo apagado com sucesso!'})

    except Exception as e:
        return jsonify({'success': False, 'message': f'Erro ao apagar: {str(e)}'}), 500

@app.route('/api/exportar-registo-csv/<int:id>', methods=['GET'])
def exportar_registo_csv(id):
    """Endpoint para exportar um registo específico para CSV"""
    try:
        db = get_db()
        registo = db.execute('SELECT * FROM registos WHERE id = ?', (id,)).fetchone()

        if not registo:
            return jsonify({'success': False, 'message': 'Registo não encontrado'}), 404

        # Criar arquivo CSV em memória
        output = io.StringIO()
        writer = csv.writer(output)

        # Cabeçalhos
        writer.writerow(['ID', 'Nome', 'Email', 'Contacto', 'Prefixo País', 'Profissão', 'Data Nascimento', 'Projeto', 'Data Criação', 'Tipo'])

        # Dados do registo
        tipo_registo = 'Teste' if registo['is_test'] else 'Real'
        writer.writerow([
            registo['id'],
            registo['nome'],
            registo['email'],
            registo['contacto'],
            registo['prefixo_pais'],
            registo['profissao'] or '',
            registo['servico_pretendido'] or '',
            registo['data_nascimento'],
            registo['projeto'] or '',
            registo['data_criacao'],
            tipo_registo
        ])

        # Preparar resposta
        output.seek(0)
        filename = f'registo_individual_{id}.csv'

        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )

    except Exception as e:
        return jsonify({'success': False, 'message': f'Erro ao exportar: {str(e)}'}), 500

@app.route('/api/apagar-todos', methods=['DELETE'])
def apagar_todos():
    """Endpoint para apagar todos os registos de um tipo específico"""
    tipo = request.args.get('tipo', '')

    if tipo not in ['reais', 'testes']:
        return jsonify({'success': False, 'message': 'Tipo inválido. Use "reais" ou "testes"'}), 400

    try:
        db = get_db()

        if tipo == 'reais':
            cursor = db.execute('SELECT COUNT(*) FROM registos WHERE is_test = 0')
            count = cursor.fetchone()[0]
            db.execute('DELETE FROM registos WHERE is_test = 0')
            tipo_texto = 'registos reais'
        else:  # testes
            cursor = db.execute('SELECT COUNT(*) FROM registos WHERE is_test = 1')
            count = cursor.fetchone()[0]
            db.execute('DELETE FROM registos WHERE is_test = 1')
            tipo_texto = 'registos de teste'

        db.commit()

        return jsonify({
            'success': True,
            'message': f'{count} {tipo_texto} foram apagados com sucesso!'
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'Erro ao apagar registos: {str(e)}'}), 500

@app.route('/api/exportar-todos-csv', methods=['GET'])
def exportar_todos_csv():
    """Endpoint para exportar todos os registos de um tipo específico para CSV"""
    tipo = request.args.get('tipo', '')

    if tipo not in ['reais', 'testes']:
        return jsonify({'success': False, 'message': 'Tipo inválido. Use "reais" ou "testes"'}), 400

    try:
        db = get_db()

        if tipo == 'reais':
            registos = db.execute('SELECT * FROM registos WHERE is_test = 0 ORDER BY data_criacao DESC').fetchall()
            filename = 'registos_reais_todos.csv'
            tipo_texto = 'registos reais'
        else:  # testes
            registos = db.execute('SELECT * FROM registos WHERE is_test = 1 ORDER BY data_criacao DESC').fetchall()
            filename = 'registos_teste_todos.csv'
            tipo_texto = 'registos de teste'

        # Criar arquivo CSV em memória
        output = io.StringIO()
        writer = csv.writer(output)

        # Cabeçalhos
        writer.writerow(['ID', 'Nome', 'Email', 'Contacto', 'Prefixo País', 'Profissão', 'Serviço Pretendido', 'Data Nascimento', 'Projeto', 'Data Criação', 'Tipo'])

        # Dados dos registos
        for registo in registos:
            tipo_registo = 'Teste' if registo['is_test'] else 'Real'
            writer.writerow([
                registo['id'],
                registo['nome'],
                registo['email'],
                registo['contacto'],
                registo['prefixo_pais'],
                registo['profissao'] or '',
                registo['servico_pretendido'] or '',
                registo['data_nascimento'],
                registo['projeto'] or '',
                registo['data_criacao'],
                tipo_registo
            ])

        # Preparar resposta
        output.seek(0)

        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )

    except Exception as e:
        return jsonify({'success': False, 'message': f'Erro ao exportar {tipo_texto}: {str(e)}'}), 500

if __name__ == '__main__':
    # Inicializa o banco de dados
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)

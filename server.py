from flask import Flask, request, jsonify
from flask_cors import CORS
import pyodbc
import google.generativeai as genai
import os
from dotenv import load_dotenv

# --- CONFIGURAÇÃO ---
load_dotenv()
app = Flask(__name__)
CORS(app) # Permite que o JavaScript converse com o Python

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel('models/gemini-2.0-flash')

SERVER = os.getenv("DB_SERVER", r".\SQLEXPRESS")
DATABASE = os.getenv("DB_DATABASE", "AgroDemo")
CONN_STR = f"Driver={{ODBC Driver 17 for SQL Server}};Server={SERVER};Database={DATABASE};Trusted_Connection=yes;"

# --- FUNÇÕES DO AGENTE (Reutilizadas) ---
def executar_query(sql):
    try:
        conn = pyodbc.connect(CONN_STR)
        cursor = conn.cursor()
        cursor.execute(sql)
        if sql.strip().upper().startswith("SELECT"):
            colunas = [column[0] for column in cursor.description]
            rows = cursor.fetchall()
            resultado = f"Colunas: {colunas}\n"
            for row in rows: resultado += str(tuple(row)) + "\n"
        else:
            conn.commit()
            resultado = "Comando executado com sucesso."
        conn.close()
        return resultado
    except Exception as e:
        return f"Erro no Banco: {e}"

def consultar_cerebro(pergunta_usuario):
    # 1. Recupera contexto (RAG simplificado)
    # Lê as regras aprendidas
    regras = executar_query("SELECT topico, regra_texto FROM kb_regras_negocio")
    # Lê as tabelas do negócio
    tabelas = executar_query("SELECT name FROM sys.tables WHERE name NOT LIKE 'kb_%' AND name NOT LIKE 'sys%'")
    
    prompt = f"""
    Atue como Especialista Logix e Engenheiro de Dados.
    
    SUA MEMÓRIA (Regras aprendidas):
    {regras}
    
    TABELAS DISPONÍVEIS:
    {tabelas}
    
    USUÁRIO: "{pergunta_usuario}"
    
    INSTRUÇÃO:
    - Se for uma pergunta, responda ou gere o SELECT SQL para buscar o dado.
    - Se for um ensinamento (ex: "Aprenda que..."), gere o INSERT SQL para a tabela 'kb_regras_negocio'.
    - Responda APENAS o texto da resposta ou o código SQL puro.
    """
    
    resposta_ia = model.generate_content(prompt).text
    sql_limpo = resposta_ia.replace("```sql", "").replace("```", "").strip()
    
    # Se a IA mandou SQL, executa
    if sql_limpo.upper().startswith("SELECT") or sql_limpo.upper().startswith("INSERT"):
        return executar_query(sql_limpo)
    else:
        return resposta_ia

# --- ROTAS DA API (Onde o JS conecta) ---
@app.route('/chat', methods=['POST'])
def chat():
    dados = request.json
    mensagem = dados.get('mensagem')
    print(f"Recebido do Site: {mensagem}")
    
    resposta = consultar_cerebro(mensagem)
    
    return jsonify({"resposta": resposta})

if __name__ == '__main__':
    print("Servidor Web rodando na porta 5000...")
    app.run(debug=True, port=5000)
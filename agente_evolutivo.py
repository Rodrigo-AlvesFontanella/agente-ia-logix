import pyodbc
import google.generativeai as genai
import os
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel('models/gemini-2.0-flash')

# --- CONFIGURAÇÃO DE ACESSO ---
SERVER = os.getenv("DB_SERVER", r".\SQLEXPRESS")
DATABASE = os.getenv("DB_DATABASE", "AgroDemo")
CONN_STR = f"Driver={{ODBC Driver 17 for SQL Server}};Server={SERVER};Database={DATABASE};Trusted_Connection=yes;"

# --- FUNÇÕES DE BANCO DE DADOS ---

def executar_leitura(sql):
    """Executa SELECTs (Seguro)"""
    try:
        conn = pyodbc.connect(CONN_STR)
        cursor = conn.cursor()
        cursor.execute(sql)
        # Formata resultado simples
        colunas = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
        resultado = f"Colunas: {colunas}\n"
        for row in rows: resultado += str(tuple(row)) + "\n"
        conn.close()
        return resultado
    except Exception as e:
        return f"Erro na leitura: {e}"

def executar_aprendizado(sql):
    """Executa INSERTs (Apenas na tabela de conhecimento)"""
    # GUARDRAIL: Impede que a IA tente apagar coisas ou mexer no ERP
    if "kb_regras_negocio" not in sql.lower() or "insert" not in sql.lower():
        return "BLOQUEIO: Só é permitido inserir na tabela 'kb_regras_negocio'."
    
    try:
        conn = pyodbc.connect(CONN_STR)
        cursor = conn.cursor()
        cursor.execute(sql)
        conn.commit()
        conn.close()
        return "✅ Nova regra aprendida e gravada no banco com sucesso!"
    except Exception as e:
        return f"Erro na gravação: {e}"

# ---(RAG) ---

def carregar_conhecimento_acumulado():
    """Lê todas as regras que a IA já aprendeu"""
    sql = "SELECT topico, regra_texto FROM kb_regras_negocio"
    regras = executar_leitura(sql)
    return regras

def carregar_estrutura_tecnica():
    """Lê o nome das tabelas do negócio"""
    sql = "SELECT name FROM sys.tables WHERE name NOT LIKE 'kb_%' AND name NOT LIKE 'sys%'"
    tabelas = executar_leitura(sql)
    return tabelas

# --- O Gerenciador ---

def conversar_com_agente(mensagem_usuario):
    # 1. Carrega a memória atual
    memoria_regras = carregar_conhecimento_acumulado()
    memoria_tabelas = carregar_estrutura_tecnica()
    
    print(f"\nContexto carregado. Pensando...")

    # 2. decide se vai RESPONDER ou APRENDER
    prompt = f"""
    Você é um Gerente de Processos do ERP Logix.
    
    SUA MEMÓRIA ATUAL (Regras que você já sabe):
    {memoria_regras}
    
    TABELAS DISPONÍVEIS NO SISTEMA:
    {memoria_tabelas}
    
    ---
    MENSAGEM DO USUÁRIO: "{mensagem_usuario}"
    ---
    
    DECISÃO:
    1. Se o usuário estiver ENSINANDO uma regra nova ou corrigindo um processo:
       - Gere APENAS um comando SQL INSERT para salvar isso na tabela 'kb_regras_negocio'.
       - Exemplo: INSERT INTO kb_regras_negocio (topico, regra_texto) VALUES ('VENDAS', 'O pedido só sai se tiver saldo');
    
    2. Se o usuário estiver PERGUNTANDO algo:
       - Responda a pergunta usando sua memória e as tabelas.
       - Se precisar de dados, gere o SELECT das tabelas do negócio.
    
    IMPORTANTE: Responda APENAS o código SQL (INSERT ou SELECT) ou o texto da resposta.
    """
    
    resposta_ia = model.generate_content(prompt).text.strip()
    
    # Remove formatação markdown
    resposta_limpa = resposta_ia.replace("```sql", "").replace("```", "").strip()
    
    print(f"Ação da IA: {resposta_limpa[:50]}...")

    # 3. Execução da Ação
    if resposta_limpa.upper().startswith("INSERT"):
        # Modo Aprendizado
        return executar_aprendizado(resposta_limpa)
    
    elif resposta_limpa.upper().startswith("SELECT"):
        # Modo Consulta de Dados
        dados = executar_leitura(resposta_limpa)
        # (Opcional) Poderia mandar os dados de volta pra IA explicar, mas vamos simplificar
        return f"Dados encontrados:\n{dados}"
    
    else:
        # Modo Conversa/Explicação
        return resposta_limpa

# --- LOOP ---
if __name__ == "__main__":
    print("Agente Evolutivo Iniciado!")
    print("Dica: Tente ensinar algo, ex: 'Aprenda que a tabela de itens é a ped_itens'")
    
    while True:
        msg = input("\nVocê: ")
        if msg.lower() in ['sair', 'exit']: break
        
        resp = conversar_com_agente(msg)
        print(f"\nAgente: {resp}")
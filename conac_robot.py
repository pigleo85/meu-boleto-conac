import os
import time
import re
import requests
from playwright.sync_api import sync_playwright

def enviar_telegram_documento(caminho_arquivo, legenda):
    token = os.environ['TELEGRAM_TOKEN']
    chat_id = os.environ['TELEGRAM_CHAT_ID']
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    
    with open(caminho_arquivo, "rb") as file:
        payload = {"chat_id": chat_id, "caption": legenda, "parse_mode": "Markdown"}
        files = {"document": file}
        response = requests.post(url, data=payload, files=files)
        
    if response.status_code != 200:
        print(f"❌ Falha na API do Telegram: {response.text}")
        raise Exception("Erro no envio do Telegram")

def encontrar_em_qualquer_frame(page, seletor, regex_texto=None, timeout_segundos=60, pegar_ultimo=False):
    """Varre continuamente a página principal e todos os iframes até encontrar o elemento visível."""
    inicio = time.time()
    padrao = re.compile(regex_texto, re.IGNORECASE) if regex_texto else None
    
    while time.time() - inicio < timeout_segundos:
        for frame in page.frames:
            try:
                loc = frame.locator(seletor)
                if padrao:
                    loc = loc.filter(has_text=padrao)
                loc = loc.locator("visible=true")
                if loc.count() > 0:
                    return loc.last if pegar_ultimo else loc.first
            except Exception:
                pass
        time.sleep(1)
        
    desc = regex_texto if regex_texto else seletor
    raise TimeoutError(f"Elemento '{desc}' não encontrado após {timeout_segundos}s.")

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={'width': 1280, 'height': 800},
            accept_downloads=True
        )
        page = context.new_page()
        
        try:
            print("🚀 Acessando portal de login da Conac...")
            page.goto("https://conac.com.br/login-area-do-cliente/", wait_until="domcontentloaded", timeout=120000)
            time.sleep(4)
            
            print("🔢 Digitando CPF...")
            input_cpf = encontrar_em_qualquer_frame(
                page, 
                "input[type='text'], input[placeholder*='CPF' i], input[name*='cpf' i], input", 
                timeout_segundos=45
            )
            input_cpf.click()
            input_cpf.press_sequentially(os.environ['CONAC_CPF'], delay=50)
            
            print("🔘 Clicando em Entrar...")
            btn_entrar = encontrar_em_qualquer_frame(
                page, 
                "a, button, span, div", 
                r"^Entrar$", 
                timeout_segundos=30,
                pegar_ultimo=True
            )
            btn_entrar.click()
            
            time.sleep(3)
            
            print("📧 Digitando e-mail cadastrado...")
            input_email = encontrar_em_qualquer_frame(
                page, 
                "input[type='email'], input[placeholder*='e-mail' i], input[placeholder*='email' i], input[type='text']", 
                timeout_segundos=30
            )
            input_email.click()
            input_email.press_sequentially(os.environ['CONAC_EMAIL'], delay=40)
            time.sleep(1)
            
            print("🔘 Clicando em Confirmar e entrar...")
            btn_confirmar = encontrar_em_qualquer_frame(
                page, 
                "button, input[type='submit'], a, span, div", 
                r"Confirmar\s*e\s*entrar", 
                timeout_segundos=30,
                pegar_ultimo=True
            )
            btn_confirmar.click(force=True)
            
            # Caso ainda esteja na tela de e-mail, força envio via Enter
            time.sleep(2)
            if input_email.is_visible():
                input_email.press("Enter")
            
            time.sleep(5)
            
            print("📋 Procurando botão do boleto...")
            btn_abrir_boleto = encontrar_em_qualquer_frame(
                page, 
                "a, button, span, div, td", 
                r"(Abrir|Visualizar|Baixar|Ver)\s*boleto|2ª\s*via", 
                timeout_segundos=60,
                pegar_ultimo=True
            )
            btn_abrir_boleto.click()
            
            time.sleep(3)
            
            print("📥 Procurando botão Abrir PDF e aguardando download...")
            btn_abrir_pdf = encontrar_em_qualquer_frame(
                page, 
                "a, button, span, div, td", 
                r"(Abrir|Baixar|Visualizar)\s*PDF", 
                timeout_segundos=60,
                pegar_ultimo=True
            )
            
            with page.expect_download(timeout=90000) as download_info:
                btn_abrir_pdf.click()
                
            download = download_info.value
            caminho_pdf = "boleto_conac.pdf"
            download.save_as(caminho_pdf)
            print(f"✅ Download concluído: {caminho_pdf}")
            
            print("📤 Enviando boleto para o Telegram...")
            enviar_telegram_documento(caminho_pdf, "📄 *Seu Boleto Conac do Mês Chegou!*")
            print("✨ Boleto enviado com sucesso!")

        except Exception as e:
            print(f"❌ Erro durante o processo: {e}")
            caminho_print = "erro_execucao.png"
            page.screenshot(path=caminho_print, full_page=True)
            try:
                enviar_telegram_documento(caminho_print, f"⚠️ *Falha ao buscar boleto Conac:*\n`{str(e)}`")
            except Exception:
                pass
            raise e
        finally:
            browser.close()

if __name__ == "__main__":
    run()

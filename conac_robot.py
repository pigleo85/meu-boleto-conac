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

def encontrar_em_qualquer_frame(page, seletor, regex_texto=None, timeout_segundos=45, pegar_ultimo=False):
    """Varre continuamente a página principal e todos os frames/framesets até encontrar o elemento visível."""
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
            print("🚀 Acessando portal Webware da Conac...")
            page.goto("https://www.webware.com.br/bin/administradora/default.asp?adm=19834090", wait_until="domcontentloaded", timeout=120000)
            time.sleep(3)
            
            print("👤 Digitando usuário...")
            input_usuario = encontrar_em_qualquer_frame(
                page,
                "input[type='text'], input[name*='usu' i], input[name*='login' i], input[id*='usu' i]",
                timeout_segundos=30
            )
            input_usuario.fill(os.environ['CONAC_USUARIO'])
            
            print("🔑 Digitando senha...")
            input_senha = encontrar_em_qualquer_frame(
                page,
                "input[type='password']",
                timeout_segundos=30
            )
            input_senha.fill(os.environ['CONAC_SENHA'])
            
            print("🔘 Entrando no sistema...")
            try:
                btn_login = encontrar_em_qualquer_frame(
                    page,
                    "input[type='submit'], input[type='button'], input[type='image'], button, a",
                    r"Entrar|Acessar|Ok|Login|Confirmar",
                    timeout_segundos=10
                )
                btn_login.click()
            except Exception:
                input_senha.press("Enter")
                
            time.sleep(5)
            
            # Tenta clicar em 2a via de boleto (apenas em links/botões/spans exatos, sem pegar divs pais)
            # Se não aparecer direto na home, abre o menu lateral "Finanças" primeiro
            print("📋 Procurando 2a via de boleto...")
            try:
                btn_segunda_via = encontrar_em_qualquer_frame(
                    page,
                    "a, button, span",
                    r"^\s*2[aª]?\s*via\s*(de\s*)?boleto\s*$",
                    timeout_segundos=10,
                    pegar_ultimo=True
                )
                btn_segunda_via.click()
            except Exception:
                print("💰 Abrindo menu Finanças...")
                menu_financas = encontrar_em_qualquer_frame(
                    page,
                    "a, button, span",
                    r"^\s*Finanças\s*$",
                    timeout_segundos=20,
                    pegar_ultimo=True
                )
                menu_financas.click()
                time.sleep(2)
                
                btn_segunda_via = encontrar_em_qualquer_frame(
                    page,
                    "a, button, span",
                    r"2[aª]?\s*via\s*(de\s*)?boleto|Boletos",
                    timeout_segundos=30,
                    pegar_ultimo=True
                )
                btn_segunda_via.click()
            
            time.sleep(4)
            
            print("🧾 Clicando em Gerar boleto...")
            btn_gerar = encontrar_em_qualquer_frame(
                page,
                "a, button, input[type='submit'], input[type='button'], span",
                r"Gerar\s*boleto",
                timeout_segundos=45,
                pegar_ultimo=True
            )
            
            caminho_pdf = "boleto_conac.pdf"
            baixou = False
            
            try:
                with page.expect_download(timeout=15000) as download_info:
                    btn_gerar.click()
                download = download_info.value
                download.save_as(caminho_pdf)
                baixou = True
            except Exception:
                time.sleep(5)
                paginas = context.pages
                pagina_alvo = paginas[-1] if len(paginas) > 1 else page
                pagina_alvo.wait_for_load_state("networkidle", timeout=30000)
                
                if ".pdf" in pagina_alvo.url.lower():
                    response = context.request.get(pagina_alvo.url)
                    with open(caminho_pdf, "wb") as f:
                        f.write(response.body())
                else:
                    pagina_alvo.pdf(path=caminho_pdf, format="A4", print_background=True)
                baixou = True

            if baixou and os.path.exists(caminho_pdf):
                print(f"✅ Boleto salvo com sucesso: {caminho_pdf}")
                print("📤 Enviando boleto para o Telegram...")
                enviar_telegram_documento(caminho_pdf, "📄 *Seu Boleto Conac do Mês Chegou!*")
                print("✨ Boleto enviado com sucesso!")
            else:
                raise Exception("Não foi possível capturar o arquivo PDF do boleto.")

        except Exception as e:
            print(f"❌ Erro durante o processo: {e}")
            caminho_print = "erro_execucao.png"
            page.screenshot(path=caminho_print, full_page=True)
            try:
                enviar_telegram_documento(caminho_print, f"⚠️ *Falha ao buscar boleto Conac (Webware):*\n`{str(e)}`")
            except Exception:
                pass
            raise e
        finally:
            browser.close()

if __name__ == "__main__":
    run()

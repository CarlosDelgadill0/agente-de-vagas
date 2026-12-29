"""Tela local da fila de vagas (etapa 7).

Uso:  python servidor.py [--dados PASTA] [--criterios perfil/criterios.json]
                         [--curriculos perfil/curriculos.json] [--porta 8765] [--sem-navegador]

Abre http://127.0.0.1:8765 no navegador. Só a biblioteca padrão do Python: nada para
instalar. O servidor só escuta no próprio computador (127.0.0.1) e só aceita pedidos da
própria tela. Para desligar: Ctrl+C no terminal.

A tela usa o mesmo motor da linha de comando (agente_vagas.executar): coleta, filtro,
ranking, vetos e vagas novas. Na pasta de dados ficam estado_vagas.json, vagas_produto.csv
(exportação) e fila_status.json (suas marcações). Todos fora do Git.
"""

import argparse
import json
import os
import socket
import sys
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import aderencia
import agente_vagas
import curriculos
import equivalencia
import exportar
import fila
import negativas
import novidades
import portais
import verificar_links

RAIZ = os.path.dirname(os.path.abspath(__file__))
PAGINA = os.path.join(RAIZ, "web", "index.html")
CABECALHO_DA_TELA = "X-Fila-Vagas"  # outro site não consegue mandar este cabeçalho sem permissão
LIMITE_CORPO = 20000          # bytes; o que a tela manda cabe com folga
LIMITE_LEITURA = 1_000_000    # bytes lidos (e descartados) de um pedido recusado
ESPERA_CONEXAO = 10           # segundos sem receber nada antes de largar a conexão
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class App:
    """Estado da tela: caminhos, critérios e a fila em memória (sempre igual ao arquivo)."""

    def __init__(self, dados, criterios, buscar=agente_vagas.buscar_fonte, fontes=None,
                 relogio=agente_vagas.agora_iso, config_curriculos=None, abrir_url=None):
        self.config_curriculos = config_curriculos  # None = sem etiqueta de currículo
        # abrir_url: GET de portais.py, para confirmar vaga no portal e fechar link fora do
        # ar. None = a tela não abre link nenhum (padrão nos testes).
        self.abrir_url = abrir_url
        self.dados = dados
        self.arquivo_negativas = os.path.join(dados, negativas.ARQUIVO_ESTADO)
        self.estado = os.path.join(dados, "estado_vagas.json")
        self.csv = os.path.join(dados, "vagas_produto.csv")
        self.arquivo_fila = os.path.join(dados, "fila_status.json")
        self.criterios, self.buscar, self.relogio = criterios, buscar, relogio
        self.fontes = agente_vagas.FONTES if fontes is None else fontes
        self.descricoes = {}  # chave -> texto do anúncio na última busca (só em memória; lote.py usa)
        self.faixas = {}  # chave -> salário que a fonte informou em campo próprio (idem)
        # Fila ilegível -> FilaInvalida sobe e nada é sobrescrito.
        self.fila = fila.carregar(self.arquivo_fila)
        self._versao = self._versao_do_arquivo()
        if self.fila is None:
            importada = fila.importar_csv(self.csv, {f.empresa: f.chave for f in self.fontes},
                                          self.relogio())
            if importada is not None:
                fila.salvar(self.arquivo_fila, importada)
            self.fila = importada or fila.vazia()

    def _versao_do_arquivo(self):
        try:
            st = os.stat(self.arquivo_fila)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def sincronizar(self):
        """Relê a fila se outro programa (ex.: negativas.py) gravou o arquivo depois da
        última leitura ou gravação da tela. Arquivo ilegível -> mantém a fila em memória."""
        versao = self._versao_do_arquivo()
        if versao is None or versao == self._versao:
            return
        try:
            lida = fila.carregar(self.arquivo_fila)
        except fila.FilaInvalida:
            return
        if lida is not None:
            self.fila, self._versao = lida, versao

    def _gravar(self, nova):
        fila.salvar(self.arquivo_fila, nova)  # se falhar, a fila em memória não muda
        self.fila = nova
        self._versao = self._versao_do_arquivo()

    def tela(self):
        self.sincronizar()
        vagas = fila.listar(self.fila)
        equivalencia.anotar(vagas, self._externas())  # situação, equivalente, equipe que recusou
        for v in vagas:  # calculado na hora; nunca gravado na fila
            v["curriculo"] = curriculos.recomendar(v, self.config_curriculos)
            v["situacao_rotulo"] = equivalencia.ROTULOS[v["situacao"]]
            v.pop("assinatura", None)  # só serve para comparar; a tela não precisa
        return {"vagas": vagas, "contagens": fila.contagens(self.fila),
                "ultima_busca": self.fila["ultima_busca"], "status": fila.STATUS,
                "motivos_descarte": fila.MOTIVOS_DESCARTE, "exportacao": self._previa_exportacao()}

    def _previa_exportacao(self):
        """Quanto sairia numa exportação de novidades. Estado ilegível -> None (a tela abre)."""
        try:
            return exportar.previa(self.fila, exportar.carregar_externas(self.dados),
                                   exportar.carregar_estado(self.dados))
        except (OSError, ValueError):
            return None

    def exportar(self, tudo=False):
        """Grava a planilha em exportacoes/. Devolve a tela com o resultado da exportação."""
        self.sincronizar()
        r = exportar.exportar(self.dados, self.fila, self.relogio(), tudo=tudo is True)
        resposta = self.tela()
        resposta["exportado"] = {k: r[k] for k in ("arquivo", "novas", "mudaram", "ja_enviadas", "total")}
        return resposta

    def arquivo_exportado(self, nome):
        """Bytes de uma planilha de exportacoes/, só com o nome no formato gerado aqui."""
        if not exportar.NOME_VALIDO.match(nome or ""):
            return None
        caminho = os.path.join(self.dados, exportar.PASTA, nome)
        if not os.path.isfile(caminho):
            return None
        with open(caminho, "rb") as f:
            return f.read()

    def _externas(self):
        """Candidaturas registradas por e-mail fora da fila (negativas_estado.json).
        Arquivo ausente ou ilegível -> nenhuma (a tela abre do mesmo jeito)."""
        try:
            with open(self.arquivo_negativas, encoding="utf-8-sig") as f:
                return negativas.externas_da_tela(json.load(f))
        except (OSError, ValueError, AttributeError):
            return []

    def marcar(self, k, status, observacao, motivo=None, aguardando=None):
        self.sincronizar()
        nova = fila.marcar(self.fila, k, status, observacao, self.relogio(), motivo, aguardando)
        self._gravar(nova)

    def adicionar(self, corpo):
        """Vaga por link. Devolve a tela com "adicionada" (chave nova) ou "ja_na_fila" (a vaga
        que já estava lá, sem mudança). Erro -> ValueError/OSError.

        Com "confirmar": true, a vaga é conferida no portal oficial (portais.py) antes de
        entrar: encerrada -> não entra; aberta -> entra como confirmada; sem rota pública
        ou falha -> entra com a pendência e o motivo. Sem "confirmar", nada é aberto."""
        self.sincronizar()
        confirmacao = None
        link = corpo.get("link")
        ja = isinstance(link, str) and any(fila.normalizar_link(e.get("link")) == fila.normalizar_link(link)
                                           for e in self.fila["vagas"].values())
        if corpo.get("confirmar") is True and not ja and isinstance(link, str) \
                and fila._LINK_VALIDO.match(link.strip()):
            if self.abrir_url is None:
                confirmacao = {"estado": portais.FALHOU, "motivo": "confirmação desligada nesta tela"}
            else:
                confirmacao = portais.confirmar(link.strip(), self.abrir_url)
            if confirmacao["estado"] == portais.ENCERRADA:
                raise ValueError(f"a vaga está encerrada no portal oficial ({confirmacao['motivo']}); "
                                 "não foi adicionada")
        nova, k, existia = fila.adicionar_manual(
            self.fila, corpo.get("link"), corpo.get("empresa"), corpo.get("cargo"),
            self.relogio(), self.criterios, corpo.get("localidade"), corpo.get("modalidade"),
            corpo.get("observacao"), confirmacao=confirmacao)
        resposta = self.tela()
        if existia:
            e = self.fila["vagas"][k]
            resposta["ja_na_fila"] = {"chave": k, "cargo": e.get("cargo"), "empresa": e.get("empresa"),
                                      "status": e.get("status"), "vetada": bool(e.get("vetada"))}
            return resposta
        self._gravar(nova)
        resposta = self.tela()
        resposta["adicionada"] = k
        if confirmacao:
            resposta["confirmacao"] = {"estado": confirmacao["estado"], "motivo": confirmacao["motivo"]}
        return resposta

    def atualizar(self):
        """Roda o motor. Devolve None se deu certo, ou a mensagem de erro (nada se perde)."""
        self.sincronizar()
        guardada = {}

        def gravar_fila(r):  # chamado ANTES de salvar a referência de vagas novas
            self.sincronizar()  # a busca demora: outro programa pode ter gravado a fila
            nova = fila.juntar(self.fila, r["finais"], r["avaliacoes"], r["chaves_novas"],
                               r["relatorio"], r["situacao"], r["agora"])
            fila.salvar(self.arquivo_fila, nova)
            guardada["fila"] = nova
            self.descricoes = {fila.chave(v["fonte"], v["id"]): v.get("descricao") or "" for v in r["finais"]}
            self.faixas = {fila.chave(v["fonte"], v["id"]): v["faixa"] for v in r["finais"] if v.get("faixa")}

        try:
            agente_vagas.executar(self.estado, self.csv, self.criterios, self.buscar,
                                  self.fontes, self.relogio(), gravar_extras=gravar_fila)
        except novidades.EstadoInvalido as exc:
            return (f"A referência de vagas novas está ilegível ({exc}). Nada foi alterado. "
                    f"Corrija ou renomeie {self.estado}.")
        except agente_vagas.ExtrasNaoGravados as exc:
            return (f"Não foi possível gravar a fila ({exc}). Suas marcações e a referência de "
                    "vagas novas ficaram como estavam. Tente de novo.")
        except OSError as exc:
            return (f"Não foi possível gravar o CSV ({exc}). Ele está aberto no Excel? Feche e "
                    "tente de novo. Suas marcações e a referência ficaram como estavam.")
        self.fila = guardada["fila"]
        self._versao = self._versao_do_arquivo()
        self.fechar_links_fora_do_ar()
        return None

    def fechar_links_fora_do_ar(self):
        """Depois da busca: confere os links das vagas que sumiram da busca ou foram
        adicionadas por link (verificar_links.py). Só a API oficial encerra; o resto fica
        "A confirmar". Falha ao gravar não desfaz a busca: as vagas ficam como estavam e o
        resumo diz que não foi gravado."""
        if self.abrir_url is None:
            return
        self.sincronizar()
        nova, resultados = verificar_links.verificar(self.fila, self.relogio(), self.abrir_url)
        fechadas = [f"{r['cargo']} · {r['empresa']}" for r in resultados if r["fechada"]]
        aplicadas = [f"{r['cargo']} · {r['empresa']}" for r in resultados
                     if r["disponibilidade"] == portais.DISP_ENCERRADA and not r["fechada"]]
        a_confirmar = sum(r["disponibilidade"] == portais.DISP_A_CONFIRMAR for r in resultados)
        nova = json.loads(json.dumps(nova))
        nova["ultima_busca"]["links"] = {"verificados": len(resultados), "encerradas": fechadas,
                                         "encerradas_aplicadas": aplicadas, "a_confirmar": a_confirmar}
        try:
            self._gravar(nova)
        except OSError:
            self.fila["ultima_busca"]["links"] = {"verificados": len(resultados), "encerradas": [],
                                                   "erro": "não foi possível gravar"}


def criar_handler(app, porta):
    hosts = {f"127.0.0.1:{porta}", f"localhost:{porta}"}

    class Handler(BaseHTTPRequestHandler):
        # O servidor atende um pedido por vez: uma conexão parada não pode prender a tela.
        timeout = ESPERA_CONEXAO

        def log_message(self, *args):  # silencioso: o terminal mostra só o essencial
            pass

        def _ler_corpo(self):
            """O corpo do pedido, lido por inteiro antes de qualquer resposta; None se o
            tamanho declarado for inválido.

            A conexão fecha depois de cada resposta (HTTP/1.0). Fechar com parte do corpo
            ainda por ler faz o Windows cortar a conexão, e o cliente pode perder a resposta,
            até a de um pedido recusado (WinError 10053). Por isso o corpo é lido mesmo
            quando o pedido vai ser recusado. Além de LIMITE_LEITURA, o resto não é lido.
            """
            try:
                tamanho = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None
            if tamanho < 0:
                return None
            partes, restante = [], min(tamanho, LIMITE_LEITURA)
            while restante > 0:
                pedaco = self.rfile.read(min(restante, 65536))
                if not pedaco:
                    break
                partes.append(pedaco)
                restante -= len(pedaco)
            return b"".join(partes)

        def _enviar(self, codigo, corpo, tipo="application/json; charset=utf-8"):
            dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            self.wfile.write(dados)

        def _host_ok(self):
            if self.headers.get("Host") in hosts:
                return True
            self._enviar(403, {"erro": "acesso só pelo endereço local da tela"})
            return False

        def do_GET(self):
            if not self._host_ok():
                return
            if self.path == "/":
                with open(PAGINA, "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            elif self.path == "/api/fila":
                self._enviar(200, app.tela())
            elif self.path.startswith("/api/exportacoes/"):
                nome = self.path[len("/api/exportacoes/"):]
                dados = app.arquivo_exportado(nome)
                if dados is None:
                    self._enviar(404, {"erro": "arquivo não encontrado"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f'attachment; filename="{nome}"')
                self.send_header("Content-Length", str(len(dados)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(dados)
            else:
                self._enviar(404, {"erro": "não encontrado"})

        def do_POST(self):
            dados = self._ler_corpo()  # antes de recusar: ver _ler_corpo
            if not self._host_ok():
                return
            if (self.headers.get(CABECALHO_DA_TELA) != "1"
                    or not (self.headers.get("Content-Type") or "").startswith("application/json")):
                self._enviar(403, {"erro": "pedido recusado: não veio da tela"})
                return
            try:
                if dados is None or len(dados) > LIMITE_CORPO:
                    raise ValueError
                corpo = json.loads(dados or b"{}")
                if not isinstance(corpo, dict):
                    raise ValueError
            except ValueError:
                self._enviar(400, {"erro": "pedido inválido"})
                return
            if self.path == "/api/marcar":
                try:
                    app.marcar(corpo.get("chave"), corpo.get("status"), corpo.get("observacao", ""),
                               corpo.get("motivo"), corpo.get("aguardando"))
                except ValueError as exc:
                    self._enviar(400, {"erro": str(exc)})
                    return
                except OSError as exc:
                    self._enviar(500, {"erro": f"Não foi possível salvar ({exc}). A marcação "
                                               "anterior foi mantida. Tente de novo."})
                    return
                self._enviar(200, app.tela())
            elif self.path == "/api/adicionar":
                try:
                    resposta = app.adicionar(corpo)
                except ValueError as exc:
                    self._enviar(400, {"erro": str(exc)})
                    return
                except OSError as exc:
                    self._enviar(500, {"erro": f"Não foi possível salvar ({exc}). A vaga não foi "
                                               "adicionada. Tente de novo."})
                    return
                self._enviar(200, resposta)
            elif self.path == "/api/exportar":
                try:
                    resposta = app.exportar(corpo.get("tudo"))
                except (OSError, ValueError) as exc:
                    self._enviar(500, {"erro": f"Não foi possível exportar ({exc}). Nada foi "
                                               "marcado como enviado. Tente de novo."})
                    return
                self._enviar(200, resposta)
            elif self.path == "/api/atualizar":
                erro = app.atualizar()
                if erro:
                    self._enviar(500, {"erro": erro})
                else:
                    self._enviar(200, app.tela())
            else:
                self._enviar(404, {"erro": "não encontrado"})

    return Handler


class ServidorExclusivo(HTTPServer):
    """HTTPServer que não divide a porta com outro programa.

    O padrão do Python liga SO_REUSEADDR, que no Windows deixa um segundo servidor usar a
    mesma porta sem erro (e os dois ficam disputando os pedidos). Aqui a porta é exclusiva:
    um segundo clique no atalho recebe erro e só abre o navegador na tela que já existe.
    """
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # só existe no Windows
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def criar_servidor(app, porta=8765):
    """Servidor só em 127.0.0.1. porta=0 escolhe uma livre (testes)."""
    servidor = ServidorExclusivo(("127.0.0.1", porta), None)
    servidor.RequestHandlerClass = criar_handler(app, servidor.server_address[1])
    return servidor


def tela_ja_aberta(url, timeout=2):
    """True se nesse endereço já responde a tela da fila (e não outro programa)."""
    try:
        with urllib.request.urlopen(url + "/api/fila", timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8"))
        return isinstance(dados, dict) and "vagas" in dados and "status" in dados
    except Exception:  # noqa: BLE001 - qualquer falha = não é a nossa tela
        return False


def main(argv=None):
    p = argparse.ArgumentParser(description="Tela local da fila de vagas.")
    p.add_argument("--dados", default=RAIZ,
                   help="pasta da referência, do CSV e da fila (padrão: a pasta do projeto)")
    p.add_argument("--criterios", default=os.path.join(RAIZ, "perfil", "criterios.json"),
                   help="JSON de critérios pessoais (padrão: perfil/criterios.json)")
    p.add_argument("--curriculos", default=os.path.join(RAIZ, "perfil", "curriculos.json"),
                   help="JSON das categorias de currículo (padrão: perfil/curriculos.json)")
    p.add_argument("--porta", type=int, default=8765)
    p.add_argument("--sem-navegador", action="store_true", help="não abrir o navegador")
    args = p.parse_args(argv)

    try:
        criterios = aderencia.carregar_criterios(args.criterios)
    except aderencia.CriteriosInvalidos as exc:
        print(f"[ERRO] critérios inválidos: {exc}\nNada foi alterado.", file=sys.stderr)
        return 4
    try:
        config_curriculos = curriculos.carregar(args.curriculos)
    except curriculos.CurriculosInvalidos as exc:  # não impede a fila de abrir
        print(f"[AVISO] {args.curriculos} inválido ({exc}): a tela abre sem a etiqueta de "
              "currículo.", file=sys.stderr)
        config_curriculos = None
    os.makedirs(args.dados, exist_ok=True)
    try:
        app = App(args.dados, criterios, config_curriculos=config_curriculos, abrir_url=portais.abrir)
    except fila.FilaInvalida as exc:
        print(f"[ERRO] fila ilegível ({exc}). Nada foi alterado. Corrija ou renomeie "
              f"{os.path.join(args.dados, 'fila_status.json')}.", file=sys.stderr)
        return 6
    try:
        servidor = criar_servidor(app, args.porta)
    except OSError as exc:
        url = f"http://127.0.0.1:{args.porta}"
        if tela_ja_aberta(url):  # ex.: dois cliques no atalho com a fila já aberta
            print(f"A tela da fila já está aberta: {url}", file=sys.stderr)
            if not args.sem_navegador:
                webbrowser.open(url)
            return 0
        print(f"[ERRO] não foi possível usar a porta {args.porta} ({exc}). "
              "Outro programa está usando essa porta? Use --porta 8766.", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{servidor.server_address[1]}"
    print(f"Tela da fila: {url}\nDados: {args.dados}\nPara desligar: Ctrl+C", file=sys.stderr)
    if not args.sem_navegador:
        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nTela desligada. Suas marcações estão salvas.", file=sys.stderr)
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())

"""Exporta as candidaturas (Aplicado, Reprovado, Descartado) para uma planilha .xlsx.

Uso:  python exportar.py              # só o que é novo ou mudou desde a última exportação
      python exportar.py --tudo       # tudo de novo (o que já foi enviado sai como "Já enviada")
      python exportar.py --simular    # mostra as contagens sem gravar nada

Entram:
- as vagas da fila com status "Aplicado", "Reprovado" ou "Descartado";
- as candidaturas registradas por e-mail fora da fila (negativas_estado.json).

A data da inscrição é o dia em que a vaga foi marcada "Aplicado" (fila.data_da_inscricao) ou
a data do e-mail de confirmação, para as de fora da fila. A observação livre NÃO é exportada:
só o motivo do descarte e se a reprovação veio por e-mail.

O que já foi enviado fica em exportacoes_estado.json (fora do Git): para cada item, o status
com que ele saiu. Na próxima exportação, entra o que é novo ("Nova") e o que mudou de status
("Mudou: Aplicado → Reprovado"). Nada novo -> nenhum arquivo é criado. O arquivo vai para a
pasta exportacoes/ (fora do Git). Primeiro grava a planilha, depois o estado: se o estado
falhar, a próxima exportação repete os itens (nunca some nenhum).

Só usa a biblioteca padrão do Python: o .xlsx é um zip com XML, montado aqui.
"""

import argparse
import json
import os
import re
import sys
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape

import fila
import negativas

ARQUIVO_ESTADO = "exportacoes_estado.json"
PASTA = "exportacoes"
EXPORTADOS = (fila.APLICADO, fila.REPROVADO, fila.DESCARTADO)
_EXTERNAS = {"aplicada": fila.APLICADO, "reprovada": fila.REPROVADO}
NOVA, JA_ENVIADA = "Nova", "Já enviada"
NOME_VALIDO = re.compile(r"^candidaturas_\d{4}-\d{2}-\d{2}_\d{4}(?:_\d+)?\.xlsx$")

COLUNAS = [  # (título, chave, largura)
    ("Novidade", "novidade", 26), ("Empresa", "empresa", 20), ("Cargo", "cargo", 46),
    ("Status", "status", 12), ("Data da inscrição", "inscricao", 16),
    ("Data da reprovação", "reprovacao", 17), ("Data do descarte", "descarte", 15),
    ("Motivo (reprovação ou descarte)", "motivo", 34), ("Local", "local", 24),
    ("Modalidade", "modalidade", 12), ("Link da vaga", "link", 50), ("Origem", "origem", 26),
    ("Identificador", "id", 30)]
_DATAS = {"inscricao", "reprovacao", "descarte"}


def _dia(iso):
    """Data local (date) de um ISO com fuso; None se vazio ou ilegível."""
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (dt.astimezone() if dt.tzinfo else dt).date()


def _motivo_reprovacao(observacao):
    return "Negativa recebida por e-mail" if "Negativa por e-mail" in (observacao or "") else ""


def itens(fila_atual, estado_negativas):
    """Todas as candidaturas exportáveis, já como linhas (sem a coluna "novidade")."""
    saida = []
    for k, v in fila_atual["vagas"].items():
        status = v.get("status")
        if status not in EXPORTADOS:
            continue
        marcado = _dia(v.get("marcado_em"))
        local = v.get("localidade") or ""
        if isinstance(local, list):
            local = "; ".join(local)
        saida.append({
            "id": k, "empresa": v.get("empresa") or "", "cargo": v.get("cargo") or "",
            "status": status, "inscricao": _dia(fila.data_da_inscricao(v)),
            "reprovacao": marcado if status == fila.REPROVADO else None,
            "descarte": marcado if status == fila.DESCARTADO else None,
            "motivo": (v.get("motivo_descarte") or "Sem motivo informado") if status == fila.DESCARTADO
                      else _motivo_reprovacao(v.get("observacao")) if status == fila.REPROVADO else "",
            "local": local, "modalidade": v.get("modalidade") or "", "link": v.get("link") or "",
            "origem": "Fila de vagas"})
    for k, e in ((estado_negativas or {}).get("candidaturas_externas") or {}).items():
        status = _EXTERNAS.get(e.get("status"))
        if not status:
            continue
        saida.append({
            "id": "email:" + k, "empresa": e.get("empresa") or "", "cargo": e.get("cargo") or "",
            "status": status, "inscricao": _dia(e.get("aplicada_em")),
            "reprovacao": _dia(e.get("data")) if status == fila.REPROVADO else None, "descarte": None,
            "motivo": "Negativa recebida por e-mail" if status == fila.REPROVADO else "",
            "local": "", "modalidade": "", "link": "",
            "origem": "Registrada por e-mail" + (f" (ID {e['id']})" if e.get("id") else "")})
    ordem = {s: i for i, s in enumerate(EXPORTADOS)}
    saida.sort(key=lambda r: (ordem[r["status"]], -(r["inscricao"] or r["descarte"] or date.min).toordinal(),
                              r["empresa"].lower(), r["cargo"].lower()))
    return saida


def selecionar(linhas, estado, tudo=False):
    """Marca a novidade de cada linha e devolve só as que vão no arquivo."""
    enviadas = (estado or {}).get("enviadas", {})
    saida = []
    for r in linhas:
        antes = enviadas.get(r["id"], {}).get("status")
        if antes is None:
            novidade = NOVA
        elif antes != r["status"]:
            novidade = f"Mudou: {antes} → {r['status']}"
        elif tudo:
            novidade = JA_ENVIADA
        else:
            continue
        saida.append(dict(r, novidade=novidade))
    return saida


def contar(selecionadas):
    novas = sum(r["novidade"] == NOVA for r in selecionadas)
    ja = sum(r["novidade"] == JA_ENVIADA for r in selecionadas)
    return {"novas": novas, "mudaram": len(selecionadas) - novas - ja, "ja_enviadas": ja,
            "total": len(selecionadas)}


def previa(fila_atual, estado_negativas, estado):
    """Para a tela: quanto sairia numa exportação de novidades, e a última exportação."""
    c = contar(selecionar(itens(fila_atual, estado_negativas), estado))
    historico = (estado or {}).get("historico") or []
    return dict(c, ultima=historico[-1]["em"] if historico else None)


# ---------- planilha .xlsx (Office Open XML mínimo) ----------

_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _col(i):
    letras = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        letras = chr(65 + r) + letras
    return letras


def _celula(ref, valor, estilo=0):
    if isinstance(valor, date):
        return f'<c r="{ref}" s="1"><v>{(valor - date(1899, 12, 30)).days}</v></c>'
    if valor in (None, ""):
        return f'<c r="{ref}" s="{estilo}"/>' if estilo else ""
    texto = escape(_CONTROLE.sub("", str(valor)))
    return f'<c r="{ref}" t="inlineStr" s="{estilo}"><is><t xml:space="preserve">{texto}</t></is></c>'


def _planilha(cabecalho, linhas, larguras, filtro=True):
    xs = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
          '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
          'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>', "<cols>"]
    xs += [f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(larguras)]
    xs.append("</cols><sheetData>")
    for n, linha in enumerate([cabecalho] + linhas, start=1):
        estilo = 2 if n == 1 else 0
        xs.append(f'<row r="{n}">' + "".join(_celula(f"{_col(i)}{n}", v, estilo)
                                              for i, v in enumerate(linha)) + "</row>")
    xs.append("</sheetData>")
    if filtro and linhas:
        xs.append(f'<autoFilter ref="A1:{_col(len(cabecalho) - 1)}{len(linhas) + 1}"/>')
    xs.append("</worksheet>")
    return "".join(xs)


_ESTILOS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FF2F3B4C"/><bgColor indexed="64"/>'
            '</patternFill></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
            '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
            '</cellXfs></styleSheet>')


def gravar_xlsx(caminho, selecionadas, agora, tudo):
    c = contar(selecionadas)
    dados = [[r[chave] for _, chave, _ in COLUNAS] for r in selecionadas]
    resumo = [["Exportado em", _dia(agora)],
              ["Tipo", "Tudo (inclui o que já foi enviado)" if tudo else "Só o que é novo ou mudou de status"],
              ["Novas", c["novas"]], ["Mudaram de status", c["mudaram"]],
              ["Já enviadas antes", c["ja_enviadas"]], ["Total de linhas", c["total"]], ["", ""],
              ["Coluna Novidade", "Nova = nunca enviada; Mudou = status diferente do último envio"],
              ["Data da inscrição", "Dia em que a vaga foi marcada como Aplicado (ou data do e-mail "
                                    "de confirmação, nas registradas por e-mail)"],
              ["Identificador", "Fixo para cada candidatura: use para juntar com exportações anteriores"]]
    arquivos = {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '</Types>',
        "_rels/.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>',
        "xl/workbook.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Candidaturas" sheetId="1" r:id="rId1"/>'
            '<sheet name="Resumo" sheetId="2" r:id="rId2"/></sheets>'
            + ('<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
               f"Candidaturas!$A$1:${_col(len(COLUNAS) - 1)}${len(dados) + 1}</definedName></definedNames>"
               if dados else "") + '</workbook>',
        "xl/_rels/workbook.xml.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '</Relationships>',
        "xl/styles.xml": _ESTILOS,
        "xl/worksheets/sheet1.xml": _planilha([t for t, _, _ in COLUNAS], dados, [w for _, _, w in COLUNAS]),
        "xl/worksheets/sheet2.xml": _planilha(["Item", "Valor"], resumo, [22, 90], filtro=False),
    }
    tmp = caminho + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for nome, conteudo in arquivos.items():
                z.writestr(nome, conteudo)
        os.replace(tmp, caminho)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


# ---------- exportação com estado ----------

def _ler_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8-sig") as f:
        return json.load(f)


def carregar_estado(dados):
    estado = _ler_json(os.path.join(dados, ARQUIVO_ESTADO), {"versao": 1, "enviadas": {}, "historico": []})
    if not isinstance(estado, dict) or not isinstance(estado.get("enviadas"), dict) \
            or not isinstance(estado.get("historico"), list):
        raise ValueError(f"{ARQUIVO_ESTADO} com formato inesperado")
    return estado


def carregar_externas(dados):
    try:
        return _ler_json(os.path.join(dados, negativas.ARQUIVO_ESTADO), {})
    except (OSError, ValueError):
        return {}


def _nome_livre(pasta, agora):
    dt = datetime.fromisoformat(agora.replace("Z", "+00:00"))
    base = f"candidaturas_{dt:%Y-%m-%d_%H%M}"
    nome, n = base + ".xlsx", 1
    while os.path.exists(os.path.join(pasta, nome)):
        n += 1
        nome = f"{base}_{n}.xlsx"
    return nome


def exportar(dados, fila_atual, agora, tudo=False, simular=False):
    """Grava a planilha e o estado. Devolve {arquivo (nome ou None), caminho, contagens}.
    Nada novo -> arquivo None e nada é gravado."""
    estado = carregar_estado(dados)
    selecionadas = selecionar(itens(fila_atual, carregar_externas(dados)), estado, tudo)
    c = contar(selecionadas)
    if simular or not selecionadas:
        return {"arquivo": None, "caminho": None, **c}
    pasta = os.path.join(dados, PASTA)
    os.makedirs(pasta, exist_ok=True)
    nome = _nome_livre(pasta, agora)
    caminho = os.path.join(pasta, nome)
    gravar_xlsx(caminho, selecionadas, agora, tudo)  # primeiro a planilha
    novo = json.loads(json.dumps(estado))
    for r in selecionadas:
        novo["enviadas"][r["id"]] = {"status": r["status"], "em": agora}
    novo["historico"].append({"em": agora, "arquivo": nome, "tudo": tudo, **c})
    fila.salvar(os.path.join(dados, ARQUIVO_ESTADO), novo)
    return {"arquivo": nome, "caminho": caminho, **c}


def main(argv=None, relogio=None):
    import agente_vagas
    p = argparse.ArgumentParser(description="Exporta Aplicado, Reprovado e Descartado para .xlsx.")
    p.add_argument("--dados", default=os.path.dirname(os.path.abspath(__file__)))
    p.add_argument("--tudo", action="store_true", help="inclui o que já foi enviado")
    p.add_argument("--simular", action="store_true", help="só mostra as contagens")
    args = p.parse_args(argv)
    try:
        atual = fila.carregar(os.path.join(args.dados, "fila_status.json"))
        if atual is None:
            raise ValueError("fila_status.json não existe")
        r = exportar(args.dados, atual, (relogio or agente_vagas.agora_iso)(), args.tudo, args.simular)
    except (OSError, ValueError, fila.FilaInvalida) as exc:
        print(f"[ERRO] {exc}. Nada foi exportado.", file=sys.stderr)
        return 2
    resumo = f"{r['novas']} nova(s), {r['mudaram']} com status novo, {r['ja_enviadas']} já enviada(s)"
    if args.simular:
        print(f"[SIMULAÇÃO] sairiam {r['total']} linha(s): {resumo}")
    elif r["arquivo"]:
        print(f"Exportado: {r['caminho']} ({r['total']} linha(s): {resumo})")
    else:
        print("Nada novo desde a última exportação; nenhum arquivo foi criado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

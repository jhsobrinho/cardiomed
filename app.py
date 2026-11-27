"""Dashboard de pendências — Cardiomed (Telefonia e WhatsApp)."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from database import (
    DOC_DATE,
    MEDIA_DIR,
    SITUACOES,
    add_historico,
    add_midia,
    add_nota,
    delete_midia,
    get_pendencia,
    init_db,
    list_historico,
    list_midias,
    list_notas,
    list_pendencias,
    update_pendencia,
)

st.set_page_config(
    page_title="Pendências — Cardiomed",
    page_icon=":material/checklist:",
    layout="wide",
)

init_db()


def parse_date(value) -> date | None:
    if value is None or pd.isna(value):
        return None
    s = str(value).strip()
    if not s:
        return None
    return date.fromisoformat(s[:10])


def fmt_date(value: str | None, doc_flag: bool = False) -> str:
    d = parse_date(value)
    if not d:
        return "—"
    suffix = " *" if doc_flag else ""
    return d.strftime("%d/%m/%Y") + suffix


def is_overdue(p: dict) -> bool:
    prazo = parse_date(p["prazo"])
    return (
        prazo is not None
        and prazo < date.today()
        and p["situacao"] not in ("Resolvido", "Cancelado")
    )


def save_media(pid: int, uploaded, prefix: str) -> str:
    suffix = Path(uploaded.name).suffix.lower()
    stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    path = MEDIA_DIR / f"{prefix}_{pid}_{stamp}{suffix}"
    path.write_bytes(uploaded.getbuffer())
    return path.name


@st.dialog("Editar pendência", width="large")
def edit_dialog(pid: int) -> None:
    p = get_pendencia(pid)
    if not p:
        st.error("Pendência não encontrada.")
        return

    st.markdown(f"**{p['categoria']} — {p['titulo']}**")

    with st.form(f"form_edit_{pid}"):
        col1, col2 = st.columns(2)
        with col1:
            responsavel = st.text_input(
                "Responsável pela resolução", value=p["responsavel"]
            )
            protocolo = st.text_input("Número do protocolo", value=p["protocolo"])
            data_abertura = st.date_input(
                "Data de abertura do chamado",
                value=parse_date(p["data_abertura"]),
                format="DD/MM/YYYY",
            )
            data_doc = st.checkbox(
                "Data de abertura = data do documento (*)",
                value=bool(p["data_abertura_documento"]),
            )
        with col2:
            situacao = st.selectbox(
                "Situação atual",
                SITUACOES,
                index=SITUACOES.index(p["situacao"])
                if p["situacao"] in SITUACOES
                else 0,
            )
            prazo = st.date_input(
                "Prazo previsto para resolução",
                value=parse_date(p["prazo"]),
                format="DD/MM/YYYY",
            )
            data_resolucao = st.date_input(
                "Data da resolução",
                value=parse_date(p["data_resolucao"]),
                format="DD/MM/YYYY",
            )
            confirmado = st.checkbox(
                "Funcionamento confirmado", value=bool(p["confirmado"])
            )

        col_a, col_b = st.columns([1, 3])
        with col_a:
            autor = st.text_input(
                "Seu nome", value=st.session_state.get("autor", "")
            )
        with col_b:
            nova_nota = st.text_area(
                "Nova anotação",
                placeholder="Descreva a atualização — será registrada com seu "
                "nome, IP, data e hora.",
            )
        video = st.file_uploader(
            "Vídeo de demonstração da solução",
            type=["mp4", "mov", "webm", "mkv", "avi"],
        )
        imagens = st.file_uploader(
            "Imagens (prints, evidências)",
            type=["png", "jpg", "jpeg", "webp", "gif"],
            accept_multiple_files=True,
        )

        if st.form_submit_button("Salvar", type="primary"):
            nota_txt = nova_nota.strip()
            autor_txt = autor.strip()
            st.session_state["autor"] = autor_txt
            ip = st.context.ip_address or ""

            if nota_txt and not autor_txt:
                st.warning("Informe seu nome para registrar a anotação.")
                st.stop()

            if video is not None:
                add_midia(pid, "video", save_media(pid, video, "video"))
            for img in imagens or []:
                add_midia(pid, "imagem", save_media(pid, img, "img"))

            update_pendencia(
                pid,
                {
                    "responsavel": responsavel.strip(),
                    "protocolo": protocolo.strip(),
                    "data_abertura": data_abertura.isoformat()
                    if data_abertura
                    else None,
                    "data_abertura_documento": int(data_doc),
                    "prazo": prazo.isoformat() if prazo else None,
                    "situacao": situacao,
                    "data_resolucao": data_resolucao.isoformat()
                    if data_resolucao
                    else None,
                    "confirmado": int(confirmado),
                },
            )
            if nota_txt:
                add_nota(pid, autor_txt, nota_txt, ip)
            if situacao != p["situacao"]:
                obs = f"{autor_txt}: {nota_txt}" if nota_txt else autor_txt
                add_historico(pid, situacao, obs)
            st.rerun()


# ---------- Carregamento ----------

pendencias = list_pendencias()
df = pd.DataFrame(pendencias)

# ---------- Cabeçalho ----------

st.title(":material/checklist: Pendências — Cardiomed")
st.caption(
    f"Telefonia e WhatsApp · Documento atualizado em "
    f"{DOC_DATE.strftime('%d/%m/%Y')} · "
    r"(\*) datas marcadas correspondem à data do documento"
)

# ---------- Filtros ----------

with st.sidebar:
    st.header("Filtros")
    cat_sel = st.multiselect(
        "Categoria", sorted(df["categoria"].unique()), default=[]
    )
    sit_sel = st.multiselect("Situação", SITUACOES, default=[])
    so_pendentes = st.toggle("Ocultar resolvidas/canceladas", value=False)

view = df.copy()
if cat_sel:
    view = view[view["categoria"].isin(cat_sel)]
if sit_sel:
    view = view[view["situacao"].isin(sit_sel)]
if so_pendentes:
    view = view[~view["situacao"].isin(["Resolvido", "Cancelado"])]

# ---------- KPIs ----------

total = len(view)
resolvidas = int((view["situacao"] == "Resolvido").sum())
em_aberto = int((~view["situacao"].isin(["Resolvido", "Cancelado"])).sum())
vencidas = int(view.apply(is_overdue, axis=1).sum())

with st.container(horizontal=True):
    st.metric("Total de pendências", total, border=True)
    st.metric("Em aberto", em_aberto, border=True)
    st.metric("Resolvidas", resolvidas, border=True)
    st.metric("Prazo vencido", vencidas, border=True)

# ---------- Tabela resumo ----------

with st.container(border=True):
    st.subheader("Visão geral")
    resumo = pd.DataFrame(
        {
            "ID": view["id"],
            "Categoria": view["categoria"],
            "Pendência": view["titulo"],
            "Responsável": view["responsavel"].replace("", "—"),
            "Abertura": view.apply(
                lambda r: fmt_date(r["data_abertura"], r["data_abertura_documento"]),
                axis=1,
            ),
            "Protocolo": view["protocolo"].replace("", "—"),
            "Prazo": view["prazo"].apply(fmt_date),
            "Situação": view["situacao"],
            "Resolução": view["data_resolucao"].apply(fmt_date),
            "Confirmado": view["confirmado"].map({0: "Não", 1: "Sim"}),
        }
    )
    def _verde_resolvido(row):
        cor = (
            "background-color: rgba(46, 160, 67, 0.12)"
            if row["Situação"] == "Resolvido"
            else ""
        )
        return [cor] * len(row)

    st.dataframe(
        resumo.style.apply(_verde_resolvido, axis=1),
        hide_index=True,
        alt="Tabela resumo das pendências",
    )

st.caption(
    r"\* Data de abertura correspondente à data do documento "
    f"({DOC_DATE.strftime('%d/%m/%Y')}), não a um chamado formal."
)

# ---------- Detalhes por categoria ----------

for categoria in ["Telefonia", "WhatsApp"]:
    grupo = view[view["categoria"] == categoria]
    if grupo.empty:
        continue

    st.subheader(f"{categoria} ({len(grupo)})")

    for _, row in grupo.iterrows():
        p = row.to_dict()
        overdue = is_overdue(p)
        badge = " :red[— prazo vencido]" if overdue else ""
        sit_txt = (
            f":green[{p['situacao']}]"
            if p["situacao"] == "Resolvido"
            else p["situacao"]
        )

        with st.expander(
            f"#{p['id']} · {p['titulo']} — {sit_txt}{badge}"
        ):
            st.markdown(p["descricao"])

            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown(
                    f"**Responsável:** {p['responsavel'] or '—'}  \n"
                    f"**Abertura:** "
                    f"{fmt_date(p['data_abertura'], p['data_abertura_documento'])}  \n"
                    f"**Protocolo:** {p['protocolo'] or '—'}"
                )
            with col2:
                st.markdown(
                    f"**Prazo:** {fmt_date(p['prazo'])}  \n"
                    f"**Situação:** {p['situacao']}  \n"
                    f"**Resolução:** {fmt_date(p['data_resolucao'])}"
                )
            with col3:
                confirm_txt = (
                    "Sim" if p["confirmado"] else "Não"
                )
                st.markdown(
                    f"**Funcionamento confirmado:** {confirm_txt}  \n"
                    f"**Última atualização:** {p['updated_at'][:16]}"
                )

            notas = list_notas(p["id"])
            if notas:
                st.markdown("**Anotações**")
                st.table(
                    pd.DataFrame(notas)[["data", "autor", "ip", "texto"]]
                    .rename(
                        columns={
                            "data": "Data/hora",
                            "autor": "Autor",
                            "ip": "IP",
                            "texto": "Anotação",
                        }
                    )
                    .style.hide(axis="index")
                )

            midias = list_midias(p["id"])
            imgs = [m for m in midias if m["tipo"] == "imagem"]
            vids = [m for m in midias if m["tipo"] == "video"]

            if imgs:
                st.markdown("**Imagens**")
                cols = st.columns(min(len(imgs), 3))
                for i, m in enumerate(imgs):
                    with cols[i % len(cols)]:
                        img_file = MEDIA_DIR / m["path"]
                        if img_file.exists():
                            st.image(
                                str(img_file),
                                alt=f"Imagem da pendência {p['id']}",
                            )
                        if st.button(
                            "Remover imagem", icon=":material/delete:",
                            key=f"del_midia_{m['id']}",
                        ):
                            delete_midia(m["id"])
                            st.rerun()

            for m in vids:
                vid_file = MEDIA_DIR / m["path"]
                if vid_file.exists():
                    st.markdown("**Vídeo**")
                    st.video(str(vid_file))
                    if st.button(
                        "Remover vídeo", icon=":material/delete:",
                        key=f"del_midia_{m['id']}",
                    ):
                        delete_midia(m["id"])
                        st.rerun()

            historico = list_historico(p["id"])
            if historico:
                st.markdown("**Histórico de situação**")
                st.table(
                    pd.DataFrame(historico)[["data", "situacao", "observacao"]]
                    .rename(
                        columns={
                            "data": "Data/hora",
                            "situacao": "Situação",
                            "observacao": "Observação",
                        }
                    )
                    .style.hide(axis="index")
                )

            if st.button(
                "Editar", key=f"edit_{p['id']}", icon=":material/edit:"
            ):
                edit_dialog(p["id"])

# ---------- Nova pendência ----------

with st.sidebar:
    st.divider()
    with st.form("form_nova"):
        st.markdown("**Nova pendência**")
        nova_cat = st.selectbox("Categoria", ["Telefonia", "WhatsApp"])
        novo_titulo = st.text_input("Título")
        nova_desc = st.text_area("Descrição")
        if st.form_submit_button("Adicionar"):
            if novo_titulo.strip():
                from database import get_conn

                with get_conn() as conn:
                    conn.execute(
                        """
                        INSERT INTO pendencias
                            (categoria, titulo, descricao, data_abertura, situacao)
                        VALUES (?, ?, ?, ?, 'Aberto')
                        """,
                        (
                            nova_cat,
                            novo_titulo.strip(),
                            nova_desc.strip(),
                            date.today().isoformat(),
                        ),
                    )
                st.rerun()
            else:
                st.warning("Informe um título.")

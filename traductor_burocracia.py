import os
from datetime import date, timedelta
from typing import Literal, Optional

import streamlit as st
from pydantic import BaseModel, Field
from pypdf import PdfReader
from langchain_openai import ChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import AIMessage, HumanMessage


# Configuración de la página
st.set_page_config(page_title="Traductor de burocracia", page_icon="📩", layout="wide")


# Esquema Pydantic para la salida estructurada (RF3 y apartado 4.2)
class FichaNotificacion(BaseModel):
    organismo: str = Field(description="Organismo o Administración que envía la notificación.")
    tipo_tramite: str = Field(description="Tipo de trámite: multa, requerimiento, liquidación, resolución, etc.")
    resumen: str = Field(description="Resumen en una sola frase clara de qué ha pasado.")
    referencia: Optional[str] = Field(
        default=None,
        description="Número de expediente o referencia del documento. Vacío si no aparece."
    )
    fecha_notificacion: Optional[str] = Field(
        default=None,
        description="Fecha de notificación en formato AAAA-MM-DD. Vacío si no aparece."
    )
    importe: Optional[float] = Field(
        default=None,
        description="Importe total a pagar en euros. Dejar vacío (null) si no hay que pagar nada, aunque se mencionen cifras informativas, deducciones o donativos."
    )
    importe_reducido: Optional[float] = Field(
        default=None,
        description="Importe con descuento por pronto pago en euros, si existe. Vacío si no aplica."
    )
    plazo_dias: Optional[int] = Field(
        default=None,
        description="Número de días del plazo principal de pago o respuesta. Dejar vacío si el plazo se da como una fecha fija y no en días. No usar el plazo de recurso si existe un plazo principal."
    )
    tipo_dias: Optional[Literal["naturales", "hábiles"]] = Field(
        default=None,
        description="Indica si plazo_dias son días naturales o hábiles. Vacío si no aplica."
    )
    fecha_limite_explicita: Optional[str] = Field(
        default=None,
        description="Fecha límite exacta en formato AAAA-MM-DD si el documento indica una fecha concreta para pagar o responder (por ejemplo, 'hasta el 21/12/2026'). Vacío si solo da un número de días."
    )
    accion_requerida: str = Field(description="Qué tiene que hacer el destinatario.")
    consecuencias: str = Field(description="Qué ocurre si el destinatario no hace nada.")
    opciones: list[str] = Field(description="Lista de opciones que ofrece el documento al destinatario.")
    urgencia: Literal["alta", "media", "baja"] = Field(
        description="Nivel de urgencia: 'alta' si hay plazo corto en días o riesgo de sanción/pérdida de descuento; 'media' o 'baja' si el plazo es más amplio."
    )


# Modelos disponibles según proveedor
MODELOS = {
    "Google Gemini": ["gemini-3.8-flash", "gemini-3.5-flash-lite"],
    "OpenAI": ["gpt-4o-mini", "gpt-4o"],
}


def crear_modelo(proveedor, nombre_modelo, temperatura):
    if proveedor == "OpenAI":
        if not os.getenv("OPENAI_API_KEY"):
            raise ValueError("Falta la variable de entorno OPENAI_API_KEY.")
        return ChatOpenAI(model=nombre_modelo, temperature=temperatura)

    if not os.getenv("GOOGLE_API_KEY"):
        raise ValueError("Falta la variable de entorno GOOGLE_API_KEY.")
    return ChatGoogleGenerativeAI(model=nombre_modelo, temperature=temperatura)


def leer_archivo(archivo):
    if archivo.name.lower().endswith(".pdf"):
        lector = PdfReader(archivo)
        return "\n".join(pagina.extract_text() or "" for pagina in lector.pages)
    return archivo.getvalue().decode("utf-8")


def calcular_fecha_limite(ficha):
    if ficha.fecha_limite_explicita:
        try:
            return date.fromisoformat(ficha.fecha_limite_explicita)
        except ValueError:
            pass

    if ficha.fecha_notificacion and ficha.plazo_dias:
        try:
            inicio = date.fromisoformat(ficha.fecha_notificacion)
        except ValueError:
            return None

        if ficha.tipo_dias == "hábiles":
            fecha = inicio
            dias_sumados = 0
            while dias_sumados < ficha.plazo_dias:
                fecha += timedelta(days=1)
                if fecha.weekday() < 5:
                    dias_sumados += 1
            return fecha

        return inicio + timedelta(days=ficha.plazo_dias)

    return None


def formatear_euros(cantidad):
    return f"{cantidad:.2f} €".replace(".", ",")


# Plantillas de prompts
prompt_extraccion = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres un especialista en trámites administrativos españoles. "
        "Extrae los datos clave de la notificación que te entrega el usuario. "
        "No inventes ningún dato: si un campo no aparece en el texto, déjalo vacío (null). "
        "Pon importe solo si el destinatario tiene que pagar una cantidad; si solo le piden documentación, "
        "importe e importe_reducido deben quedar vacíos aunque se mencionen cifras de deducciones o importes informativos. "
        "Si el documento fija una fecha concreta límite de pago, rellena fecha_limite_explicita y deja plazo_dias vacío."
    ),
    ("human", "Notificación administrativa:\n\n{documento}"),
])

prompt_explicacion = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres un asesor que traduce notificaciones de la Administración española a lenguaje claro. "
        "Adapta el tono y la profundidad al nivel solicitado por el usuario:\n"
        "- Sencillo: muy fácil de entender, sin tecnicismos, frases cortas y pasos concretos.\n"
        "- Normal: lenguaje claro y directo, explicando qué pasa, plazos, importes y opciones.\n"
        "- Detallado: explicación completa que incluye el significado de los términos jurídicos, "
        "artículos citados, plazos exactos y consecuencias legales.\n\n"
        "No inventes datos que no estén en el documento."
    ),
    (
        "human",
        "Nivel de explicación: {nivel}\n\n"
        "Ficha extraída:\n{ficha}\n\n"
        "Documento original:\n{documento}\n\n"
        "Explica esta notificación al destinatario."
    ),
])

prompt_chat = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres un asistente que responde dudas sobre la siguiente notificación administrativa. "
        "Responde de forma clara y directa usando EXCLUSIVAMENTE la información del documento y su ficha. "
        "Si la pregunta no tiene relación con la notificación o el dato no aparece en el documento, "
        "indícalo claramente sin inventar nada y reconduce la conversación al documento.\n\n"
        "Ficha de la notificación:\n{ficha}\n\n"
        "Documento original:\n{documento}"
    ),
    MessagesPlaceholder("historial"),
    ("human", "{pregunta}"),
])

prompt_borrador = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres un redactor experto en escritos administrativos formales en España. "
        "Redacta un borrador listo para revisar con la estructura clásica: encabezado dirigido al organismo, "
        "datos del interesado, referencia del expediente, apartado EXPONE, apartado SOLICITA, lugar, fecha y firma. "
        "Cita siempre la referencia del expediente si existe. "
        "Si algún dato personal o detalle no ha sido proporcionado, deja un hueco claro entre corchetes "
        "(por ejemplo: [NOMBRE COMPLETO], [DNI], [DOMICILIO], [LOCALIDAD])."
    ),
    (
        "human",
        "Tipo de escrito: {tipo_escrito}\n"
        "Nombre completo: {nombre}\n"
        "DNI / NIF: {dni}\n"
        "Domicilio: {domicilio}\n"
        "Motivos o detalles: {motivos}\n\n"
        "Ficha de la notificación:\n{ficha}\n\n"
        "Documento original:\n{documento}"
    ),
])


# Inicializar estado de sesión
estado_inicial = {
    "documento": None,
    "ficha": None,
    "explicacion": None,
    "nivel_explicacion": None,
    "mensajes": [],
    "borrador": None,
}
for clave, valor in estado_inicial.items():
    if clave not in st.session_state:
        st.session_state[clave] = valor


# Barra lateral de configuración (RF1 y RF9)
with st.sidebar:
    st.header("Configuración")
    proveedor = st.radio("Proveedor", list(MODELOS.keys()))
    modelo = st.selectbox("Modelo", MODELOS[proveedor])
    temperatura = st.slider("Temperatura (explicación y borrador)", 0.0, 1.0, 0.4, 0.1)
    nivel = st.selectbox("Nivel de explicación", ["Sencillo", "Normal", "Detallado"], index=1)
    st.caption("La extracción usa siempre temperatura 0.")

    st.divider()
    if st.button("🔄 Analizar otra notificación", use_container_width=True):
        for clave, valor in estado_inicial.items():
            st.session_state[clave] = [] if clave == "mensajes" else valor
        st.rerun()


# Cabecera y aviso de uso responsable
st.title("📩 Traductor de burocracia")
st.markdown("Sube una notificación de la Administración y te explico qué dice, qué plazo tienes y qué puedes hacer.")
st.caption("⚠️ Herramienta orientativa: no sustituye el asesoramiento de un profesional ni tiene validez jurídica.")


# Pantalla 1: Entrada del documento (RF2 y RF3)
if st.session_state.ficha is None:
    archivo = st.file_uploader("Sube una notificación (.txt, .md o .pdf)", type=["txt", "md", "pdf"])
    texto_pegado = st.text_area("O pega aquí el texto de la notificación", height=220)

    if st.button("Analizar notificación", type="primary"):
        texto = ""
        if archivo is not None:
            try:
                texto = leer_archivo(archivo)
            except Exception as e:
                st.error(f"No se pudo leer el archivo: {e}")
                st.info("Asegúrate de que el archivo sea un .txt/.md en UTF-8 o un PDF con texto seleccionable.")
                st.stop()
        else:
            texto = texto_pegado

        if not texto.strip():
            st.warning("Sube un archivo o pega el texto de una notificación antes de pulsar Analizar.")
            st.stop()

        try:
            with st.spinner("Analizando notificación..."):
                llm_extraccion = crear_modelo(proveedor, modelo, 0.0)
                cadena_extraccion = prompt_extraccion | llm_extraccion.with_structured_output(FichaNotificacion)
                ficha_obtenida = cadena_extraccion.invoke({"documento": texto})

            st.session_state.documento = texto
            st.session_state.ficha = ficha_obtenida
            st.session_state.explicacion = None
            st.session_state.nivel_explicacion = None
            st.session_state.mensajes = []
            st.session_state.borrador = None
            st.rerun()
        except Exception as e:
            st.error(f"Error al analizar la notificación: {e}")
            st.info(f"Comprueba que tu API Key de {proveedor} esté configurada, sea válida y tenga saldo disponible.")

    st.stop()


# Pantalla 2: Resultados en cuatro pestañas
ficha = st.session_state.ficha
ficha_json = ficha.model_dump_json(indent=2)

tab_ficha, tab_explicacion, tab_preguntas, tab_borrador = st.tabs([
    "📄 Ficha",
    "💬 Explicación",
    "❓ Preguntas",
    "✍️ Borrador de respuesta",
])


# Pestaña 1: Ficha visual (RF4 + M3)
with tab_ficha:
    st.subheader(f"{ficha.tipo_tramite} · {ficha.organismo}")
    st.write(ficha.resumen)

    if ficha.urgencia == "alta":
        st.error("🚨 Urgente: actúa cuanto antes.")
    elif ficha.urgencia == "media":
        st.warning("⚠️ Urgencia media: revisa bien el plazo y decide cómo actuar.")
    else:
        st.success("✅ Urgencia baja: tienes margen, pero conviene no dejarlo pasar.")

    col1, col2, col3 = st.columns(3)

    with col1:
        if ficha.importe is not None:
            delta_importe = (
                f"{formatear_euros(ficha.importe_reducido)} con pronto pago"
                if ficha.importe_reducido is not None
                else None
            )
            st.metric("Importe", formatear_euros(ficha.importe), delta=delta_importe, delta_color="off")
        else:
            st.metric("Importe", "Sin importe")

    with col2:
        if ficha.plazo_dias is not None:
            tipo = f" {ficha.tipo_dias}" if ficha.tipo_dias else ""
            st.metric("Plazo", f"{ficha.plazo_dias} días{tipo}")
        elif ficha.fecha_limite_explicita:
            st.metric("Plazo", "Fecha fija")
        else:
            st.metric("Plazo", "No especificado")

    with col3:
        fecha_limite = calcular_fecha_limite(ficha)
        if fecha_limite is not None:
            dias_restantes = (fecha_limite - date.today()).days
            if dias_restantes > 0:
                delta_fecha = f"{dias_restantes} días restantes"
            elif dias_restantes == 0:
                delta_fecha = "Vence hoy"
            else:
                delta_fecha = f"-{abs(dias_restantes)} días (vencido)"
            st.metric("Fecha límite (aprox.)", fecha_limite.strftime("%d/%m/%Y"), delta=delta_fecha)
        else:
            st.metric("Fecha límite (aprox.)", "No calculable")

    st.markdown(f"**Referencia:** {ficha.referencia or 'No indicada'}")
    st.markdown(f"**Fecha de notificación:** {ficha.fecha_notificacion or 'No indicada'}")
    st.markdown(f"**Qué tienes que hacer:** {ficha.accion_requerida}")
    st.markdown(f"**Si no haces nada:** {ficha.consecuencias}")

    if ficha.opciones:
        st.markdown("**Opciones disponibles:**")
        for opcion in ficha.opciones:
            st.markdown(f"- {opcion}")

    with st.expander("Ver documento original"):
        st.text(st.session_state.documento)


# Pestaña 2: Explicación en lenguaje llano (RF5)
with tab_explicacion:
    if st.session_state.explicacion is None or st.session_state.nivel_explicacion != nivel:
        try:
            llm_explicacion = crear_modelo(proveedor, modelo, temperatura)
            cadena_explicacion = prompt_explicacion | llm_explicacion

            texto_explicacion = ""
            placeholder = st.empty()
            for chunk in cadena_explicacion.stream({
                "nivel": nivel,
                "ficha": ficha_json,
                "documento": st.session_state.documento,
            }):
                if chunk.content:
                    texto_explicacion += chunk.content
                    placeholder.markdown(texto_explicacion + "▌")
            placeholder.markdown(texto_explicacion)

            st.session_state.explicacion = texto_explicacion
            st.session_state.nivel_explicacion = nivel
        except Exception as e:
            st.error(f"Error al generar la explicación: {e}")
            st.info(f"Verifica tu API Key de {proveedor} o intenta cambiar de modelo.")
    else:
        st.markdown(st.session_state.explicacion)


# Pestaña 3: Chat con memoria sobre el documento (RF6)
with tab_preguntas:
    for msg in st.session_state.mensajes:
        role = "assistant" if isinstance(msg, AIMessage) else "user"
        with st.chat_message(role):
            st.markdown(msg.content)

    pregunta = st.chat_input("Pregunta cualquier duda sobre esta notificación...")

    if pregunta:
        with st.chat_message("user"):
            st.markdown(pregunta)

        try:
            llm_chat = crear_modelo(proveedor, modelo, temperatura)
            cadena_chat = prompt_chat | llm_chat

            with st.chat_message("assistant"):
                respuesta_completa = ""
                response_placeholder = st.empty()
                for chunk in cadena_chat.stream({
                    "ficha": ficha_json,
                    "documento": st.session_state.documento,
                    "historial": st.session_state.mensajes,
                    "pregunta": pregunta,
                }):
                    if chunk.content:
                        respuesta_completa += chunk.content
                        response_placeholder.markdown(respuesta_completa + "▌")
                response_placeholder.markdown(respuesta_completa)

            st.session_state.mensajes.append(HumanMessage(content=pregunta))
            st.session_state.mensajes.append(AIMessage(content=respuesta_completa))
        except Exception as e:
            st.error(f"Error al generar la respuesta: {e}")
            st.info(f"Verifica que tu API Key de {proveedor} esté configurada correctamente.")


# Pestaña 4: Borrador de respuesta (RF7 + M2)
with tab_borrador:
    with st.form("form_borrador"):
        tipo_escrito = st.selectbox(
            "Tipo de escrito",
            [
                "Alegaciones / Recurso",
                "Solicitud de aplazamiento o fraccionamiento",
                "Solicitud de ampliación de plazo",
                "Aportación de documentación",
                "Identificación del conductor",
            ],
        )
        col_nombre, col_dni = st.columns(2)
        with col_nombre:
            nombre = st.text_input("Nombre y apellidos")
        with col_dni:
            dni = st.text_input("DNI / NIF")
        domicilio = st.text_input("Domicilio")
        motivos = st.text_area("Motivos o información adicional")
        generar = st.form_submit_button("Generar borrador", type="primary")

    if generar:
        try:
            llm_borrador = crear_modelo(proveedor, modelo, temperatura)
            cadena_borrador = prompt_borrador | llm_borrador

            borrador_completo = ""
            borrador_placeholder = st.empty()
            for chunk in cadena_borrador.stream({
                "tipo_escrito": tipo_escrito,
                "nombre": nombre.strip() or "[NOMBRE COMPLETO]",
                "dni": dni.strip() or "[DNI]",
                "domicilio": domicilio.strip() or "[DOMICILIO]",
                "motivos": motivos.strip() or "[DETALLAR MOTIVOS]",
                "ficha": ficha_json,
                "documento": st.session_state.documento,
            }):
                if chunk.content:
                    borrador_completo += chunk.content
                    borrador_placeholder.markdown(borrador_completo + "▌")
            borrador_placeholder.markdown(borrador_completo)

            st.session_state.borrador = borrador_completo
        except Exception as e:
            st.error(f"Error al generar el borrador: {e}")
            st.info(f"Verifica tu API Key de {proveedor} y vuelve a intentarlo.")
    elif st.session_state.borrador:
        st.markdown(st.session_state.borrador)

    if st.session_state.borrador:
        st.download_button(
            "⬇️ Descargar borrador (.md)",
            data=st.session_state.borrador,
            file_name="borrador_respuesta.md",
            mime="text/markdown",
        )

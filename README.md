# 📩 Traductor de burocracia

Aplicación web hecha con **LangChain 0.3 (LCEL)** y **Streamlit** que analiza notificaciones administrativas (multas, requerimientos de Hacienda, liquidaciones) para extraer sus datos clave, explicarlas en lenguaje llano, resolver dudas en un chat con memoria y generar borradores formales de respuesta.

> ⚠️ **Uso responsable:** Herramienta meramente orientativa. No sustituye el asesoramiento de un profesional ni tiene validez jurídica.

---

## 💻 Entorno de desarrollo

- **Sistema operativo:** macOS
- **Lenguaje y frameworks:** Python 3, LangChain 0.3 (LCEL), Pydantic v2 y Streamlit

---

## 📁 Estructura del proyecto

```text
practica_burocracia/
├── traductor_burocracia.py
├── requirements.txt
├── README.md
└── notificaciones/
    ├── 01_multa_trafico.txt
    ├── 02_requerimiento_hacienda.txt
    └── 03_liquidacion_ibi.txt
```

---

## 🚀 Cómo ejecutar la aplicación en macOS

1. **Abrir la Terminal de macOS**, situarse en la carpeta del proyecto y crear el entorno virtual:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Instalar las dependencias:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configurar la API Key** como variable de entorno en la terminal de macOS:
   ```bash
   export GOOGLE_API_KEY="tu_clave_aqui"
   # Opcionalmente, si se usa OpenAI:
   export OPENAI_API_KEY="tu_clave_aqui"
   ```

4. **Ejecutar la aplicación con Streamlit:**
   ```bash
   streamlit run traductor_burocracia.py
   ```

---

## 🤖 Proveedores y modelos probados

- **Google Gemini:** `gemini-3.8-flash`, `gemini-3.5-flash-lite`
- **OpenAI:** `gpt-4o-mini`, `gpt-4o`

La extracción estructurada usa siempre `temperature=0` para garantizar precisión en importes, fechas y referencias; la explicación, el chat y el borrador usan la temperatura seleccionada en la barra lateral.

---

## ✨ Mejoras opcionales implementadas

- **M1 · Lectura de archivos PDF:** permite subir notificaciones en `.pdf` (usando `pypdf`) además de `.txt` y `.md`.
- **M2 · Descarga del borrador:** botón `st.download_button` para guardar el escrito generado en formato `.md`.
- **M3 · Cálculo de fecha límite:** calcula la fecha límite aproximada y los días restantes distinguiendo entre días naturales y hábiles, respetando también fechas fijas del documento.

---

## 📚 Preguntas del apartado 5.1 (Salida estructurada)

1. **¿Qué es Pydantic y cómo se define una clase con `BaseModel`? ¿Para qué sirve `Field(description=...)`?**  
   Pydantic es una librería de Python para definir esquemas de datos y validar sus tipos automáticamente. Se crea una clase heredando de `BaseModel` con atributos tipados (`str`, `int`, `float`, `Literal`, etc.). `Field(description=...)` añade descripciones a cada campo que se envían en el esquema JSON al modelo, guiándolo para que sepa exactamente qué dato extraer.

2. **¿Qué devuelve `modelo.with_structured_output(MiClase)`? ¿Se puede encadenar con `|`? ¿Qué devuelve `invoke()`?**  
   Devuelve un `Runnable` que obliga al modelo a responder respetando el esquema de `MiClase`. Se encadena directamente con LCEL (`prompt | modelo.with_structured_output(MiClase)`) y `invoke()` devuelve directamente una instancia validada de `MiClase` en lugar de un `AIMessage`.

3. **¿Cómo se indica que un campo es opcional? ¿Qué ocurre si el documento no contiene ese dato?**  
   Usando `Optional[tipo] = Field(default=None, ...)`. Si el dato no aparece en el documento, el modelo devuelve `null` y el atributo toma el valor `None` en Python sin dar error.

4. **¿Funciona igual con `ChatOpenAI` y con `ChatGoogleGenerativeAI`?**  
   Sí. Ambos implementan `.with_structured_output(MiClase)` con la misma interfaz y devuelven el objeto Pydantic validado, aunque cada proveedor lo resuelva internamente con su propia API.

5. **¿Se puede hacer streaming de una salida estructurada? ¿Tiene sentido en este caso?**  
   Se pueden recibir objetos parciales, pero aquí no tiene sentido porque la ficha necesita todos sus campos completos y validados para calcular fechas, pintar las métricas y guardarse en `st.session_state`. Es más limpio usar `invoke()` con `st.spinner()`.

6. **¿Cómo conviertes el objeto a texto para pasarlo como variable a otra plantilla?**  
   Con `ficha.model_dump_json(indent=2)`. Pasarlo como variable (`{"ficha": ficha_json}`) evita tener que escapar llaves `{}` dentro de las plantillas de prompts.
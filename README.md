# 📩 Traductor de burocracia

Aplicación web hecha con **LangChain 0.3 (LCEL)** y **Streamlit** que analiza notificaciones administrativas para extraer sus datos, explicarlas, resolver dudas en un chat con memoria y generar borradores formales de respuesta.

---

## 💻 Entorno de desarrollo

- **Sistema operativo:** En nuestro caso MacOS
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
- **OpenAI:** `gpt-4o-mini`

---

## ✨ Mejoras opcionales implementadas

- **M1 · Lectura de archivos PDF:** permite subir notificaciones en `.pdf` (usando `pypdf`) además de `.txt` y `.md`.
- **M2 · Descarga del borrador:** botón `st.download_button` para guardar el escrito generado en formato `.md`.
- **M3 · Cálculo de fecha límite:** calcula la fecha límite aproximada y los días restantes distinguiendo entre días naturales y hábiles, respetando también fechas fijas del documento.

---

## 📚 Preguntas del apartado 5.1

1. **¿Qué es Pydantic y cómo se define una clase con `BaseModel`? ¿Para qué sirve `Field(description=...)`?**  
   Pydantic es una herramienta de Python que sirve para darle una estructura fija a los datos y comprobar automáticamente que cada dato sea del formato correcto (por ejemplo, que un número sea realmente un número y no texto).  
   Para usarla, creas una plantilla (una clase basada en `BaseModel`) donde listas los datos que esperas recibir y de qué tipo son (texto, números enteros, decimales, opciones cerradas, etc.). Por su parte, `Field(description=...)` sirve para dejarle pequeñas notas o instrucciones al modelo de inteligencia artificial sobre qué significa cada campo, ayudándole a entender exactamente qué información debe buscar y extraer.

3. **¿Qué devuelve `modelo.with_structured_output(MiClase)`? ¿Se puede encadenar con `|`? ¿Qué devuelve `invoke()`?**  
   Devuelve una versión configurada del modelo que está obligada a responder siguiendo al pie de la letra la estructura de `MiClase`. Sí se puede conectar con otras piezas usando el símbolo `|` (por ejemplo: `prompt | modelo.with_structured_output(MiClase)`). Al ejecutar `invoke()`, en lugar de recibir un mensaje de texto normal, obtienes directamente un objeto de `MiClase` ya ordenado y listo para usar en tu código.

4. **¿Cómo se indica que un campo es opcional? ¿Qué ocurre si el documento no contiene ese dato?**  
   Se indica envolviendo el tipo de dato con `Optional` y dándole un valor vacío por defecto, así: `Optional[tipo] = Field(default=None, ...)`. Si el documento no menciona ese dato, el modelo lo deja vacío (`null`) y en Python ese campo simplemente queda como `None`, evitando que el programa falle o se detenga por falta de información.

5. **¿Funciona igual con `ChatOpenAI` y con `ChatGoogleGenerativeAI`?**  
   Sí, funcionan exactamente igual desde tu punto de vista. Ambos tienen la misma función `.with_structured_output(MiClase)` y ambos te entregan el resultado ordenado con la misma estructura, aunque por detrás cada empresa use sus propios mecanismos internos para lograrlo.

6. **¿Se puede hacer streaming de una salida estructurada? ¿Tiene sentido en este caso?**  
   Técnicamente es posible ir recibiendo los datos por partes a medida que se generan, pero en este proyecto no resulta útil. La ficha necesita tener todos sus datos completos y revisados antes de poder calcular fechas, mostrar las métricas en pantalla o guardarse en la memoria de la aplicación (`st.session_state`). Por eso, es mucho más práctico esperar el resultado completo con `invoke()` mientras se muestra un indicador de carga (`st.spinner()`).

7. **¿Cómo conviertes el objeto a texto para pasarlo como variable a otra plantilla?**  
   Usando `ficha.model_dump_json(indent=2)`, que transforma toda la estructura de datos en un texto organizado en formato JSON. Al pasarlo como una variable independiente (`{"ficha": ficha_json}`), evitas que las llaves `{}` del texto confundan a la plantilla del prompt y provoquen errores de lectura.

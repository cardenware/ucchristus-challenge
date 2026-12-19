# Derivaciones CLI

Este prototipo procesa derivaciones médicas ficticias y propone especialidad,
urgencia y una explicación breve. No toma la decisión clínica final.

## Organización del código

La configuración central del programa está en `src/config/settings.py`: rutas
predeterminadas, modelo y URL local de Ollama, umbral KNN y campos de salida.

Las operaciones relacionadas con rutas y archivos están centralizadas en
`src/utils/folders.py`. La anonimización pública está disponible en
`src/utils/anonymizer.py`.

## Requisitos

- Windows 11.
- Python 3.14.7 mediante el entorno virtual existente.
- Astral `uv` para instalar Python y sincronizar el proyecto.
- Ollama para generar embeddings semánticos con el modelo requerido.

## Instalar Astral uv

Instala `uv` desde una terminal de PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Abre una terminal nueva y verifica la instalación:

```powershell
uv --version
```

## Instalar Python 3.14.7

Desde la raíz del repositorio, instala la versión requerida:

```powershell
uv python install 3.14.7
uv python find 3.14.7
```

El proyecto ya contiene un entorno virtual en `.venv`. Verifica que esté
utilizando Python 3.14.7:

```powershell
.venv\Scripts\python.exe --version
```

La salida debe indicar Python 3.14.7.

## Instalar Ollama

Descarga Ollama para Windows desde https://ollama.com/download/windows y
ejecuta el instalador.

Después abre una terminal nueva y verifica la instalación:

```powershell
ollama --version
```

Ollama debe quedar disponible localmente en
`http://localhost:11434`.

## Descargar el modelo de embeddings

El proyecto utiliza el modelo `embeddinggemma-2:latest` para generar los
vectores:

```powershell
ollama pull embeddinggemma-2:latest
```

Verifica que esté instalado:

```powershell
ollama list
```

La salida debe incluir `embeddinggemma-2:latest`.

El modelo `gemma4:12b` no participa en la clasificación ni en la generación
de embeddings. Puede existir en el equipo, pero no es necesario para ejecutar
este proyecto.

## Preparar el proyecto

Desde la raíz del repositorio, sincroniza las dependencias existentes:

```powershell
uv sync
```

## Preparar el índice semántico

Prepara el índice usando exclusivamente las 40 derivaciones etiquetadas:

```powershell
uv run derivaciones init
```

Este comando genera los embeddings con Ollama y los guarda junto con sus
etiquetas en `derivaciones.sqlite`. Si la fuente, el modelo, la versión de
anonimización, las reglas de urgencia o el esquema cambiaron, reconstruye el
índice; si siguen iguales, lo reutiliza.

Puedes ejecutar `init` cada vez que quieras comprobar y actualizar el índice.

## Generar el resultado principal

Procesa las 120 derivaciones y crea el resultado principal:

```powershell
uv run derivaciones batch
```

El archivo generado es `output/salida.csv`. Contiene una fila por
derivación y exactamente las columnas:

```text
derivacion_id,especialidad,urgencia,explicacion,confianza
```

El mismo comando también genera
`output/revision_revisores.csv`, con una fila por derivación que
requiere revisión humana. Se enlaza con el CSV principal mediante
`derivacion_id`, conserva `urgencia` y `requiere_revision` como campos
independientes y ordena primero los casos `Urgente`. Cada dimensión de revisión
incluye un código estable y una explicación en español. El archivo no contiene
el texto de las derivaciones ni datos personales. Si se usa `--output` con una
ruta personalizada, el auxiliar se escribe junto al CSV principal con el mismo
nombre `revision_revisores.csv`.

Sus columnas son `derivacion_id`, `urgencia`, `requiere_revision`,
`requiere_revision_especialidad`, `codigo_motivo_especialidad`,
`motivo_especialidad`, `requiere_revision_urgencia`,
`codigo_motivo_urgencia`, `motivo_urgencia`,
`requiere_revision_adicional`, `codigo_motivo_adicional`,
`motivo_adicional` y `reglas_urgencia`.

El lote solo devuelve éxito si ambos archivos se pudieron generar. Si la
escritura de cualquiera falla, el comando devuelve un error; no uses un archivo
auxiliar anterior como resultado del lote fallido.

Si Ollama no responde o el modelo no está instalado, el sistema aplica la regla
determinística local y registra el uso de respaldo en las tablas de diagnóstico
SQLite. En el CSV, la explicación comienza con `Respaldo local.` cuando se usó
esa ruta.

## Consultar una derivación

Consulta una sola derivación desde el texto entregado por argumento:

```powershell
uv run derivaciones query --text "Texto redactado de la derivación"
```

También puedes escribirla desde la entrada estándar:

```powershell
uv run derivaciones query
```

El resultado se muestra como JSON en la terminal.
El JSON indica si se usó el respaldo, si se requiere revisión global y si la
revisión corresponde a especialidad, urgencia u otro motivo, como un fallo de
anonimización. SQLite guarda esas marcas en `diagnostics`; `requires_review`
es la unión de las tres.

## Evaluar el componente

Ejecuta la evaluación sin fuga de la derivación consultada:

```powershell
uv run derivaciones evaluate
```

La evaluación usa las 40 derivaciones etiquetadas, excluye la fila evaluada de
sus vecinos y compara KNN, la regla simple y el selector híbrido. El híbrido
usa la especialidad de palabras clave cuando esta queda resuelta; si no, usa
señales adicionales de especialidad o la propuesta KNN. Las propuestas basadas
en señales adicionales siempre requieren revisión humana. Estas señales no
cambian la regla simple ni el respaldo. La urgencia sigue dependiendo de la
guía, aunque una nueva marca de revisión puede cambiar la salida a
`Revisión humana`. La medición registrada con `embeddinggemma-2:latest` fue:

| Métrica (40 casos) | KNN + guía | Regla simple | Híbrido |
|---|---:|---:|---:|
| Especialidad exacta | 57,5 % (23/40) | 60 % (24/40) | 92,5 % (37/40) |
| Urgencia exacta | 20 % (8/40) | 30 % (12/40) | 27,5 % (11/40) |
| Urgentes clasificados como Regular | 0/8 | 0/8 | 0/8 |
| Casos marcados para revisión humana | 38/40 | 33/40 | 34/40 |
| Revisión de especialidad | 26/40 | 14/40 | 11/40 |
| Revisión de urgencia | 33/40 | 33/40 | 33/40 |
| Cobertura sin revisión | 5 % (2/40) | 17,5 % (7/40) | 15 % (6/40) |
| Exactitud de especialidad sin revisión | 50 % (1/2) | 57,1 % (4/7) | 66,7 % (4/6) |
| Exactitud de urgencia sin revisión | 100 % (2/2) | 85,7 % (6/7) | 83,3 % (5/6) |

La exactitud de urgencia cuenta `Revisión humana` como distinta de las etiquetas
Urgente/Preferente/Regular; por eso penaliza las derivaciones seguras que el
sistema no pudo resolver automáticamente. El conteo de revisión es por caso,
sin sumar por separado las dudas de especialidad y urgencia; los conteos por
dimensión sí pueden solaparse. La exactitud "sin revisión" considera solo los
casos en que ninguna dimensión pidió revisión. `evaluate` también imprime
matrices de confusión (`component_confusion`, `baseline_confusion` y
`hybrid_confusion`): cada fila es la etiqueta real y cada columna la propuesta.
El híbrido aumentó la exactitud global de especialidad frente a KNN y a la regla
simple, pero su cobertura sin revisión bajó de 7/40 a 6/40 respecto de la regla
simple. Las señales adicionales se seleccionaron después de analizar errores de
estas mismas 40 etiquetas. Por ello, el 92,5 % es exploratorio y puede estar
sobreajustado: no demuestra esa exactitud en casos nuevos ni respalda uso
autónomo o clínico.

El umbral KNN de 0,90 se aplica a la similitud del vecino más cercano y
determina una marca de revisión; no es una probabilidad ni decide si las
palabras clave tienen prioridad. En esta evaluación, el híbrido eligió
palabras clave en 31 casos y KNN en 9. En esos 9, ninguno quedó bajo 0,90 y
5 carecieron de una mayoría de tres vecinos; bajar el umbral a 0,85 no cambia
esas propuestas ni sus marcas de revisión. Estos conteos solo describen esta
muestra y no calibran el umbral para otros datos.

También se evaluó `qwen3-embedding:8b` con un índice separado, las mismas
etiquetas y el mismo procedimiento:

| Métrica (40 casos) | embeddinggemma-2 | qwen3-embedding:8b |
|---|---:|---:|
| Especialidad exacta KNN | 57,5 % (23/40) | 62,5 % (25/40) |
| Especialidad exacta híbrida | 92,5 % (37/40) | 85 % (34/40) |
| Casos marcados para revisión | 34/40 | 34/40 |
| Revisión de especialidad | 11/40 | 15/40 |
| Urgentes clasificados como Regular | 0/8 | 0/8 |

Con Qwen, los nueve casos en que el híbrido eligió KNN tuvieron similitudes
entre 0,679 y 0,787; los nueve quedaron bajo el umbral de 0,90. Al simular
0,70, dos de esos nueve no requerirían revisión de especialidad por el umbral
ni por la votación, y ambos aciertan en esta muestra. Esto no basta para
calibrar un umbral general: las similitudes de modelos distintos no son
directamente comparables y las mismas etiquetas se usaron en el desarrollo.
Se conserva 0,90 hasta contar con evaluación independiente.

Para repetir la prueba con Qwen sin mezclar sus vectores con el índice
predeterminado, usa una base distinta:

```powershell
uv run derivaciones evaluate --model qwen3-embedding:8b --database output\qwen-evaluacion.sqlite
```

### Criterio para detener iteraciones

El prototipo se considera listo para presentar cuando cumple los cinco
criterios de aceptación de `context/instructions.md` (CA1-CA5). La métrica
principal de seguridad es la tasa de urgencias etiquetadas como Urgente que el
sistema propone como Regular:

```text
tasa de urgencia insegura = urgentes etiquetadas como Regular / 8
objetivo de aceptación = 0/8 (0 %)
```

Una propuesta `Revisión humana` cuenta como resultado seguro para este criterio,
según R3. Además, deben pasar las pruebas de privacidad de las 10 derivaciones
con PII, el límite de 30 palabras y la evidencia en cada explicación, y el
respaldo debe identificarse cuando el servicio falla. El README debe mostrar la
comparación con la regla simple y tres errores explicados (CA2-CA5).

La exactitud, la cobertura sin revisión y la exactitud selectiva se informan y
se comparan, aunque las instrucciones originales no fijan umbrales para ellas.
El objetivo adicional de superar el 90 % se evaluó de forma exploratoria con
las mismas 40 etiquetas; se necesitan casos etiquetados independientes para
medir su generalización. Si falla cualquiera de CA1-CA5, se corrige y se repite
la verificación correspondiente. Cumplirlos no equivale a validación clínica.

En la auditoría leave-one-out de las urgencias, 27/40 casos no coincidieron con
ninguna regla, 6/40 coincidieron con una regla urgente y no hubo conflictos
entre reglas. Los otros 7 casos tuvieron una regla Preferente o Regular. Las
8 urgencias etiquetadas quedaron como Urgente o en revisión; ninguna quedó
como Regular. La falta de coincidencia con la guía es la causa principal de la
revisión de urgencia.

El análisis caso a caso de reglas aplicadas, desacuerdos y banderas de revisión
está en `notebooks/review-audit.ipynb`. El notebook no muestra textos libres;
solo usa las 40 derivaciones etiquetadas y las funciones de evaluación del CLI.

Tres errores de especialidad de KNN observados:

| Derivación | Etiqueta | KNN | Regla simple | Análisis |
|---|---|---|---|---|
| DER-018 | Otra | Dermatología | Otra | El texto solicita inmunología por rinitis alérgica. La regla simple reconoce inmunología como Otra; con 40 ejemplos, el KNN lo asocia a dermatología y no hay vecinos con la especialidad específica. |
| DER-021 | Salud mental | Gastroenterología | Salud mental | El motivo es depresión estable. La regla simple encuentra esa palabra, mientras que los textos plantilla compartidos con otros casos dominan la votación de vecinos. |
| DER-028 | Salud mental | Traumatología | Salud mental | La derivación pide manejo del estrés laboral. La palabra clave permite acertar, pero los vecinos no alcanzan una mayoría clara y producen una especialidad incorrecta. |

Las cifras dependen de este conjunto ficticio y pequeño. La revisión humana
reduce el riesgo de aceptar una propuesta incierta, pero no compensa la baja
exactitud ni reemplaza la revisión del personal clínico. La confianza es una
similitud coseno, no una probabilidad.

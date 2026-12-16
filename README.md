# Derivaciones CLI

Este prototipo procesa derivaciones médicas ficticias y propone especialidad,
urgencia y una explicación breve. No toma la decisión clínica final.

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

Inicializa una sola vez las 40 derivaciones etiquetadas:

```powershell
uv run derivaciones init
```

Este comando genera los embeddings con Ollama y los guarda junto con sus
etiquetas en `derivaciones.sqlite`.

Ejecuta `init` nuevamente si cambian las derivaciones etiquetadas, el modelo,
la configuración de redacción o el esquema del índice.

## Generar el resultado principal

Procesa las 120 derivaciones y crea el resultado principal:

```powershell
uv run derivaciones batch
```

El archivo generado es `06_derivaciones/salida.csv`. Contiene una fila por
derivación y exactamente las columnas:

```text
derivacion_id,especialidad,urgencia,explicacion,confianza
```

Si Ollama no responde o el modelo no está instalado, el sistema aplica la regla
determinística local y registra el uso de respaldo en las tablas de diagnóstico
SQLite.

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

## Evaluar el componente

Ejecuta la evaluación sin fuga de la derivación consultada:

```powershell
uv run derivaciones evaluate
```

La evaluación usa las 40 derivaciones etiquetadas, excluye la fila evaluada de
sus vecinos y compara el componente con la regla simple.

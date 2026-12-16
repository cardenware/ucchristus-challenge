# Objetivo

Construye un programa de línea de comandos (CLI) en Python que permita gestionar, derivar y clasificar derivaciones médicas mediante un sistema de clasificación basado en KNN semántico.

## Requerimientos técnicos

- **Python:** utilizar Python 3.14.7 sobre el entorno virtual existente. No recrear ni modificar innecesariamente el entorno.
- **LLM y embeddings:** utilizar Ollama con el modelo `embeddinggemma-2:latest` para generar embeddings.
- **Índice vectorial:** utilizar SQLite con `sqlite-vec` para almacenar y realizar búsquedas de similitud semántica.
- **Clasificación:** implementar un clasificador KNN semántico que utilice los embeddings de las derivaciones para identificar las categorías más similares.
- **Interfaz:** utilizar exclusivamente una interfaz de terminal (CLI), sin desarrollar frontend gráfico ni aplicación web.
- **Tipado:** utilizar las funcionalidades modernas de typing disponibles en Python 3.14, priorizando tipado explícito y preciso.
- **Documentación:** utilizar comentarios y documentación de código en formato Sphinx, incluyendo descripciones de módulos, clases, métodos, parámetros, retornos y excepciones cuando corresponda.

## Instrucciones de implementación

1. Antes de implementar, revisa íntegramente la documentación y los requerimientos disponibles en la carpeta `context/`.
2. Considera `context/` como la fuente de verdad del proyecto. Todos los requerimientos funcionales, técnicos, reglas de negocio, estructuras de datos, datasets y guías necesarias están contenidos allí.
3. Analiza los archivos disponibles y determina cómo deben integrarse en la solución. No asumas estructuras, campos, categorías ni reglas que no estén respaldadas por la documentación.
4. Mantén una arquitectura simple, modular y proporcional al alcance del proyecto. Evita abstracciones, dependencias y capas innecesarias.
5. Reutiliza los componentes y dependencias existentes en el entorno siempre que sea posible.
6. Implementa la generación de embeddings, indexación vectorial, búsqueda de vecinos y clasificación como responsabilidades claramente diferenciadas.
7. Considera que el sistema debe poder ejecutarse nuevamente después de cerrarse, conservando los datos y el índice vectorial persistidos. No reconstruyas la base de datos en cada ejecución.
8. Permite inicializar, actualizar y consultar el índice vectorial mediante comandos CLI, evitando procesamientos innecesarios cuando los datos no hayan cambiado.
9. Implementa validaciones y manejo de errores para problemas de conexión con Ollama, archivos de entrada, embeddings y operaciones SQLite.

## Criterios de desarrollo

- Prioriza legibilidad, mantenibilidad y simplicidad.
- Evita código duplicado.
- Utiliza nombres descriptivos y convenciones idiomáticas de Python.
- Mantén separadas las responsabilidades de carga de datos, generación de embeddings, persistencia, búsqueda y clasificación.
- No agregues funcionalidades que no estén justificadas por los requerimientos de `context/`.
- No inventes etiquetas ni supongas que las categorías disponibles representan la totalidad de los códigos de derivación.
- No desarrolles funcionalidades de entrenamiento supervisado tradicional si no están contempladas en los requerimientos.

## Resultado esperado

Una aplicación CLI funcional que permita:

- Preparar e indexar los datos de referencia.
- Generar y persistir embeddings mediante Ollama.
- Consultar derivaciones mediante similitud semántica.
- Clasificar nuevas derivaciones utilizando KNN semántico.
- Consultar los resultados y las coincidencias encontradas.
- Mantener el índice persistente entre ejecuciones.

Antes de comenzar a implementar, revisa `context/`, identifica los requerimientos y define una estrategia de implementación acotada. No solicites nuevamente información que ya esté disponible en esa carpeta.
# Handoff para próxima sesión EGM

Fecha: 2026-12-16

## Estado del repositorio

- Rama: `develop`
- Último commit: `bba1eda Implement hybrid specialty selection`
- El commit está subido a `origin/develop`; el árbol de trabajo estaba limpio al guardar esta nota.
- El prototipo se presenta como preliminar y no como herramienta clínica.

## Trabajo completado

- El clasificador de especialidad es híbrido: prioriza palabras clave cuando resuelven la especialidad y usa KNN cuando son ambiguas.
- La urgencia sigue las reglas de la guía; la especialidad híbrida no altera esa lógica.
- La fuente de especialidad, las banderas de revisión y sus motivos se exponen en JSON de `query` y en diagnósticos SQLite.
- `run_evaluation` compara KNN, regla simple e híbrido en leave-one-out sobre las 40 derivaciones etiquetadas.
- El notebook `notebooks/review-audit.ipynb` contiene el análisis de casos y grafica con Matplotlib las matrices de urgencia, especialidad KNN y especialidad híbrida.
- El README documenta resultados, limitaciones y el criterio de término ligado a CA1–CA5 de `context/instructions.md`.

## Verificaciones registradas

- Suite completa: 31 pruebas pasaron.
- Evaluación de 40 casos: 0/8 urgencias etiquetadas como Urgente propuestas como Regular.
- Lote activo: 120 filas, con las cinco columnas requeridas.
- Las 120 explicaciones verificadas tienen 30 palabras o menos y citan texto anonimizado.
- Pruebas de privacidad: los 10 casos sintéticos con PII no exponen los datos en salida ni en el contenido enviado al proveedor local.
- Respaldo: pruebas verifican la ruta cuando Ollama no está disponible y que se identifica como respaldo.
- Notebook ejecutado sin errores y con tres gráficos de matrices.
- Métricas observadas: exactitud de especialidad híbrida 75%; exactitud de urgencia 30%; cobertura sin revisión 17,5%. Son resultados preliminares del mismo conjunto pequeño, no validación independiente.

## Contraste de historias de usuario

**Listas o cubiertas en el prototipo:**

- La gestora obtiene una propuesta de especialidad, urgencia y explicación breve por derivación.
- Privacidad: anonimización antes de procesar; verificada con los diez textos de prueba definidos. Esto no demuestra detección infalible de cualquier PII arbitraria.
- Jefatura obtiene comparación numérica de KNN, regla simple e híbrido, más tres errores explicados en el README.

**Parciales / pendientes:**

- La revisión humana se registra internamente, pero el CSV batch principal no tiene columna de revisión. En algunos casos la urgencia permanece `Urgente` aunque el registro indique que requiere revisión.
- El motivo de revisión aparece en el JSON de `query` y en SQLite, pero no se entrega claramente junto al CSV batch para el médico revisor.

## Objetivo sugerido para la siguiente sesión

Abordar las dos historias de usuario parciales sin cambiar el formato principal del CSV, que debe conservar exactamente sus cinco columnas. Evaluar y acordar una salida auxiliar de revisión identificada por `derivacion_id`, que muestre si requiere revisión y por qué. Aclarar también cómo presentar los casos que son Urgentes y, a la vez, requieren revisión humana. No se ha implementado esta salida auxiliar.

## Criterio de término acordado

Para detener las iteraciones del prototipo de presentación: cumplir CA1–CA5 de `context/instructions.md`. La métrica de seguridad obligatoria es 0/8 Urgente→Regular; `Revisión humana` cuenta como resultado seguro para este criterio. No optimizar más la exactitud con las mismas 40 etiquetas ni interpretar el resultado como validación clínica.

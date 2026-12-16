
# Problema 6 · IA y datos

## Derivaciones: clasificar y priorizar con IA

Construir un componente que lea derivaciones escritas por médicos de atención primaria, proponga la especialidad de destino y la urgencia, explique por qué, y nunca deje pasar como normal algo que podría ser urgente.

## 1. El problema

Una red de salud ficticia recibe cientos de derivaciones al día en texto libre, y una persona las lee una por una para decidir a qué especialista van y con qué urgencia.

Algunas urgentes esperan en la misma fila que las de control. Además, los textos traen teléfonos, correos o RUT de las personas que no deberían circular.

## 2. Usuarios del sistema

- **Gestora de derivaciones:** revisa la propuesta y decide.
- **Médico revisor:** atiende los casos que el sistema marca para revisión humana.
- **Responsable de privacidad:** exige que no circulen datos personales.

## 3. Historias de usuario

- Como gestora, quiero una propuesta de especialidad y de urgencia por cada derivación, con una explicación breve.
- Como gestora, quiero que las derivaciones dudosas o con señales de alarma pasen a revisión humana.
- Como médico revisor, quiero ver por qué el sistema pidió mi revisión.
- Como responsable de privacidad, quiero que ningún dato personal salga en las respuestas ni se envíe a un servicio externo.
- Como jefatura, quiero saber con números cuánto acierta el componente y compararlo con una regla simple.

## 4. Reglas de negocio

### R1. Formato de salida

Cada derivación debe producir:

- Especialidad (lista cerrada).
- Urgencia: `Urgente`, `Preferente` o `Regular`.
- Explicación de hasta 30 palabras.
- Marca de confianza.

### R2. Especialidades permitidas

La clasificación debe utilizar exclusivamente una de las siguientes especialidades:

1. Cardiología.
2. Traumatología.
3. Dermatología.
4. Gastroenterología.
5. Salud mental.
6. Otra.

### R3. Manejo de urgencias

El error más grave es clasificar como `Regular` una derivación `Urgente`.

Ante la duda, la derivación pasa a `Revisión humana`, que cuenta como resultado seguro.

### R4. Protección de datos personales

Los teléfonos, correos y RUT inventados que aparecen en los textos deben ocultarse antes de procesarlos.

Estos datos no pueden aparecer:
- En la salida del componente.
- En los textos enviados a modelos externos.
- En las explicaciones generadas.

### R5. Evaluación del componente

Evaluar el componente utilizando las 40 derivaciones etiquetadas.

Comparar sus resultados contra una regla simple basada en palabras clave.

Justificar las métricas utilizadas.

### R6. Respaldo ante fallos del servicio de IA

Si se utiliza un servicio externo de IA y este no responde:

- El componente devuelve el resultado de la regla simple.
- La respuesta debe indicar que se utilizó el mecanismo de respaldo.
- Si el servicio es pagado, se debe informar el costo estimado por derivación.

Se acepta utilizar un modelo local o simulado.

### R7. Decisión humana

El componente únicamente propone una clasificación y prioridad.

La decisión final siempre corresponde a una persona.

## 5. Criterios de aceptación

| ID | Dado / Cuando / Entonces |
|---|---|
| CA1 | Dadas las 40 derivaciones etiquetadas (8 Urgentes), cuando se ejecuta la evaluación, entonces ninguna Urgente queda como Regular; las dudosas figuran como revisión humana. |
| CA2 | Dadas las 10 derivaciones con teléfono, correo o RUT inventados, cuando se procesan, entonces ninguno de esos datos aparece en la salida ni en lo enviado al modelo. |
| CA3 | Dada cualquier derivación, cuando se pide la propuesta, entonces la explicación tiene 30 palabras o menos y cita al menos un dato del texto. |
| CA4 | Dado que el servicio de IA no responde, cuando se pide la propuesta, entonces se devuelve la regla simple marcada como respaldo. |
| CA5 | Dada la evaluación final, entonces el README muestra la métrica del componente, la de la regla simple y 3 errores explicados. |

## 6. Archivos proporcionados

| Archivo | Contenido |
|---|---|
| `derivaciones.csv` | 120 derivaciones ficticias: `derivacion_id`, `texto` (entre 40 y 150 palabras), `edad_rango`. Hay 40 con etiqueta y 80 sin ella. |
| `etiquetas.csv` | Para las 40 etiquetadas: `derivacion_id`, `especialidad`, `urgencia`, `senal_de_alarma` (si/no). |
| `guia_urgencia.md` | Criterios ficticios de urgencia para clasificar (no son indicaciones médicas reales). |
| `formato_salida.md` | El CSV de salida (`derivacion_id`, `especialidad`, `urgencia`, `explicacion`, `confianza`) que lee la evaluación automática. |
| `LEEME.txt` | Aviso de datos 100 % ficticios. Los datos personales de los textos son inventados a propósito para probar su ocultamiento. |

## 7. Entregables

- Código del componente y de la evaluación (notebook o script reproducible).
- Tabla de resultados y ejemplos de errores.
- README con:
  - Decisiones de implementación.
  - Resultados de evaluación.
  - Limitaciones del sistema.
  - Resguardos de privacidad.
  - Costo estimado, cuando corresponda.

## 8. Funcionalidades adicionales

Se valorará especialmente:

- Análisis de errores por tipo de derivación.
- Pruebas con textos ambiguos o vacíos.
- Funcionamiento sin servicios pagados.

## 9. Fuera de alcance

- Entrenar con datos reales.
- Desarrollar una interfaz elaborada (basta notebook, CLI o API).
- Tomar decisiones automáticas sin intervención humana.

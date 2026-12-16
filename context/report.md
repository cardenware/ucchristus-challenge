# Reporte preliminar: análisis exploratorio de derivaciones

## Alcance

Este reporte resume la exploración de `06_derivaciones/derivaciones.csv` y `etiquetas.csv`, realizada con pandas y matplotlib. Los datos son **100 % ficticios**. Este análisis describe el conjunto; no evalúa un clasificador ni tiene valor clínico.

## Perfil de los datos

| Indicador | Resultado |
|---|---:|
| Derivaciones | 120 |
| Con etiqueta | 40 (33,3 %) |
| Sin etiqueta | 80 (66,7 %) |
| IDs duplicados | 0 |
| Etiquetas sin derivación correspondiente | 0 |
| Campos faltantes en derivaciones | 0 |
| Palabras por texto | mínimo 48, promedio 64,3, máximo 92 |

### Distribución por edad

| Rango | Casos | Porcentaje |
|---|---:|---:|
| 0–17 | 18 | 15,0 % |
| 18–39 | 38 | 31,7 % |
| 40–64 | 32 | 26,7 % |
| 65+ | 32 | 26,7 % |

## Distribución de las etiquetas

Las siguientes cifras corresponden únicamente a los 40 casos etiquetados.

### Urgencia

| Categoría | Casos | Porcentaje |
|---|---:|---:|
| Urgente | 8 | 20,0 % |
| Preferente | 14 | 35,0 % |
| Regular | 18 | 45,0 % |

### Especialidad

| Especialidad | Casos | Porcentaje |
|---|---:|---:|
| Traumatología | 9 | 22,5 % |
| Cardiología | 8 | 20,0 % |
| Gastroenterología | 7 | 17,5 % |
| Dermatología | 6 | 15,0 % |
| Salud mental | 5 | 12,5 % |
| Otra | 5 | 12,5 % |

En la etiqueta `senal_de_alarma`, 11 casos tienen `si` (27,5 %) y 29 tienen `no` (72,5 %). Conviene analizar su relación con la urgencia sin asumir que ambas etiquetas son equivalentes.

## Observaciones y limitaciones

- Solo hay 40 casos etiquetados; las 80 derivaciones restantes no tienen una respuesta oficial y no permiten calcular aciertos.
- La clase Urgente contiene 8 casos. Las métricas por clase serán sensibles a pocos errores y no deben interpretarse como evidencia de desempeño general.
- Los archivos no presentan faltantes ni IDs duplicados, pero esto no garantiza que las etiquetas sean representativas.
- Según `LEEME.txt`, 10 registros incluyen datos personales ficticios para probar su ocultamiento. No deben reproducirse en reportes, explicaciones ni salidas.
- La guía de urgencia es una regla ficticia del desafío y no constituye una norma clínica.
- Este EDA no mide la precisión de un modelo ni demuestra que el sistema sea apto para uso real.

## Próximos pasos recomendados

1. Comparar el componente con una regla simple usando los 40 casos etiquetados.
2. Priorizar la métrica de seguridad: ninguna derivación Urgente debe terminar como Regular; los casos dudosos deben pasar a revisión humana.
3. Medir matriz de confusión, métricas por clase, exactitud de especialidad y proporción enviada a revisión.
4. Probar el ocultamiento de datos en los 10 casos señalados y entradas ambiguas o vacías.
5. Presentar las predicciones de los 80 casos sin etiqueta como provisionales, no como resultados evaluados.

**Conclusión:** el conjunto permite una evaluación inicial y acotada del prototipo, pero su tamaño y carácter sintético no justifican conclusiones sobre desempeño en datos reales.
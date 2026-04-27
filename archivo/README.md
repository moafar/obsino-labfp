# Observatorio INO – Laboratorio de Función Pulmonar (obsino-labfp)

Este repositorio contiene las funciones desplegadas en **Cloud Functions (2ª generación)** y **Cloud Run** correspondientes al **Laboratorio de Función Pulmonar** del Observatorio de Salud Respiratoria del Instituto Neumológico del Oriente (INO).

Cada carpeta representa una **función independiente**, desarrollada y desplegada como microservicio dentro del entorno de Google Cloud Platform (GCP).  
El código proviene de los últimos despliegues operativos, recuperado directamente desde los paquetes fuente de Cloud Run.

---

## Estructura del repositorio

| Carpeta | Descripción | Despliegue | Componentes principales |
|----------|--------------|-------------|--------------------------|
| **`obsino-labfp-dlcova-etl`** | Función encargada del procesamiento y carga de datos del módulo **DLCO/VA**. Incluye rutinas de extracción, transformación y cálculo de indicadores de difusión pulmonar. | Cloud Functions / Cloud Run | `main.py`, `function.json`, `requirements.txt`, `README_ETL_DLCO_VA.md` |
| **`obsino-labfp-espirometria-etl`** | Función para el procesamiento de los estudios de **espirometría**, que extrae y normaliza datos antes de su carga en BigQuery. | Cloud Functions / Cloud Run | `main.py`, `function.json`, `requirements.txt`, `README_ETL_ESPIROMETRIA.md` |

---

## Características comunes

- Implementación modular en **Python 3.11**.  
- Definiciones de entrada y salida declaradas en `function.json`.  
- Dependencias gestionadas mediante `requirements.txt`.  
- Integración con servicios de **BigQuery**, **Cloud Storage** y **Logging**.  
- Uso consistente de `logging` estructurado y validaciones previas a la carga de datos.  

---

## Despliegue

Cada módulo puede desplegarse de forma independiente ejecutando:

```bash
gcloud functions deploy nombre-funcion   --gen2   --runtime=python311   --region=REGION   --source=.   --entry-point=main   --trigger-http   --allow-unauthenticated
```

El repositorio sigue una arquitectura de **microservicios desacoplados**, lo que permite mantener, versionar y desplegar cada función por separado.

---

## Próximos pasos

- Incorporar pruebas unitarias y automatización de despliegue continuo.  
- Estandarizar el registro de logs y manejo de excepciones.  
- Implementar un flujo CI/CD unificado para el Observatorio INO.  

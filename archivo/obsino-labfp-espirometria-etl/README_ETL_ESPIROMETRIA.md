# README --- ETL ESPIROMETRIA (Cloud Functions Gen2, GCS → BigQuery)

## 1) Resumen

Función **event-driven** que se activa cuando llega un `.xls` al bucket
*landing*. Valida, lee y transforma el archivo (soporta contenido XLS
**o** XLSX aunque la extensión sea `.xls`), y **archiva** el archivo en
`archive` o lo **rechaza** en `deadletter`. La carga a BigQuery está
escrita pero **comentada** (útil para pruebas iniciales).

-   **Entry point:** `obsino_labfp_espirometria_etl`
-   **Trigger:** `storage.objects.finalize` sobre
    `obsino-labfp-espirometria-landing`
-   **Destino BQ:** `observatorio-ino-1.labfp.tbl_espirometria`
-   **Esquema:** fijo (definido en `SCHEMA_BQ`) y se imponen los nombres
    del esquema (se ignoran encabezados del Excel).

## 2) Flujo resumido

1.  Recibe evento de GCS.
2.  Valida bucket, nombre y tamaño.
3.  Detecta formato (XLS/XLSX).
4.  Renombra columnas según `SCHEMA_BQ`.
5.  Transforma tipos de datos (timestamp, float, boolean).
6.  (Opcional) Carga a BigQuery.
7.  Mueve el archivo a archive o deadletter.

## 3) Buckets y tabla

-   **Landing:** `obsino-labfp-espirometria-landing`
-   **Archive:** `obsino-labfp-espirometria-archive`
-   **Deadletter:** `obsino-labfp-espirometria-deadletter`
-   **BQ:** `observatorio-ino-1.labfp.tbl_espirometria`

## 4) Requisitos

Python 3.11\
Paquetes requeridos:

    pandas
    google-cloud-storage
    google-cloud-bigquery
    functions-framework==3.9.1
    cloudevents==1.11.0
    xlrd
    openpyxl

## 5) Despliegue

``` bash
gcloud functions deploy obsino-labfp-espirometria-etl \
  --gen2 \
  --runtime=python311 \
  --region=us-central1 \
  --source=. \
  --entry-point=obsino_labfp_espirometria_etl \
  --trigger-event-filters="type=google.cloud.storage.object.v1.finalized" \
  --trigger-event-filters="bucket=obsino-labfp-espirometria-landing" \
  --memory=1GiB \
  --timeout=120s \
  --max-instances=1 \
  --service-account=205735734674-compute@developer.gserviceaccount.com
```

### 5.1) Prueba del despliegue

``` bash
gcloud functions describe obsino-labfp-espirometria-etl --region=us-central1
gcloud eventarc triggers list --location=us-central1
```


## 6) APIs necesarias

    cloudfunctions.googleapis.com
    eventarc.googleapis.com
    run.googleapis.com
    artifactregistry.googleapis.com
    storage.googleapis.com
    bigquery.googleapis.com

## 7) Permisos

-   Storage Object Admin\
-   BigQuery Data Editor\
-   Eventarc Event Receiver

## 8) Pruebas rápidas

1.  Despliega con la carga BQ comentada.
2.  Sube un `.xls` (≤ 5 MB, 1 hoja) al bucket landing.
3.  Observa logs: si pasa validaciones → archive; si falla → deadletter.

## 9) Esquema

Ver `SCHEMA_BQ` en `main.py`

## 10) Manejo de errores

-   Reintentos automáticos con `google.api_core.retry`\
-   Deadletter con motivo\
-   Fallos no controlados → intento de deadletter genérico

## 11) Estructura del repositorio

    .
    ├── main.py
    └── requirements.txt



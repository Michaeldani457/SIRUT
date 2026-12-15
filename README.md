# SIRUT – Sistema Inteligente de Ruteo y Distribución

Prototipo académico de planificación de rutas con comparación entre una secuencia de referencia por vecino más cercano y una solución generada por VROOM. La aplicación está desarrollada con Streamlit.

## Contenido del repositorio

- `app.py`: aplicación principal.
- `data/pedidos_sinteticos.csv`: cinco pedidos demostrativos con datos y coordenadas sintéticos.
- `requirements.txt`: dependencias de Python.
- `.gitignore`: exclusión de archivos temporales, entornos y secretos locales.

## Alcance funcional

- Permite cargar pedidos desde un archivo CSV.
- Incluye un conjunto de cinco pedidos sintéticos para demostración.
- Consulta OSRM para obtener matrices de duración y distancia de la red vial. Si OSRM no responde, la aplicación puede utilizar una matriz geodésica aproximada, que se identifica como tal y no equivale a tiempos reales de carretera.
- Envía a VROOM los pedidos, las capacidades individuales de los vehículos y las matrices de duración y distancia.
- Permite configurar entre 1 y 20 vehículos, con capacidad individual.
- Compara la solución VROOM con una ruta de referencia calculada mediante vecino más cercano.
- Calcula la duración operativa de cada ruta como conducción más tiempo de servicio.
- Presenta resultados en pantalla y permite exportar la comparación a Excel.

La referencia por vecino más cercano concentra todos los pedidos en una sola ruta y puede no ser factible cuando la demanda supera la capacidad de un vehículo. La solución VROOM distribuye los pedidos entre los vehículos disponibles según las capacidades configuradas. Por ello, la comparación debe interpretarse considerando esta diferencia de alcance.

Esta versión no implementa ventanas horarias individuales por cliente, tráfico histórico ni restricciones operativas que no estén representadas en los datos de entrada. El mapa conecta los puntos mediante segmentos rectos y no representa la geometría vial detallada.

## Datos demostrativos y confidencialidad

El archivo incluido `data/pedidos_sinteticos.csv` contiene cinco pedidos de demostración. Sus identificadores, destinos, coordenadas, cargas y tiempos de servicio son sintéticos. No representan operaciones, clientes ni ubicaciones reales de la empresa estudiada.

Antes de publicar, verifica que los archivos CSV adicionales que cargues, las capturas, los registros y el historial del repositorio tampoco contengan datos reales, nombres de clientes, direcciones, credenciales, tokens ni información interna de la empresa.

## Requisitos

- Python 3.10 o superior.
- Docker Desktop para ejecutar VROOM localmente.
- Conexión a internet para consultar el servicio OSRM configurado por defecto, salvo que se configure otro endpoint accesible.

## Instalación

Desde la carpeta raíz del repositorio, crea y activa un entorno virtual (opcional, pero recomendado):

```bash
py -m venv .venv
.venv\Scripts\activate
```

Instala las dependencias:

```bash
py -m pip install -r requirements.txt
```

## Iniciar VROOM con Docker

Abre Docker Desktop y espera a que el motor esté activo. Después ejecuta en PowerShell:

```powershell
docker run -d --name sirut-vroom -p 3000:3000 ghcr.io/vroom-project/vroom-docker:v1.15.0
```

Comprueba que el contenedor esté activo:

```powershell
docker ps
```

La aplicación obtiene la matriz de tiempos y distancias desde OSRM y la envía a VROOM como matrices personalizadas. VROOM se utiliza como motor de optimización; OSRM proporciona la matriz de red vial.

Para detener y volver a iniciar el contenedor:

```powershell
docker stop sirut-vroom
docker start sirut-vroom
```

Para eliminarlo:

```powershell
docker rm -f sirut-vroom
```

Si el nombre `sirut-vroom` ya está ocupado por un contenedor anterior, comprueba su estado o elimínalo antes de crear uno nuevo.

## Ejecutar SIRUT

En otra terminal, desde la carpeta raíz del proyecto:

```powershell
py -m streamlit run app.py
```

La URL local de VROOM es `http://localhost:3000`. Puede modificarse desde el campo correspondiente en la barra lateral. La URL de OSRM se puede configurar mediante la variable de entorno `OSRM_URL`; VROOM, mediante `VROOM_URL`.

## Prueba de funcionamiento

1. Inicia Docker y confirma que el contenedor VROOM está activo.
2. Ejecuta la aplicación Streamlit.
3. Mantén el conjunto de cinco pedidos sintéticos.
4. Configura un vehículo con capacidad de 30 unidades para reproducir el escenario demostrativo inicial; la demanda total del CSV es de 22 unidades.
5. Pulsa **Comparar secuencia de referencia y solución VROOM**.
6. Verifica que el estado confirme la respuesta de VROOM y que los cinco pedidos estén asignados una sola vez.
7. Revisa la secuencia, las métricas y el archivo Excel exportado.

La ejecución satisfactoria de estas comprobaciones debe documentarse con evidencia obtenida en el entorno real. La inclusión de estas instrucciones en el repositorio no constituye, por sí misma, evidencia de que la integración Docker–VROOM–OSRM haya sido ejecutada y validada.

## Interpretación de resultados

La secuencia de vecino más cercano es una heurística de referencia. VROOM genera una solución heurística según los pedidos, la matriz y las restricciones suministradas; no debe presentarse como garantía de óptimo global.

Los resultados obtenidos con el CSV incluido corresponden a una demostración con datos sintéticos. No prueban una reducción real de tiempos ni una mejora operativa en la empresa estudiada.

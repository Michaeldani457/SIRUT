# SIRUT – Sistema Inteligente de Ruteo y Distribución

SIRUT es un prototipo académico de planificación y optimización de rutas de distribución, desarrollado en Python mediante Streamlit. El sistema compara una secuencia de referencia calculada mediante el algoritmo del vecino más cercano con una solución de asignación y ruteo generada por VROOM, utilizando matrices de tiempos y distancias proporcionadas por OSRM.

La aplicación permite configurar una flota de vehículos, establecer capacidades individuales, procesar pedidos desde archivos CSV, visualizar las rutas y exportar los resultados a Excel.

## 1. Contenido del repositorio

- `app.py`: aplicación principal desarrollada en Python y Streamlit.
- `data/pedidos_sinteticos.csv`: conjunto de 30 pedidos demostrativos con identificadores, destinos, coordenadas, cargas y tiempos de servicio sintéticos.
- `requirements.txt`: dependencias necesarias para ejecutar la aplicación.
- `.gitignore`: reglas para excluir archivos temporales, entornos virtuales y archivos locales sensibles.

## 2. Alcance funcional

La aplicación incorpora las siguientes funcionalidades:

- Carga de pedidos mediante archivos CSV.
- Conjunto de demostración de 30 pedidos sintéticos.
- Validación de registros, coordenadas, cargas y tiempos de servicio.
- Configuración de una flota de entre 1 y 20 vehículos, con capacidad individual configurable.
- Consulta de OSRM para obtener matrices de duración y distancia de la red vial.
- Generación de una matriz geodésica aproximada como mecanismo de respaldo cuando OSRM no responde.
- Envío de pedidos, capacidades y matrices personalizadas al motor de optimización VROOM.
- Comparación de la solución VROOM con una secuencia de referencia calculada mediante vecino más cercano.
- Cálculo de la duración operativa de cada ruta considerando el tiempo de conducción y el tiempo de servicio de los pedidos asignados.
- Visualización de las secuencias de atención, indicadores y recorridos en un mapa.
- Exportación de los datos de entrada y de los resultados a archivos Excel.

## 3. Arquitectura de funcionamiento

SIRUT utiliza tres componentes principales:

**Streamlit y Python.** Constituyen la interfaz de usuario y la lógica de procesamiento. Gestionan los datos de entrada, la configuración de vehículos, las solicitudes a los servicios externos y la presentación de resultados.

**OSRM (Open Source Routing Machine).** Proporciona las matrices de duración y distancia entre el depósito y los destinos, utilizando información de la red vial disponible en el servicio consultado.

**VROOM (Vehicle Routing Open-source Optimization Machine).** Procesa los pedidos y las restricciones de capacidad de los vehículos para generar una solución de asignación y ruteo. Recibe las matrices personalizadas obtenidas previamente mediante OSRM o generadas por el mecanismo de respaldo.

La comunicación con VROOM se realiza mediante solicitudes HTTP. La aplicación utiliza por defecto el endpoint local `http://localhost:3000`, mientras que OSRM utiliza el servicio público `https://router.project-osrm.org`.

Si OSRM no responde, la aplicación genera una matriz aproximada mediante la distancia geodésica entre coordenadas y un supuesto de velocidad de 25 km/h. Esta matriz no representa tiempos reales de circulación por carretera y los resultados obtenidos deben interpretarse como aproximaciones.

## 4. Datos demostrativos y escenario de prueba

El repositorio incorpora un conjunto de 30 pedidos sintéticos identificado como escenario E1. Los registros incluyen identificadores, destinos, coordenadas geográficas, cargas y tiempos de servicio.

Los parámetros de referencia del escenario son:

| Parámetro | Valor |
|---|---:|
| Cantidad de pedidos | 30 |
| Demanda total | 118 unidades |
| Cantidad de vehículos | 4 |
| Capacidad individual | 30 unidades |
| Capacidad total de la flota | 120 unidades |
| Margen de capacidad disponible | 2 unidades |

Para reproducir este escenario, se deben configurar cuatro vehículos con una capacidad individual de 30 unidades cada uno.

Los identificadores, destinos, coordenadas, cargas y tiempos de servicio del conjunto de demostración son sintéticos. No representan operaciones, clientes, direcciones ni ubicaciones reales de la empresa estudiada.

Los resultados obtenidos con este conjunto tienen finalidad demostrativa y de comprobación funcional. No constituyen evidencia de mejoras operativas reales.

## 5. Criterios de comparación de rutas

La aplicación utiliza dos enfoques de planificación:

**Secuencia de referencia por vecino más cercano.**

Construye un recorrido único, seleccionando sucesivamente el destino más próximo según la matriz de duración disponible. Esta secuencia constituye una heurística de referencia y no incorpora una distribución de pedidos entre varios vehículos.

**Solución de flota mediante VROOM.**

Procesa los pedidos considerando las capacidades individuales de los vehículos y genera las rutas correspondientes. La aplicación comprueba que todos los pedidos sean asignados exactamente una vez y no presenta como válida una solución incompleta o con pedidos sin asignar.

La comparación requiere considerar que ambos enfoques tienen alcances operativos diferentes. La referencia concentra todos los pedidos en una sola ruta, mientras que VROOM puede distribuirlos entre varios vehículos que operan simultáneamente.

Por esta razón, el tiempo estimado de finalización de la flota se calcula tomando la duración de la ruta más larga. La distancia total de la flota corresponde a la suma de las distancias recorridas por los vehículos utilizados.

La duración operativa de cada ruta se reconstruye mediante la siguiente expresión:

**Duración de ruta = tiempo de conducción + tiempo de servicio.

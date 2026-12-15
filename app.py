import os
from io import BytesIO
from openpyxl.styles import Font, PatternFill, Alignment
import math
import requests
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium

st.set_page_config(page_title="SIRUT | Ruteo y distribución", page_icon="🚚", layout="wide")

st.title("SIRUT")
st.caption("Sistema Inteligente de Ruteo y Distribución · Prototipo académico")
st.warning(
    "Prototipo demostrativo. Los registros, cargas y coordenadas del conjunto de ejemplo "
    "son sintéticos; no representan operaciones ni ubicaciones reales de la empresa estudiada."
)

OSRM_URL = os.getenv("OSRM_URL", "https://router.project-osrm.org").rstrip("/")
VROOM_URL_DEFAULT = os.getenv("VROOM_URL", "http://localhost:3000").strip().rstrip("/")


def haversine(a, b):
    radius = 6371.0
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(h))


def osrm_matrix(points):
    # OSRM recibe longitud,latitud; la interfaz interna conserva latitud,longitud.
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    url = f"{OSRM_URL}/table/v1/driving/{coords}"
    response = requests.get(
        url,
        params={"annotations": "duration,distance"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("code") != "Ok":
        raise ValueError(data.get("message", "OSRM devolvió una respuesta no válida."))
    if not data.get("durations") or not data.get("distances"):
        raise ValueError("OSRM no devolvió matrices completas de duración y distancia.")
    return data["durations"], data["distances"]


def haversine_matrix(points):
    # Respaldo aproximado, no equivalente a una matriz de red vial.
    n = len(points)
    durations = [[0 for _ in range(n)] for _ in range(n)]
    distances = [[0 for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for j in range(n):
            km = haversine(points[i], points[j])
            distances[i][j] = int(round(km * 1000))
            durations[i][j] = int(round((km / 25.0) * 3600))  # supuesto: 25 km/h
    return durations, distances


def nearest_neighbor_route(durations):
    remaining = list(range(1, len(durations)))
    route = [0]
    current = 0
    while remaining:
        reachable = [j for j in remaining if durations[current][j] is not None]
        if not reachable:
            raise ValueError("Hay destinos sin conexión en la matriz de tiempos.")
        nxt = min(reachable, key=lambda j: durations[current][j])
        route.append(nxt)
        remaining.remove(nxt)
        current = nxt
    route.append(0)
    return route


def route_totals(route, durations, distances):
    seconds = 0
    meters = 0
    for a, b in zip(route[:-1], route[1:]):
        if durations[a][b] is None or distances[a][b] is None:
            raise ValueError("La secuencia contiene un tramo sin datos de red vial.")
        seconds += durations[a][b]
        meters += distances[a][b]
    return seconds, meters


def solve_vroom(valid_orders, vehicle_capacities, durations, distances, depot):
    """Resuelve el escenario con una flota y devuelve todas las rutas utilizadas."""
    if any(value is None for row in durations for value in row):
        raise ValueError(
            "La matriz OSRM contiene tramos sin conexión. No es metodológicamente válido "
            "reemplazarlos por cero; revise las coordenadas o la cobertura de la red vial."
        )
    if any(value is None for row in distances for value in row):
        raise ValueError("La matriz de distancias contiene tramos sin conexión. Revise las coordenadas.")

    if not vehicle_capacities or any(int(capacity) <= 0 for capacity in vehicle_capacities):
        raise ValueError("Cada vehículo debe tener una capacidad mayor que cero.")

    jobs = []
    for matrix_index, (_, row) in enumerate(valid_orders.iterrows(), start=1):
        jobs.append({
            "id": matrix_index,
            "description": str(row["id_pedido"]),
            "location": [float(row["longitud"]), float(row["latitud"])],
            "location_index": matrix_index,
            "delivery": [int(row["carga"])],
            "service": int(round(float(row["tiempo_servicio_min"]) * 60)),
        })

    depot_location = [float(depot[1]), float(depot[0])]
    vehicles = []
    for vehicle_number, capacity in enumerate(vehicle_capacities, start=1):
        vehicles.append({
            "id": vehicle_number,
            "profile": "car",
            "start": depot_location,
            "end": depot_location,
            "start_index": 0,
            "end_index": 0,
            "capacity": [int(capacity)],
        })

    payload = {
        "vehicles": vehicles,
        "jobs": jobs,
        "matrices": {
            "car": {
                "durations": [[int(v) for v in row] for row in durations],
                "distances": [[int(v) for v in row] for row in distances],
            }
        },
    }

    response = requests.post(
        VROOM_URL_DEFAULT + "/",
        params={"solve": "true"},
        json=payload,
        timeout=60,
    )
    response.raise_for_status()
    data = response.json()

    if data.get("code", 0) not in (0, None):
        raise ValueError(data.get("error", data.get("message", "VROOM no pudo resolver el escenario.")))

    unassigned = data.get("unassigned", [])
    if unassigned:
        ids = [item.get("id") for item in unassigned]
        raise ValueError(
            f"VROOM no pudo asignar todos los pedidos. Identificadores internos sin asignar: {ids}. "
            "Revise las capacidades individuales y la cantidad de vehículos."
        )

    raw_routes = data.get("routes", [])
    if not raw_routes:
        raise ValueError("VROOM no devolvió rutas. Revise la capacidad y los datos de entrada.")

    parsed_routes = []
    assigned_job_ids = []
    for route_data in raw_routes:
        vehicle_id = int(route_data.get("vehicle", 0))
        step_ids = [
            int(step["id"]) for step in route_data.get("steps", [])
            if step.get("type") == "job" and "id" in step
        ]
        if not step_ids:
            continue
        assigned_job_ids.extend(step_ids)
        parsed_routes.append({
            "vehicle_id": vehicle_id,
            "order": step_ids,
            "duration": int(route_data.get("duration", 0)),
            "distance": int(route_data.get("distance", 0)),
        })

    expected_job_ids = list(range(1, len(valid_orders) + 1))
    if sorted(assigned_job_ids) != expected_job_ids:
        raise ValueError(
            "La respuesta de VROOM no asignó cada pedido exactamente una vez. "
            "No se mostrará una solución incompleta o duplicada."
        )
    if not parsed_routes:
        raise ValueError("VROOM no devolvió rutas con pedidos asignados.")

    return {"routes": parsed_routes, "raw": data}


with st.sidebar:
    st.header("Parámetros")
    st.write("Motores de cálculo")
    st.code("OSRM: " + OSRM_URL)
    vroom_url = st.text_input("URL del servicio VROOM", value=VROOM_URL_DEFAULT)
    VROOM_URL_DEFAULT = vroom_url.strip().rstrip("/")
    st.caption("VROOM: " + ("endpoint configurado; se comprobará al calcular" if VROOM_URL_DEFAULT else "no configurado"))
    vehicle_count = st.number_input("Número de vehículos", min_value=1, max_value=20, value=1, step=1)
    vehicle_capacities = []
    st.caption("Configure la capacidad de carga de cada vehículo.")
    for vehicle_number in range(1, int(vehicle_count) + 1):
        default_capacity = 30 if vehicle_number == 1 else 25
        capacity_value = st.number_input(
            f"Capacidad del vehículo {vehicle_number} (unidades)",
            min_value=1,
            max_value=100000,
            value=default_capacity,
            step=1,
            key=f"vehicle_capacity_{vehicle_number}",
        )
        vehicle_capacities.append(int(capacity_value))
    start_hour = st.time_input("Inicio de jornada", value=pd.Timestamp("08:00").time())
    end_hour = st.time_input("Fin de jornada", value=pd.Timestamp("18:00").time())
    st.caption("La jornada se muestra como parámetro de referencia; esta versión no aplica ventanas horarias individuales.")

uploaded = st.file_uploader("Cargar pedidos (CSV)", type=["csv"])
if uploaded:
    orders = pd.read_csv(uploaded)
else:
    orders = pd.read_csv("data/pedidos_sinteticos.csv")
    st.info("Se está utilizando el conjunto de demostración incluido en el proyecto.")

required = ["id_pedido", "destino", "latitud", "longitud", "carga", "tiempo_servicio_min"]
missing = [column for column in required if column not in orders.columns]
if missing:
    st.error("Faltan columnas obligatorias: " + ", ".join(missing))
    st.stop()

for column in ["carga", "latitud", "longitud", "tiempo_servicio_min"]:
    orders[column] = pd.to_numeric(orders[column], errors="coerce")

valid = orders.dropna(subset=required).copy()
valid = valid[
    valid["latitud"].between(-90, 90)
    & valid["longitud"].between(-180, 180)
    & (valid["carga"] > 0)
    & (valid["tiempo_servicio_min"] >= 0)
    & valid["carga"].map(math.isfinite)
    & valid["tiempo_servicio_min"].map(math.isfinite)
]
valid = valid.drop_duplicates(subset=["id_pedido"]).reset_index(drop=True)

st.subheader("1. Validación de pedidos")
c1, c2, c3 = st.columns(3)
c1.metric("Registros cargados", len(orders))
c2.metric("Registros válidos", len(valid))
c3.metric("Registros observados", len(orders) - len(valid))
with st.expander("Revisar datos de entrada"):
    st.dataframe(valid, use_container_width=True)

# Descarga de los datos de entrada en Excel, sin índice adicional.
input_excel_buffer = BytesIO()
input_export_df = valid.loc[:, ~valid.columns.astype(str).str.match(r"^Unnamed:")]
with pd.ExcelWriter(input_excel_buffer, engine="openpyxl") as writer:
    input_export_df.to_excel(writer, sheet_name="Datos de entrada", index=False)
    worksheet = writer.sheets["Datos de entrada"]
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    worksheet.row_dimensions[1].height = 28
    for column_cells in worksheet.columns:
        max_length = max(
            (len(str(cell.value)) if cell.value is not None else 0)
            for cell in column_cells
        )
        column_letter = column_cells[0].column_letter
        worksheet.column_dimensions[column_letter].width = min(max(max_length + 2, 14), 36)
    for row_cells in worksheet.iter_rows(min_row=2):
        for cell in row_cells:
            if isinstance(cell.value, float):
                cell.number_format = "0.000000" if cell.column in (3, 4) else "0.00"

st.download_button(
    "Descargar datos de entrada (Excel .xlsx)",
    data=input_excel_buffer.getvalue(),
    file_name="sirut_datos_entrada.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

if valid.empty:
    st.error("No hay pedidos válidos para calcular una ruta.")
    st.stop()

st.subheader("2. Configuración del escenario")
col1, col2 = st.columns(2)
with col1:
    depot_lat = st.number_input("Latitud del depósito (escenario)", value=-12.0464, format="%.6f")
with col2:
    depot_lon = st.number_input("Longitud del depósito (escenario)", value=-77.0428, format="%.6f")

total_load = int(valid["carga"].sum())
total_fleet_capacity = sum(vehicle_capacities)
st.write(
    f"Demanda total: **{total_load} unidades** · "
    f"Capacidad total de la flota: **{total_fleet_capacity} unidades** · "
    f"Vehículos configurados: **{len(vehicle_capacities)}**"
)

if total_load > total_fleet_capacity:
    st.error("La demanda supera la capacidad total de la flota. Aumente la capacidad o agregue vehículos.")
    st.stop()

if st.button("Comparar secuencia de referencia y solución VROOM", type="primary"):
    points = [(depot_lat, depot_lon)] + list(zip(valid["latitud"].astype(float), valid["longitud"].astype(float)))
    try:
        with st.spinner("Consultando la matriz de tiempos y distancias de OSRM..."):
            try:
                durations, distances = osrm_matrix(points)
                matrix_source = "OSRM: matriz de red vial"
            except Exception as osrm_error:
                durations, distances = haversine_matrix(points)
                matrix_source = "Respaldo geodésico: velocidad supuesta de 25 km/h"
                st.warning(
                    "No se pudo consultar OSRM. Se utilizará una matriz geodésica aproximada; "
                    f"no debe confundirse con tiempos reales de carretera. Detalle: {osrm_error}"
                )

        baseline_order = nearest_neighbor_route(durations)
        baseline_seconds, baseline_meters = route_totals(baseline_order, durations, distances)

        try:
            with st.spinner("Enviando el escenario al motor VROOM..."):
                vroom_result = solve_vroom(
                    valid, vehicle_capacities, durations, distances, (depot_lat, depot_lon)
                )
            optimized_routes = []
            for route_data in vroom_result["routes"]:
                route_indices = [0] + route_data["order"] + [0]
                drive_seconds, drive_meters = route_totals(route_indices, durations, distances)
                # La duración de VROOM no se utiliza directamente como duración operativa
                # final: se reconstruye de forma trazable con conducción de la matriz
                # (OSRM o respaldo geodésico) + servicio de los pedidos asignados.
                # Así se evita mostrar una duración inferior a la suma de servicios.
                route_service_seconds = int(round(
                    sum(
                        float(valid.iloc[matrix_index - 1]["tiempo_servicio_min"]) * 60
                        for matrix_index in route_data["order"]
                    )
                ))
                calculated_duration_seconds = int(drive_seconds + route_service_seconds)
                optimized_routes.append({
                    "vehicle_id": route_data["vehicle_id"],
                    "order": route_indices,
                    "duration_seconds": calculated_duration_seconds,
                    "drive_seconds": int(drive_seconds),
                    "service_seconds": route_service_seconds,
                    "vroom_duration_seconds": int(route_data["duration"]),
                    "distance_meters": int(drive_meters),
                })
            # La referencia incluye conducción y servicio en una sola ruta.
            baseline_service_seconds = int(round(valid["tiempo_servicio_min"].astype(float).sum() * 60))
            baseline_completion_seconds = baseline_seconds + baseline_service_seconds
            # Con salidas simultáneas, el tiempo estimado de finalización es la ruta más larga.
            fleet_completion_seconds = max(route["duration_seconds"] for route in optimized_routes)
            total_optimized_meters = sum(route["distance_meters"] for route in optimized_routes)
            solver_status = "VROOM respondió correctamente; todos los pedidos fueron asignados"
            optimization_available = True
        except Exception as vroom_error:
            vroom_result = None
            optimized_routes = []
            baseline_completion_seconds = baseline_seconds + int(
                round(valid["tiempo_servicio_min"].astype(float).sum() * 60)
            )
            fleet_completion_seconds = None
            total_optimized_meters = None
            solver_status = f"VROOM no disponible o no resolvió el escenario: {vroom_error}"
            optimization_available = False

        st.session_state["comparison"] = {
            "valid": valid.copy(),
            "points": points,
            "durations": durations,
            "distances": distances,
            "matrix_source": matrix_source,
            "baseline_order": baseline_order,
            "baseline_seconds": baseline_seconds,
            "baseline_meters": baseline_meters,
            "baseline_completion_seconds": baseline_completion_seconds,
            "baseline_feasible": total_load <= max(vehicle_capacities),
            "optimized_routes": optimized_routes,
            "fleet_completion_seconds": fleet_completion_seconds,
            "total_optimized_meters": total_optimized_meters,
            "vehicle_capacities": list(vehicle_capacities),
            "solver_status": solver_status,
            "optimization_available": optimization_available,
            "vroom_result": vroom_result,
            "input_signature": (
                tuple(
                    (str(row.id_pedido), str(row.destino), float(row.latitud), float(row.longitud),
                     int(row.carga), float(row.tiempo_servicio_min))
                    for row in valid.itertuples(index=False)
                ),
                tuple(int(x) for x in vehicle_capacities),
                float(depot_lat),
                float(depot_lon),
                VROOM_URL_DEFAULT,
                OSRM_URL,
            ),
        }
    except Exception as error:
        st.error(f"No se pudo completar el cálculo: {error}")

if "comparison" in st.session_state:
    result = st.session_state["comparison"]
    current_signature = (
        tuple(
            (str(row.id_pedido), str(row.destino), float(row.latitud), float(row.longitud),
             int(row.carga), float(row.tiempo_servicio_min))
            for row in valid.itertuples(index=False)
        ),
        tuple(int(x) for x in vehicle_capacities),
        float(depot_lat),
        float(depot_lon),
        VROOM_URL_DEFAULT,
        OSRM_URL,
    )
    if result.get("input_signature") != current_signature:
        st.warning("Los datos o parámetros cambiaron desde el último cálculo. Los resultados anteriores se ocultan para evitar mostrar una comparación desactualizada. Vuelva a pulsar «Comparar secuencia de referencia y solución VROOM».")
    else:
        st.subheader("3. Comparación de resultados")
        st.write("**Matriz de tiempos/distancias:** " + result["matrix_source"])
        st.write("**Estado del motor:** " + result["solver_status"])

        if result["optimization_available"]:
            base_km = result["baseline_meters"] / 1000
            fleet_km = result["total_optimized_meters"] / 1000
            base_completion_min = result["baseline_completion_seconds"] / 60
            fleet_completion_min = result["fleet_completion_seconds"] / 60
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Distancia de referencia", f"{base_km:.2f} km")
            m2.metric("Distancia total de la flota", f"{fleet_km:.2f} km")
            m3.metric("Finalización referencia", f"{base_completion_min:.1f} min")
            m4.metric("Finalización estimada flota", f"{fleet_completion_min:.1f} min")
            if result["baseline_feasible"]:
                delta_km = ((base_km - fleet_km) / base_km * 100) if base_km else 0
                delta_time = (
                    ((base_completion_min - fleet_completion_min) / base_completion_min * 100)
                    if base_completion_min else 0
                )
                st.caption(
                    f"Variación de distancia respecto de la referencia: {delta_km:.2f}% · "
                    f"Variación del tiempo estimado de finalización: {delta_time:.2f}%."
                )
            else:
                st.warning(
                    "La ruta de referencia reúne todos los pedidos en un solo recorrido, pero ninguna "
                    "unidad de la flota tiene capacidad individual suficiente para atender toda la demanda. "
                    "Por ello, la referencia no es operativamente factible y no se calculan porcentajes "
                    "de mejora frente a ella."
                )
            st.caption(
                "La referencia corresponde a una sola ruta de vecino más cercano. La flota VROOM "
                "puede operar en paralelo: su tiempo estimado de finalización es la duración de la ruta "
                "más larga, mientras que la distancia de flota suma los recorridos de todos los vehículos. "
                "La duración de cada ruta se calcula como conducción de la matriz seleccionada más "
                "la suma de los tiempos de servicio de sus pedidos; la finalización de la flota es la "
                "mayor duración entre rutas que parten simultáneamente. Los resultados son del escenario "
                "ingresado y no constituyen evidencia de mejoras reales en la empresa."
            )
            display_routes = [(f"Vehículo {route['vehicle_id']} · Solución VROOM", route["order"], route)
                              for route in result["optimized_routes"]]
            display_routes.insert(0, ("Referencia (vecino más cercano)", result["baseline_order"], None))
        else:
            st.info(
                "Se calculó la secuencia de referencia, pero no se obtuvo una solución válida de VROOM. "
                "No se mostrarán porcentajes de variación hasta disponer de una asignación completa."
            )
            base_km = result["baseline_meters"] / 1000
            base_completion_min = result["baseline_completion_seconds"] / 60
            m1, m2 = st.columns(2)
            m1.metric("Distancia de referencia", f"{base_km:.2f} km")
            m2.metric("Finalización referencia", f"{base_completion_min:.1f} min")
            display_routes = [("Referencia (vecino más cercano)", result["baseline_order"], None)]

        names = ["DEPÓSITO"] + result["valid"]["destino"].astype(str).tolist()
        for label, route, route_meta in display_routes:
            st.markdown(f"**{label}:** " + " → ".join(names[index] for index in route))
            detail = []
            for position, matrix_index in enumerate(route[1:-1], start=1):
                row = result["valid"].iloc[matrix_index - 1]
                detail.append({
                    "Orden": position,
                    "ID": row["id_pedido"],
                    "Destino": row["destino"],
                    "Carga": int(row["carga"]),
                    "Servicio (min)": float(row["tiempo_servicio_min"]),
                })
            st.dataframe(pd.DataFrame(detail), use_container_width=True, hide_index=True)
            if route_meta is not None:
                st.caption(
                    f"Distancia de esta ruta: {route_meta['distance_meters'] / 1000:.2f} km · "
                    f"Conducción: {route_meta['drive_seconds'] / 60:.1f} min · "
                    f"Servicio: {route_meta['service_seconds'] / 60:.1f} min · "
                    f"Duración calculada (conducción + servicio): "
                    f"{route_meta['duration_seconds'] / 60:.1f} min · "
                    f"Duración informada por VROOM (referencial): "
                    f"{route_meta['vroom_duration_seconds'] / 60:.1f} min"
                )

        # La línea representa conexiones entre puntos, no geometría vial detallada.
        center = [
            sum(point[0] for point in result["points"]) / len(result["points"]),
            sum(point[1] for point in result["points"]) / len(result["points"]),
        ]
        map_obj = folium.Map(location=center, zoom_start=11, control_scale=True)
        folium.Marker(
            result["points"][0],
            tooltip="Depósito (escenario sintético)",
            icon=folium.Icon(color="green"),
        ).add_to(map_obj)

        colors = ["blue", "red", "purple", "orange", "darkgreen", "cadetblue", "darkred", "darkblue"]
        for route_number, (label, route, _) in enumerate(display_routes):
            color = colors[route_number % len(colors)]
            line = [result["points"][index] for index in route]
            folium.PolyLine(
                line,
                color=color,
                weight=4,
                opacity=0.8,
                tooltip=label,
            ).add_to(map_obj)
            for position, matrix_index in enumerate(route[1:-1], start=1):
                row = result["valid"].iloc[matrix_index - 1]
                folium.CircleMarker(
                    result["points"][matrix_index],
                    radius=6,
                    tooltip=f"{label}: {position}. {row['destino']}",
                    popup=f"Pedido: {row['id_pedido']}",
                    color=color,
                    fill=True,
                ).add_to(map_obj)

        st_folium(map_obj, use_container_width=True, height=500)

        export_rows = []
        for label, route, route_meta in display_routes:
            for position, matrix_index in enumerate(route[1:-1], start=1):
                row = result["valid"].iloc[matrix_index - 1]
                export_rows.append({
                    "escenario": label,
                    "vehiculo": route_meta["vehicle_id"] if route_meta else "Referencia",
                    "orden": position,
                    "id_pedido": row["id_pedido"],
                    "destino": row["destino"],
                    "carga": int(row["carga"]),
                    "tiempo_servicio_min": float(row["tiempo_servicio_min"]),
                })
        # Exportación Excel estructurada: detalle de pedidos, resumen por ruta e indicadores.
        detail_df = pd.DataFrame(export_rows)

        route_summary_rows = [{
            "Escenario": "Referencia (vecino más cercano)",
            "Vehículo": "Referencia",
            "Pedidos asignados": len(result["valid"]),
            "Carga total (unidades)": int(result["valid"]["carga"].sum()),
            "Distancia (km)": result["baseline_meters"] / 1000,
            "Conducción (min)": result["baseline_seconds"] / 60,
            "Servicio (min)": result["valid"]["tiempo_servicio_min"].astype(float).sum(),
            "Duración calculada (min)": result["baseline_completion_seconds"] / 60,
            "Duración VROOM (min)": None,
        }]
        for route_meta in result["optimized_routes"]:
            assigned = [
                result["valid"].iloc[matrix_index - 1]
                for matrix_index in route_meta["order"][1:-1]
            ]
            route_summary_rows.append({
                "Escenario": "Solución VROOM",
                "Vehículo": route_meta["vehicle_id"],
                "Pedidos asignados": len(assigned),
                "Carga total (unidades)": int(sum(int(row["carga"]) for row in assigned)),
                "Distancia (km)": route_meta["distance_meters"] / 1000,
                "Conducción (min)": route_meta["drive_seconds"] / 60,
                "Servicio (min)": route_meta["service_seconds"] / 60,
                "Duración calculada (min)": route_meta["duration_seconds"] / 60,
                "Duración VROOM (min)": route_meta["vroom_duration_seconds"] / 60,
            })
        summary_df = pd.DataFrame(route_summary_rows)

        indicators_df = pd.DataFrame([
            {"Indicador": "Estado del motor", "Valor": result["solver_status"]},
            {"Indicador": "Fuente de matriz", "Valor": result["matrix_source"]},
            {"Indicador": "Demanda total (unidades)", "Valor": int(result["valid"]["carga"].sum())},
            {"Indicador": "Capacidad total de la flota (unidades)", "Valor": int(sum(result["vehicle_capacities"]))},
            {"Indicador": "Distancia de referencia (km)", "Valor": result["baseline_meters"] / 1000},
            {"Indicador": "Distancia total de la flota (km)", "Valor": (
                result["total_optimized_meters"] / 1000
                if result["total_optimized_meters"] is not None else None
            )},
            {"Indicador": "Finalización referencia (min)", "Valor": result["baseline_completion_seconds"] / 60},
            {"Indicador": "Finalización estimada flota (min)", "Valor": (
                result["fleet_completion_seconds"] / 60
                if result["fleet_completion_seconds"] is not None else None
            )},
            {"Indicador": "Nota metodológica", "Valor": (
                "Resultados del escenario ingresado. La referencia reúne todos los pedidos en una sola ruta "
                "y puede no ser factible por capacidad. No interpretar como mejora real en la empresa."
            )},
        ])
        excel_buffer = BytesIO()
        with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
            detail_df.to_excel(writer, sheet_name="Secuencia detallada", index=False)
            summary_df.to_excel(writer, sheet_name="Resumen de rutas", index=False)
            indicators_df.to_excel(writer, sheet_name="Indicadores generales", index=False)

            for worksheet in writer.book.worksheets:
                worksheet.freeze_panes = "A2"
                worksheet.auto_filter.ref = worksheet.dimensions
                for cell in worksheet[1]:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="1F4E78")
                    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                worksheet.row_dimensions[1].height = 30
                for column_cells in worksheet.columns:
                    max_length = max(
                        (len(str(cell.value)) if cell.value is not None else 0)
                        for cell in column_cells
                    )
                    column_letter = column_cells[0].column_letter
                    worksheet.column_dimensions[column_letter].width = min(max(max_length + 2, 14), 48)
                for row_cells in worksheet.iter_rows(min_row=2):
                    for cell in row_cells:
                        if isinstance(cell.value, float):
                            cell.number_format = "0.00"

        st.download_button(
            "Descargar comparación de rutas (Excel .xlsx)",
            data=excel_buffer.getvalue(),
            file_name="sirut_comparacion_rutas.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
st.info(
    "Alcance de esta versión: flota configurable con capacidad individual por vehículo, matriz de red vial "
    "y duración de servicio. No incorpora todavía ventanas horarias por cliente, tráfico histórico ni "
    "restricciones operativas no incluidas en los datos. Los puntos y resultados del ejemplo son sintéticos."
)

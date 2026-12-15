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

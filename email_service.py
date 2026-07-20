from __future__ import annotations

import os
import logging
from email.message import EmailMessage
from typing import List, Dict, Any, Optional

logger = logging.getLogger("email_service")


def _fmt_coord(val: Optional[float]) -> str:
    """Formatea una coordenada con 6 decimales o '—' si es None."""
    return f"{val:.6f}" if val is not None else "—"


def _fmt_pct(val: float) -> str:
    return f"{val * 100:.1f}%"


def _build_results_html(results: List[Dict[str, Any]]) -> str:
    """Construye la sección HTML con el detalle completo por imagen."""
    if not results:
        return "<p style='color:#64748b;font-style:italic;'>Sin resultados.</p>"

    sections = []
    for idx, r in enumerate(results, start=1):
        image_name = r.get("image_name", f"imagen_{idx}")
        tp = r.get("track_point")
        detections: List[Dict] = r.get("detections", [])
        total = r.get("total_detections", len(detections))

        # ── Bloque GPS ──
        if tp:
            gps_html = f"""
            <div style="display:flex;gap:20px;flex-wrap:wrap;margin-bottom:10px;">
              <span style="font-size:12px;color:#94a3b8;">
                📍 <strong style="color:#38bdf8;">{_fmt_coord(tp.get('latitude'))}</strong>,
                   <strong style="color:#38bdf8;">{_fmt_coord(tp.get('longitude'))}</strong>
              </span>
              <span style="font-size:12px;color:#94a3b8;">
                ↕ Alt: <strong style="color:#e2e8f0;">{_fmt_coord(tp.get('altitude'))} m</strong>
              </span>
              <span style="font-size:12px;color:#94a3b8;">
                🕐 {tp.get('timestamp', '—')}
              </span>
            </div>"""
        else:
            gps_html = "<p style='font-size:12px;color:#64748b;margin:0 0 8px;'>Sin datos GPS</p>"

        # ── Tabla de detecciones ──
        if detections:
            det_rows = "".join(
                f"""<tr style="border-bottom:1px solid #334155;">
                  <td style="padding:6px 10px;color:#e2e8f0;text-transform:capitalize;">{d.get('category','—')}</td>
                  <td style="padding:6px 10px;text-align:center;">
                    <span style="background:#1e3a5f;color:#38bdf8;padding:2px 8px;border-radius:12px;font-size:12px;font-weight:700;">
                      {_fmt_pct(d.get('score', 0))}
                    </span>
                  </td>
                  <td style="padding:6px 10px;font-size:11px;color:#94a3b8;font-family:monospace;">
                    {str(d.get('bbox', '—'))}
                  </td>
                </tr>"""
                for d in detections
            )
            det_table = f"""
            <table style="width:100%;border-collapse:collapse;font-size:13px;margin-top:8px;">
              <thead>
                <tr style="background:#0f172a;color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:0.5px;">
                  <th style="padding:6px 10px;text-align:left;">Categoría</th>
                  <th style="padding:6px 10px;text-align:center;">Confianza</th>
                  <th style="padding:6px 10px;text-align:left;">BBox [x1,y1,x2,y2]</th>
                </tr>
              </thead>
              <tbody>{det_rows}</tbody>
            </table>"""
        else:
            det_table = "<p style='font-size:12px;color:#64748b;font-style:italic;margin:8px 0 0;'>Sin detecciones en esta imagen.</p>"

        sections.append(f"""
        <div style="background:#0f172a;border:1px solid #1e3a5f;border-radius:8px;padding:14px 16px;margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
            <span style="font-size:14px;font-weight:700;color:#f8fafc;">🖼 {image_name}</span>
            <span style="background:#4c1d95;color:#c4b5fd;font-size:12px;font-weight:600;padding:3px 10px;border-radius:20px;">
              {total} detección{'es' if total != 1 else ''}
            </span>
          </div>
          {gps_html}
          {det_table}
        </div>""")

    return "\n".join(sections)


async def send_analysis_complete_email(
    recipient_email: str,
    recipient_name: str,
    results: List[Dict[str, Any]],
    model_name: str,
) -> None:
    """
    Envía un correo HTML en español con el resultado completo del análisis de inferencia.
    Incluye por cada imagen: nombre, coordenadas GPS, timestamp, y cada detección
    con su categoría, score de confianza y bounding box.

    Usa aiosmtplib para no bloquear el event loop de FastAPI/Django.
    """
    host = os.environ.get("EMAIL_HOST", "").strip()
    user = os.environ.get("EMAIL_HOST_USER", "").strip()
    password = os.environ.get("EMAIL_HOST_PASSWORD", "").replace("'", "").replace('"', "").replace(" ", "").strip()
    port = int(os.environ.get("EMAIL_PORT", "587"))
    if port == 5465:
        logger.warning("Puerto 5465 detectado (error común por 465). Corrigiendo automáticamente al puerto 465 (SSL).")
        port = 465
    use_tls = os.environ.get("EMAIL_USE_TLS", "True").lower() in ("true", "1", "yes")
    email_from = os.environ.get("EMAIL_FROM", user or "noreply@coastsnap.com").strip()

    if not host or not user or not password:
        logger.warning(
            "Configuración SMTP incompleta (EMAIL_HOST, EMAIL_HOST_USER o EMAIL_HOST_PASSWORD faltantes). "
            f"Omitiendo envío de correo a {recipient_email}."
        )
        print(f"[EmailService] Configuración SMTP incompleta. Omitiendo envío a {recipient_email}.")
        return

    # ── Calcular resumen global ──
    image_count = len(results)
    total_detections = sum(r.get("total_detections", len(r.get("detections", []))) for r in results)
    detections_by_class: Dict[str, int] = {}
    for r in results:
        for det in r.get("detections", []):
            cls = det.get("category", "desconocido")
            detections_by_class[cls] = detections_by_class.get(cls, 0) + 1

    # ── Tabla resumen por categoría ──
    if detections_by_class:
        summary_rows = "".join(
            f"<tr>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #334155;text-transform:capitalize;color:#e2e8f0;'>{cls}</td>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #334155;font-weight:700;text-align:right;color:#a855f7;'>{count}</td>"
            f"</tr>"
            for cls, count in sorted(detections_by_class.items(), key=lambda x: -x[1])
        )
        summary_table = f"""
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <thead>
            <tr style="background:#0f172a;color:#64748b;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:0.5px;">
              <th style="padding:8px 12px;border-bottom:2px solid #334155;">Categoría</th>
              <th style="padding:8px 12px;border-bottom:2px solid #334155;text-align:right;">Total</th>
            </tr>
          </thead>
          <tbody>{summary_rows}</tbody>
        </table>"""
    else:
        summary_table = "<p style='color:#64748b;font-style:italic;margin:8px 0;'>Sin detecciones en este lote.</p>"

    # ── HTML completo de resultados por imagen ──
    results_html = _build_results_html(results)

    html_content = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
      <meta charset="UTF-8">
      <title>Análisis completado</title>
    </head>
    <body style="margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;background-color:#0f172a;color:#f8fafc;">
      <div style="max-width:680px;margin:40px auto;background-color:#1e293b;border-radius:12px;overflow:hidden;box-shadow:0 10px 25px rgba(0,0,0,0.5);border:1px solid #334155;">

        <!-- Header -->
        <div style="background:linear-gradient(135deg,#6366f1 0%,#a855f7 100%);padding:32px 24px;text-align:center;">
          <h1 style="margin:0;font-size:24px;font-weight:700;color:#ffffff;">✅ Análisis Completado</h1>
          <p style="margin:8px 0 0;font-size:15px;color:#e0e7ff;">El procesamiento de imágenes ha finalizado con éxito</p>
        </div>

        <!-- Greeting -->
        <div style="padding:28px 24px 0;">
          <p style="margin:0;font-size:16px;">Hola <strong>{recipient_name}</strong>,</p>
          <p style="font-size:14px;line-height:1.6;color:#cbd5e1;margin-top:8px;">
            Te informamos que el análisis de inferencia para el lote que enviaste ya está listo.
            A continuación encontrarás el detalle completo por imagen.
          </p>
        </div>

        <!-- Métricas globales -->
        <div style="padding:0 24px;margin-top:20px;">
          <div style="background:#0f172a;border-radius:8px;border:1px solid #334155;display:table;width:100%;overflow:hidden;">
            <div style="display:table-row;">
              <div style="display:table-cell;padding:16px;text-align:center;border-right:1px solid #334155;">
                <div style="font-size:11px;color:#94a3b8;text-transform:uppercase;letter-spacing:0.5px;">Imágenes</div>
                <div style="font-size:28px;font-weight:700;color:#38bdf8;margin-top:4px;">{image_count}</div>
              </div>
              <div style="display:table-cell;padding:16px;text-align:center;border-right:1px solid #334155;">
                <div style="font-size:11px;color:#94a3b8;text-transform:uppercase;letter-spacing:0.5px;">Detecciones</div>
                <div style="font-size:28px;font-weight:700;color:#a855f7;margin-top:4px;">{total_detections}</div>
              </div>
              <div style="display:table-cell;padding:16px;text-align:center;">
                <div style="font-size:11px;color:#94a3b8;text-transform:uppercase;letter-spacing:0.5px;">Modelo</div>
                <div style="font-size:13px;font-weight:600;color:#e2e8f0;margin-top:6px;word-break:break-word;">{model_name}</div>
              </div>
            </div>
          </div>
        </div>

        <!-- Resumen por categoría -->
        <div style="padding:0 24px;margin-top:24px;">
          <h3 style="margin:0 0 10px;font-size:15px;color:#f8fafc;border-left:3px solid #a855f7;padding-left:10px;">Resumen por categoría</h3>
          <div style="background:#1e293b;border:1px solid #334155;border-radius:8px;overflow:hidden;">
            {summary_table}
          </div>
        </div>

        <!-- Detalle por imagen -->
        <div style="padding:0 24px;margin-top:28px;">
          <h3 style="margin:0 0 14px;font-size:15px;color:#f8fafc;border-left:3px solid #6366f1;padding-left:10px;">Detalle por imagen</h3>
          {results_html}
        </div>

        <!-- Botón -->
        <div style="text-align:center;padding:28px 24px 20px;">
          <a href="http://localhost:5173" style="display:inline-block;background:linear-gradient(135deg,#6366f1 0%,#a855f7 100%);color:#ffffff;text-decoration:none;font-weight:600;font-size:15px;padding:14px 32px;border-radius:8px;box-shadow:0 4px 12px rgba(99,102,241,0.4);">
            Ver resultados en el Dashboard
          </a>
        </div>

        <!-- Footer -->
        <div style="padding:16px 24px;background:#0f172a;border-top:1px solid #334155;text-align:center;font-size:12px;color:#64748b;">
          <p style="margin:0;">Este es un mensaje automático de CoastSnap / Proyecto Final.</p>
        </div>
      </div>
    </body>
    </html>
    """

    msg = EmailMessage()
    msg["From"] = email_from
    msg["To"] = recipient_email
    msg["Subject"] = f"✅ Análisis completado — {image_count} imágenes · {total_detections} detecciones"
    msg.set_content(
        f"Hola {recipient_name},\n\n"
        f"El análisis de las {image_count} imágenes ha finalizado.\n"
        f"Total de detecciones: {total_detections}\n"
        f"Modelo utilizado: {model_name}\n\n"
        f"Categorías detectadas: {', '.join(detections_by_class.keys()) or 'ninguna'}\n\n"
        "Ingresa al dashboard web para revisar los detalles del relevamiento."
    )
    msg.add_alternative(html_content, subtype="html")

    try:
        import aiosmtplib
        is_ssl_port = (port == 465)
        await aiosmtplib.send(
            msg,
            hostname=host,
            port=port,
            username=user,
            password=password,
            use_tls=is_ssl_port and use_tls,
            start_tls=(not is_ssl_port) and use_tls,
            timeout=15,
        )
        logger.info(f"Correo de análisis completado enviado con éxito a {recipient_email}")
        print(f"[EmailService] Correo enviado exitosamente a {recipient_email}")
    except Exception as exc:
        logger.error(f"Error al enviar correo a {recipient_email}: {exc}", exc_info=True)
        print(f"[EmailService] Error al enviar correo a {recipient_email}: {exc}")
        raise

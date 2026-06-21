import logging
import os
import uuid
from datetime import datetime

from app.tasks.celery_app import celery_app
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@celery_app.task(name="app.tasks.invoice.generate_invoice", bind=True, max_retries=3)
def generate_invoice(self, order_id: str) -> dict:
    """
    Generate a PDF invoice for a completed order using ReportLab.
    Stores the invoice at INVOICE_STORAGE_PATH/{order_id}.pdf
    Updates the order's invoice_path field.
    """
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from sqlalchemy import select
    from app.models.order import Order
    from app.database import Base

    try:
        logger.info(f"[invoice] Generating invoice for order {order_id}")
        order_uuid = uuid.UUID(order_id)

        # Run async DB query in sync Celery task
        async def fetch_order():
            engine = create_async_engine(settings.DATABASE_URL, echo=False)
            SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with SessionLocal() as session:
                result = await session.execute(select(Order).where(Order.id == order_uuid))
                order = result.scalar_one_or_none()
                return order

        loop = asyncio.new_event_loop()
        order = loop.run_until_complete(fetch_order())
        loop.close()

        if not order:
            logger.warning(f"[invoice] Order {order_id} not found")
            return {"status": "skipped", "reason": "order_not_found"}

        # Create invoice directory
        invoice_dir = settings.INVOICE_STORAGE_PATH
        os.makedirs(invoice_dir, exist_ok=True)
        invoice_path = os.path.join(invoice_dir, f"{order_id}.pdf")

        # Generate PDF
        _generate_pdf(order, invoice_path)

        # Update order with invoice path
        async def update_invoice_path():
            engine = create_async_engine(settings.DATABASE_URL, echo=False)
            SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with SessionLocal() as session:
                result = await session.execute(select(Order).where(Order.id == order_uuid))
                o = result.scalar_one_or_none()
                if o:
                    o.invoice_path = invoice_path
                    await session.commit()

        loop2 = asyncio.new_event_loop()
        loop2.run_until_complete(update_invoice_path())
        loop2.close()

        logger.info(f"[invoice] Invoice generated: {invoice_path}")
        return {"status": "success", "invoice_path": invoice_path}

    except Exception as exc:
        logger.error(f"[invoice] Error generating invoice for {order_id}: {exc}")
        raise self.retry(exc=exc, countdown=60)


def _generate_pdf(order, output_path: str) -> None:
    """Build a PDF invoice using ReportLab."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    doc = SimpleDocTemplate(output_path, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    # Title
    title_style = ParagraphStyle("title", parent=styles["Heading1"], fontSize=22, textColor=colors.HexColor("#1a1a2e"))
    elements.append(Paragraph("INVOICE", title_style))
    elements.append(Spacer(1, 0.5 * cm))

    # Order info
    info_style = styles["Normal"]
    elements.append(Paragraph(f"<b>Order ID:</b> {order.id}", info_style))
    elements.append(Paragraph(f"<b>Date:</b> {order.created_at.strftime('%Y-%m-%d %H:%M UTC')}", info_style))
    elements.append(Paragraph(f"<b>Status:</b> {order.status.upper()}", info_style))
    if order.razorpay_payment_id:
        elements.append(Paragraph(f"<b>Payment ID:</b> {order.razorpay_payment_id}", info_style))
    elements.append(Spacer(1, 0.5 * cm))

    # Items table
    table_data = [["Product", "Qty", "Unit Price", "Subtotal"]]
    for item in order.items:
        table_data.append([
            item.product_name,
            str(item.quantity),
            f"₹{float(item.unit_price):.2f}",
            f"₹{item.subtotal:.2f}",
        ])
    table_data.append(["", "", "TOTAL", f"₹{float(order.total_amount):.2f}"])

    table = Table(table_data, colWidths=[10 * cm, 2 * cm, 4 * cm, 4 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 11),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -2), 0.5, colors.grey),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 12),
        ("LINEABOVE", (2, -1), (-1, -1), 1.5, colors.HexColor("#1a1a2e")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8f9fa")]),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 1 * cm))
    elements.append(Paragraph("Thank you for your purchase!", styles["Italic"]))

    doc.build(elements)

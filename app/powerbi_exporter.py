"""
Power BI Data Preparation & Export Module for AI-Based Smart Restaurant Management System.

Extracts sanitized, standardized relational data from SQLite into star-schema dimension
and fact CSV datasets formatted specifically for Microsoft Power BI Desktop ingestion.
"""
import os
import csv
from datetime import datetime, timedelta
from app.models import db, Table, Category, MenuItem, Order, OrderItem, Reservation, StaffMember, StaffActivity, QueueEntry
from app.ml.forecaster import get_day_forecast

def export_all_powerbi_datasets(output_dir=None):
    """
    Exports all restaurant database tables and ML demand projections into
    clean, normalized CSV files formatted with consistent ISO timestamps.
    """
    if output_dir is None:
        basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        output_dir = os.path.join(basedir, 'power_bi_data')

    os.makedirs(output_dir, exist_ok=True)
    results = {}

    # Format helper
    def fmt_dt(dt):
        return dt.strftime('%Y-%m-%d %H:%M:%S') if dt else ''

    # 1. Dimension: Tables (dim_tables.csv)
    tables_path = os.path.join(output_dir, 'dim_tables.csv')
    tables = Table.query.order_by(Table.table_number).all()
    with open(tables_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['TableID', 'TableNumber', 'Capacity', 'LocationZone', 'CurrentStatus', 'IsOccupied'])
        for t in tables:
            is_occ = 1 if t.status == 'Occupied' else 0
            writer.writerow([t.id, t.table_number, t.capacity, t.zone or 'Main Dining', t.status, is_occ])
    results['dim_tables.csv'] = len(tables)

    # 2. Dimension: Menu Items (dim_menu_items.csv)
    menu_path = os.path.join(output_dir, 'dim_menu_items.csv')
    items = MenuItem.query.all()
    with open(menu_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['MenuItemID', 'ItemName', 'CategoryName', 'SellingPrice', 'CostPrice', 'GrossMarginDollars', 'DietaryType', 'IsAvailable'])
        for m in items:
            cat_name = m.category.name if m.category else 'General'
            cost = m.cost_price if m.cost_price is not None else ''
            margin = round(m.price - m.cost_price, 2) if m.cost_price is not None else ''
            writer.writerow([
                m.id,
                m.name,
                cat_name,
                f"{m.price:.2f}",
                f"{cost:.2f}" if cost != '' else '',
                f"{margin:.2f}" if margin != '' else '',
                m.dietary_type or 'Standard',
                1 if m.is_available else 0
            ])
    results['dim_menu_items.csv'] = len(items)

    # 3. Dimension: Staff Members (dim_staff.csv)
    staff_path = os.path.join(output_dir, 'dim_staff.csv')
    staff = StaffMember.query.all()
    with open(staff_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['StaffID', 'StaffName', 'Role', 'IsCheckedIn', 'LastCheckIn', 'LastCheckOut'])
        for s in staff:
            writer.writerow([
                s.id,
                s.name,
                s.role,
                1 if s.is_checked_in else 0,
                fmt_dt(s.last_check_in),
                fmt_dt(s.last_check_out)
            ])
    results['dim_staff.csv'] = len(staff)

    # 4. Fact: Orders (fact_orders.csv)
    orders_path = os.path.join(output_dir, 'fact_orders.csv')
    orders = Order.query.order_by(Order.created_at.desc()).all()
    with open(orders_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['OrderID', 'OrderCode', 'TableID', 'TableNumber', 'CustomerName', 'Status', 'TotalAmount', 'ItemCount', 'CreatedAt'])
        for o in orders:
            tbl_num = o.table.table_number if o.table else None
            cnt = len(o.items)
            writer.writerow([
                o.id,
                o.order_code,
                o.table_id or '',
                tbl_num or '',
                o.customer_name or 'Diner',
                o.status,
                f"{o.total_amount:.2f}",
                cnt,
                fmt_dt(o.created_at)
            ])
    results['fact_orders.csv'] = len(orders)

    # 5. Fact: Order Line Items (fact_order_items.csv)
    order_items_path = os.path.join(output_dir, 'fact_order_items.csv')
    order_items = OrderItem.query.all()
    with open(order_items_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['OrderItemID', 'OrderID', 'MenuItemID', 'ItemName', 'Quantity', 'UnitPrice', 'Subtotal', 'UnitCost', 'EstimatedProfit'])
        for oi in order_items:
            m_item = oi.menu_item
            name = m_item.name if m_item else 'Item'
            unit_cost = m_item.cost_price if (m_item and m_item.cost_price is not None) else None
            subtotal = oi.quantity * oi.unit_price
            est_profit = round(subtotal - (unit_cost * oi.quantity), 2) if unit_cost is not None else ''
            writer.writerow([
                oi.id,
                oi.order_id,
                oi.menu_item_id,
                name,
                oi.quantity,
                f"{oi.unit_price:.2f}",
                f"{subtotal:.2f}",
                f"{unit_cost:.2f}" if unit_cost is not None else '',
                f"{est_profit:.2f}" if est_profit != '' else ''
            ])
    results['fact_order_items.csv'] = len(order_items)

    # 6. Fact: Customer Queue & Waitlist (fact_queue_waitlist.csv)
    queue_path = os.path.join(output_dir, 'fact_queue_waitlist.csv')
    queue_entries = QueueEntry.query.order_by(QueueEntry.arrival_time.desc()).all()
    with open(queue_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['QueueID', 'TicketNumber', 'CustomerName', 'PartySize', 'Status', 'ArrivalTime', 'NotifiedAt', 'SeatedAt', 'ActualWaitMinutes', 'AssignedTableID'])
        for q in queue_entries:
            wait_min = round((q.seated_at - q.arrival_time).total_seconds() / 60.0, 1) if q.seated_at else ''
            # Sanitize phone to protect customer privacy
            writer.writerow([
                q.id,
                q.queue_number,
                q.customer_name,
                q.party_size,
                q.status,
                fmt_dt(q.arrival_time),
                fmt_dt(q.notified_at),
                fmt_dt(q.seated_at),
                wait_min,
                q.assigned_table_id or ''
            ])
    results['fact_queue_waitlist.csv'] = len(queue_entries)

    # 7. Fact: Staff Activities & Floor Events (fact_staff_activity.csv)
    act_path = os.path.join(output_dir, 'fact_staff_activity.csv')
    activities = StaffActivity.query.order_by(StaffActivity.timestamp.desc()).all()
    with open(act_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['ActivityID', 'StaffID', 'StaffName', 'TableID', 'TableNumber', 'ActionType', 'Timestamp', 'EventDetails'])
        for a in activities:
            s_name = a.staff.name if a.staff else 'System / Host'
            t_num = a.table.table_number if a.table else ''
            writer.writerow([
                a.id,
                a.staff_id or '',
                s_name,
                a.table_id or '',
                t_num,
                a.action_type,
                fmt_dt(a.timestamp),
                a.details or ''
            ])
    results['fact_staff_activity.csv'] = len(activities)

    # 8. Fact: Reservations (fact_reservations.csv)
    res_path = os.path.join(output_dir, 'fact_reservations.csv')
    reservations = Reservation.query.order_by(Reservation.reservation_date.desc()).all()
    with open(res_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['ReservationID', 'GuestName', 'PartySize', 'ReservationDate', 'ReservationTime', 'Status', 'TableID', 'CreatedAt'])
        for r in reservations:
            writer.writerow([
                r.id,
                r.guest_name,
                r.party_size,
                str(r.reservation_date) if r.reservation_date else '',
                str(r.reservation_time) if r.reservation_time else '',
                r.status,
                r.table_id or '',
                fmt_dt(r.created_at)
            ])
    results['fact_reservations.csv'] = len(reservations)

    # 9. Fact: ML Demand Forecasts (fact_demand_forecasts.csv)
    forecast_path = os.path.join(output_dir, 'fact_demand_forecasts.csv')
    now = datetime.utcnow()
    forecasts = []
    for day_offset in range(14):
        target = now + timedelta(days=day_offset)
        fc = get_day_forecast(target)
        forecasts.append(fc)

    with open(forecast_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['ForecastDate', 'DayName', 'IsWeekend', 'ProjectedRevenue', 'ProjectedOrders', 'ProjectedFootfall', 'PeakShift', 'PeakRushScore', 'ModelSource'])
        for fc in forecasts:
            dt_obj = datetime.strptime(fc['date'], '%Y-%m-%d')
            is_wknd = 1 if dt_obj.weekday() in [4, 5, 6] else 0
            writer.writerow([
                fc['date'],
                fc['day_name'],
                is_wknd,
                f"{fc['total_revenue']:.2f}",
                fc['total_orders'],
                fc['total_footfall'],
                fc['peak_shift'],
                f"{fc['peak_rush_score']:.1f}",
                'Scikit-Learn Regression Ensemble'
            ])
    results['fact_demand_forecasts.csv'] = len(forecasts)

    return results, output_dir

from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, Response
from sqlalchemy import func
from app.models import db, Table, Category, MenuItem, Order, OrderItem, Reservation, QueueEntry, StaffActivity, RecommendationLog
from app.analytics_engine import parse_date_range, get_performance_kpis, get_peak_hours_analysis, get_table_performance, get_staff_performance, get_weekly_manager_report, generate_analytics_csv
from app.ml.forecaster import get_day_forecast, get_weekly_forecast, get_model_metrics, get_menu_demand_forecast

main_bp = Blueprint('main', __name__)

def update_table_occupancy(table_id):
    """Helper to automatically synchronize table status based on active orders."""
    if not table_id:
        return
    table = db.session.get(Table, table_id)
    if not table:
        return

    active_orders = Order.query.filter(
        Order.table_id == table_id,
        Order.status.in_(['Pending', 'Preparing', 'In Kitchen', 'Cooking', 'Ready'])
    ).count()

    if active_orders > 0:
        table.status = 'Occupied'
    else:
        today_str = datetime.utcnow().strftime('%Y-%m-%d')
        has_reservation = Reservation.query.filter(
            Reservation.table_id == table_id,
            Reservation.reservation_date == today_str,
            Reservation.status.in_(['Confirmed', 'Pending'])
        ).first()
        table.status = 'Reserved' if has_reservation else 'Available'
    db.session.commit()


# ============================================================================
# 1. DASHBOARD & OVERVIEW
# ============================================================================

@main_bp.route('/')
def dashboard():
    """Main Restaurant Admin Dashboard with Phase 3 CV & Alert Metrics."""
    total_tables = Table.query.count()
    occupied_tables = Table.query.filter_by(status='Occupied').count()
    reserved_tables = Table.query.filter_by(status='Reserved').count()
    available_tables = Table.query.filter_by(status='Available').count()
    cleaning_tables = Table.query.filter_by(status='Needs Cleaning').count()
    active_service_requests = Table.query.filter_by(service_status='Requested').count()
    occupancy_rate = round((occupied_tables / total_tables * 100), 1) if total_tables > 0 else 0

    # Calculate active alerts
    now = datetime.utcnow()
    service_alerts = []
    cleaning_alerts = []
    for t in Table.query.all():
        if t.service_status == 'Requested' and t.service_requested_at:
            elapsed = int((now - t.service_requested_at).total_seconds())
            if elapsed >= 300: # 5 minutes
                service_alerts.append({'table_number': t.table_number, 'wait_minutes': round(elapsed / 60, 1)})
        if t.status == 'Needs Cleaning' and t.vacated_at:
            elapsed = int((now - t.vacated_at).total_seconds())
            if elapsed >= 600: # 10 minutes
                cleaning_alerts.append({'table_number': t.table_number, 'cleaning_minutes': round(elapsed / 60, 1)})

    total_orders = Order.query.count()
    active_orders = Order.query.filter(Order.status.in_(['Pending', 'Preparing', 'In Kitchen', 'Cooking', 'Ready'])).count()
    
    today_revenue = db.session.query(func.sum(Order.total_amount)).scalar() or 0.0
    total_menu_items = MenuItem.query.count()

    today_str = datetime.utcnow().strftime('%Y-%m-%d')
    today_reservations_count = Reservation.query.filter_by(reservation_date=today_str).count()

    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(6).all()
    tables = Table.query.order_by(Table.table_number).all()

    top_items_query = (
        db.session.query(MenuItem.name, MenuItem.price, func.sum(OrderItem.quantity).label('total_qty'))
        .join(OrderItem, MenuItem.id == OrderItem.menu_item_id)
        .group_by(MenuItem.id, MenuItem.name, MenuItem.price)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(4)
        .all()
    )

    waiting_queue_count = QueueEntry.query.filter_by(status='Waiting').count()

    return render_template(
        'index.html',
        page_title='Dashboard',
        active_page='dashboard',
        total_tables=total_tables,
        occupied_tables=occupied_tables,
        reserved_tables=reserved_tables,
        available_tables=available_tables,
        cleaning_tables=cleaning_tables,
        active_service_requests=active_service_requests,
        waiting_queue_count=waiting_queue_count,
        service_alerts=service_alerts,
        cleaning_alerts=cleaning_alerts,
        occupancy_rate=occupancy_rate,
        total_orders=total_orders,
        active_orders=active_orders,
        today_revenue=today_revenue,
        total_menu_items=total_menu_items,
        today_reservations_count=today_reservations_count,
        recent_orders=recent_orders,
        tables=tables,
        top_items=top_items_query
    )


# ============================================================================
# 2. TABLE MANAGEMENT (CRUD & STATUS)
# ============================================================================

@main_bp.route('/tables')
def tables():
    """Dining Tables and Floor Plan Management."""
    zone_filter = request.args.get('zone', 'all')
    status_filter = request.args.get('status', 'all')

    query = Table.query
    if zone_filter != 'all':
        query = query.filter_by(zone=zone_filter)
    if status_filter != 'all':
        query = query.filter_by(status=status_filter)

    tables_list = query.order_by(Table.table_number).all()
    zones = [z[0] for z in db.session.query(Table.zone).distinct().all()]

    total = Table.query.count()
    available = Table.query.filter_by(status='Available').count()
    occupied = Table.query.filter_by(status='Occupied').count()
    reserved = Table.query.filter_by(status='Reserved').count()

    return render_template(
        'tables.html',
        page_title='Dining Tables',
        active_page='tables',
        tables=tables_list,
        zones=zones,
        selected_zone=zone_filter,
        selected_status=status_filter,
        total=total,
        available=available,
        occupied=occupied,
        reserved=reserved
    )


@main_bp.route('/tables/add', methods=['POST'])
def add_table():
    """Add a new dining table to the floor plan."""
    table_number = request.form.get('table_number', '').strip().upper()
    capacity = request.form.get('capacity', type=int)
    zone = request.form.get('zone', 'Main Dining').strip()
    status = request.form.get('status', 'Available')

    if not table_number:
        flash("Table number cannot be blank.", "danger")
        return redirect(url_for('main.tables'))

    if not capacity or capacity < 1:
        flash("Capacity must be at least 1 guest.", "danger")
        return redirect(url_for('main.tables'))

    # Check for duplicate table number
    existing = Table.query.filter_by(table_number=table_number).first()
    if existing:
        flash(f"Table number '{table_number}' already exists. Please choose a unique name.", "danger")
        return redirect(url_for('main.tables'))

    if status not in ['Available', 'Occupied', 'Reserved']:
        status = 'Available'

    new_table = Table(table_number=table_number, capacity=capacity, zone=zone, status=status)
    db.session.add(new_table)
    db.session.commit()

    flash(f"Table '{table_number}' (Capacity: {capacity}, Zone: {zone}) added successfully!", "success")
    return redirect(url_for('main.tables'))


@main_bp.route('/tables/<int:table_id>/edit', methods=['POST'])
def edit_table(table_id):
    """Edit an existing dining table."""
    table = db.session.get(Table, table_id)
    if not table:
        flash("Table not found.", "danger")
        return redirect(url_for('main.tables'))

    table_number = request.form.get('table_number', '').strip().upper()
    capacity = request.form.get('capacity', type=int)
    zone = request.form.get('zone', '').strip()
    status = request.form.get('status')

    if not table_number:
        flash("Table number cannot be blank.", "danger")
        return redirect(url_for('main.tables'))

    if not capacity or capacity < 1:
        flash("Capacity must be at least 1 guest.", "danger")
        return redirect(url_for('main.tables'))

    # Check duplicate if table_number changed
    if table_number != table.table_number:
        existing = Table.query.filter_by(table_number=table_number).first()
        if existing:
            flash(f"Table number '{table_number}' is already taken.", "danger")
            return redirect(url_for('main.tables'))

    table.table_number = table_number
    table.capacity = capacity
    if zone:
        table.zone = zone
    if status in ['Available', 'Occupied', 'Reserved']:
        table.status = status

    db.session.commit()
    flash(f"Table '{table.table_number}' updated successfully!", "success")
    return redirect(url_for('main.tables'))


@main_bp.route('/tables/<int:table_id>/delete', methods=['POST'])
def delete_table(table_id):
    """Delete a dining table if no active orders are placed on it."""
    table = db.session.get(Table, table_id)
    if not table:
        flash("Table not found.", "danger")
        return redirect(url_for('main.tables'))

    # Check for active orders
    active_order = Order.query.filter(
        Order.table_id == table_id,
        Order.status.in_(['Pending', 'Preparing', 'In Kitchen', 'Cooking', 'Ready'])
    ).first()

    if active_order:
        flash(f"Cannot delete Table {table.table_number}: Active order {active_order.order_code} is currently in progress.", "danger")
        return redirect(url_for('main.tables'))

    num = table.table_number
    # Disassociate foreign keys for strict PostgreSQL referential integrity
    Reservation.query.filter_by(table_id=table_id).update({'table_id': None})
    Order.query.filter_by(table_id=table_id).update({'table_id': None})
    StaffActivity.query.filter_by(table_id=table_id).update({'table_id': None})
    QueueEntry.query.filter_by(assigned_table_id=table_id).update({'assigned_table_id': None})

    db.session.delete(table)
    db.session.commit()
    flash(f"Table '{num}' removed from floor plan.", "success")
    return redirect(url_for('main.tables'))


# ============================================================================
# 3. MENU MANAGEMENT (CRUD & AVAILABILITY)
# ============================================================================

@main_bp.route('/menu')
def menu():
    """Gourmet Menu & Dish Catalog."""
    cat_id = request.args.get('category', type=int)
    categories = Category.query.all()

    query = MenuItem.query
    if cat_id:
        query = query.filter_by(category_id=cat_id)

    items = query.order_by(MenuItem.name).all()
    total_items = MenuItem.query.count()
    available_items = MenuItem.query.filter_by(is_available=True).count()
    chef_specials = MenuItem.query.filter_by(is_chef_special=True).count()

    return render_template(
        'menu.html',
        page_title='Menu Management',
        active_page='menu',
        items=items,
        categories=categories,
        selected_cat=cat_id,
        total_items=total_items,
        available_items=available_items,
        chef_specials=chef_specials
    )


@main_bp.route('/menu/add', methods=['POST'])
def add_menu_item():
    """Add a new culinary dish or beverage to the menu."""
    name = request.form.get('name', '').strip()
    category_id = request.form.get('category_id', type=int)
    description = request.form.get('description', '').strip()
    price = request.form.get('price', type=float)
    preparation_time = request.form.get('preparation_time', 15, type=int)
    calories = request.form.get('calories', type=int)
    is_chef_special = bool(request.form.get('is_chef_special'))
    is_available = bool(request.form.get('is_available', True))

    if not name:
        flash("Dish name is required.", "danger")
        return redirect(url_for('main.menu'))

    if not category_id or not db.session.get(Category, category_id):
        flash("Please select a valid menu category.", "danger")
        return redirect(url_for('main.menu'))

    if price is None or price < 0:
        flash("Price must be a valid positive amount.", "danger")
        return redirect(url_for('main.menu'))

    item = MenuItem(
        name=name,
        category_id=category_id,
        description=description,
        price=price,
        preparation_time=preparation_time if preparation_time > 0 else 15,
        calories=calories,
        is_chef_special=is_chef_special,
        is_available=is_available
    )
    db.session.add(item)
    db.session.commit()

    flash(f"Dish '{name}' (${price:.2f}) added to menu successfully!", "success")
    return redirect(url_for('main.menu'))


@main_bp.route('/menu/<int:item_id>/edit', methods=['POST'])
def edit_menu_item(item_id):
    """Edit an existing menu item."""
    item = db.session.get(MenuItem, item_id)
    if not item:
        flash("Menu item not found.", "danger")
        return redirect(url_for('main.menu'))

    name = request.form.get('name', '').strip()
    category_id = request.form.get('category_id', type=int)
    description = request.form.get('description', '').strip()
    price = request.form.get('price', type=float)
    preparation_time = request.form.get('preparation_time', type=int)
    calories = request.form.get('calories', type=int)
    is_chef_special = bool(request.form.get('is_chef_special'))
    is_available = bool(request.form.get('is_available'))

    if not name:
        flash("Dish name cannot be blank.", "danger")
        return redirect(url_for('main.menu'))

    if price is None or price < 0:
        flash("Price must be a positive number.", "danger")
        return redirect(url_for('main.menu'))

    item.name = name
    if category_id and db.session.get(Category, category_id):
        item.category_id = category_id
    item.description = description
    item.price = price
    if preparation_time and preparation_time > 0:
        item.preparation_time = preparation_time
    item.calories = calories
    item.is_chef_special = is_chef_special
    item.is_available = is_available

    db.session.commit()
    flash(f"Updated '{item.name}' successfully!", "success")
    return redirect(url_for('main.menu'))


@main_bp.route('/menu/<int:item_id>/delete', methods=['POST'])
def delete_menu_item(item_id):
    """Delete a menu item or deactivate if historical orders exist."""
    item = db.session.get(MenuItem, item_id)
    if not item:
        flash("Menu item not found.", "danger")
        return redirect(url_for('main.menu'))

    name = item.name
    # Check if ordered in historical tickets
    has_orders = OrderItem.query.filter_by(menu_item_id=item_id).first()
    if has_orders:
        item.is_available = False
        db.session.commit()
        flash(f"Item '{name}' has existing sales records and has been deactivated (Out of Stock) instead of permanently removed.", "warning")
        return redirect(url_for('main.menu'))

    # Clean up recommendation audit logs before deleting un-ordered dish (strict FK integrity)
    RecommendationLog.query.filter_by(recommended_item_id=item_id).delete()
    db.session.delete(item)
    db.session.commit()
    flash(f"Dish '{name}' deleted from menu.", "success")
    return redirect(url_for('main.menu'))


@main_bp.route('/menu/<int:item_id>/toggle', methods=['POST'])
def toggle_menu_availability(item_id):
    """Toggle availability via regular form POST."""
    item = db.session.get(MenuItem, item_id)
    if not item:
        flash("Item not found.", "danger")
        return redirect(url_for('main.menu'))

    item.is_available = not item.is_available
    db.session.commit()
    status_str = "Available" if item.is_available else "Sold Out"
    flash(f"'{item.name}' is now marked as {status_str}.", "info")
    return redirect(url_for('main.menu'))


# ============================================================================
# 4. ORDER MANAGEMENT (CREATION, ADVANCEMENT & BILLING)
# ============================================================================

@main_bp.route('/orders')
def orders():
    """Live Kitchen & Dine-In Orders Queue."""
    status_filter = request.args.get('status', 'all')
    query = Order.query
    if status_filter != 'all':
        if status_filter == 'In Kitchen' or status_filter == 'Preparing':
            query = query.filter(Order.status.in_(['In Kitchen', 'Preparing', 'Cooking']))
        elif status_filter == 'Completed':
            query = query.filter(Order.status.in_(['Completed', 'Served', 'Paid']))
        else:
            query = query.filter_by(status=status_filter)

    orders_list = query.order_by(Order.created_at.desc()).all()
    
    pending_count = Order.query.filter_by(status='Pending').count()
    kitchen_count = Order.query.filter(Order.status.in_(['In Kitchen', 'Preparing', 'Cooking'])).count()
    ready_count = Order.query.filter_by(status='Ready').count()
    completed_count = Order.query.filter(Order.status.in_(['Completed', 'Served', 'Paid'])).count()

    tables = Table.query.order_by(Table.table_number).all()
    menu_items = MenuItem.query.filter_by(is_available=True).order_by(MenuItem.name).all()

    return render_template(
        'orders.html',
        page_title='Live Orders',
        active_page='orders',
        orders=orders_list,
        selected_status=status_filter,
        pending_count=pending_count,
        kitchen_count=kitchen_count,
        ready_count=ready_count,
        served_count=completed_count,
        completed_count=completed_count,
        tables=tables,
        menu_items=menu_items
    )


@main_bp.route('/orders/new', methods=['GET', 'POST'])
def new_order():
    """Dedicated POS-style order creation view."""
    if request.method == 'GET':
        tables = Table.query.order_by(Table.table_number).all()
        categories = Category.query.all()
        menu_items = MenuItem.query.filter_by(is_available=True).order_by(MenuItem.name).all()
        return render_template(
            'order_create.html',
            page_title='New Customer Order',
            active_page='orders',
            tables=tables,
            categories=categories,
            menu_items=menu_items
        )

    # Process POST order creation
    customer_name = request.form.get('customer_name', 'Walk-in Guest').strip() or 'Walk-in Guest'
    table_id = request.form.get('table_id', type=int)
    order_type = request.form.get('order_type', 'Dine-In')
    notes = request.form.get('notes', '').strip()

    # Parse items and quantities from form arrays
    item_ids = request.form.getlist('item_id[]')
    quantities = request.form.getlist('quantity[]')

    if not item_ids:
        flash("An order must contain at least one menu item.", "danger")
        return redirect(url_for('main.new_order'))

    # Generate sequential unique order code safely
    last_order = Order.query.order_by(Order.id.desc()).first()
    next_id = (last_order.id + 1) if last_order else 101
    order_code = f"ORD-{next_id:04d}"
    while Order.query.filter_by(order_code=order_code).first():
        next_id += 1
        order_code = f"ORD-{next_id:04d}"

    new_order_obj = Order(
        order_code=order_code,
        table_id=table_id if table_id else None,
        order_type=order_type,
        status='Pending',
        customer_name=customer_name,
        notes=notes,
        total_amount=0.0
    )
    db.session.add(new_order_obj)
    db.session.flush()

    total_amount = 0.0
    for i_id, qty in zip(item_ids, quantities):
        try:
            m_id = int(i_id)
            q = int(qty)
        except (ValueError, TypeError):
            continue

        if q <= 0:
            continue

        dish = db.session.get(MenuItem, m_id)
        if dish:
            subtotal = dish.price * q
            total_amount += subtotal
            order_item = OrderItem(
                order_id=new_order_obj.id,
                menu_item_id=dish.id,
                quantity=q,
                unit_price=dish.price
            )
            db.session.add(order_item)

    if total_amount == 0.0:
        db.session.rollback()
        flash("Order failed: Quantities must be greater than zero.", "danger")
        return redirect(url_for('main.new_order'))

    new_order_obj.total_amount = round(total_amount, 2)

    # If table is assigned, set table status to Occupied automatically
    if table_id:
        tbl = db.session.get(Table, table_id)
        if tbl:
            tbl.status = 'Occupied'

    db.session.commit()
    flash(f"Order #{order_code} for {customer_name} created successfully! Total: ${total_amount:.2f}", "success")
    return redirect(url_for('main.orders'))


@main_bp.route('/orders/<int:order_id>/status', methods=['POST'])
def update_order_status(order_id):
    """Update order status through lifecycle (Pending -> Preparing -> Ready -> Completed)."""
    order = db.session.get(Order, order_id)
    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for('main.orders'))

    new_status = request.form.get('status')
    valid_statuses = ['Pending', 'Preparing', 'In Kitchen', 'Ready', 'Completed', 'Served', 'Paid', 'Cancelled']

    if new_status not in valid_statuses:
        flash("Invalid order status requested.", "danger")
        return redirect(url_for('main.orders'))

    order.status = new_status
    db.session.commit()

    # Automatically synchronize table availability when order is completed or cancelled
    if order.table_id:
        update_table_occupancy(order.table_id)

    flash(f"Order {order.order_code} updated to status: {new_status}", "success")
    return redirect(url_for('main.orders'))


@main_bp.route('/orders/<int:order_id>/delete', methods=['POST'])
def delete_order(order_id):
    """Delete an order ticket."""
    order = db.session.get(Order, order_id)
    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for('main.orders'))

    tbl_id = order.table_id
    code = order.order_code
    db.session.delete(order)
    db.session.commit()

    if tbl_id:
        update_table_occupancy(tbl_id)

    flash(f"Order {code} removed.", "info")
    return redirect(url_for('main.orders'))


# ============================================================================
# 5. RESERVATION MANAGEMENT (CONFLICT PREVENTION & BOOKING)
# ============================================================================

@main_bp.route('/reservations')
def reservations():
    """Table Reservations & Guest Bookings."""
    reservations_list = Reservation.query.order_by(Reservation.reservation_date.desc(), Reservation.reservation_time.asc()).all()
    tables = Table.query.order_by(Table.table_number).all()
    available_tables = Table.query.filter_by(status='Available').all()

    pending_count = Reservation.query.filter_by(status='Pending').count()
    confirmed_count = Reservation.query.filter_by(status='Confirmed').count()
    cancelled_count = Reservation.query.filter_by(status='Cancelled').count()

    return render_template(
        'reservations.html',
        page_title='Reservations',
        active_page='reservations',
        reservations=reservations_list,
        tables=tables,
        available_tables=available_tables,
        pending_count=pending_count,
        confirmed_count=confirmed_count,
        cancelled_count=cancelled_count
    )


@main_bp.route('/reservations/add', methods=['POST'])
def add_reservation():
    """Create a new reservation with conflict detection."""
    guest_name = request.form.get('guest_name', '').strip()
    phone = request.form.get('phone', '').strip()
    reservation_date = request.form.get('reservation_date', '').strip()
    reservation_time = request.form.get('reservation_time', '').strip()
    party_size = request.form.get('party_size', 2, type=int)
    table_id = request.form.get('table_id', type=int)
    special_requests = request.form.get('special_requests', '').strip()
    status = request.form.get('status', 'Confirmed')

    if not guest_name or not phone or not reservation_date or not reservation_time:
        flash("Please complete all required fields (Name, Phone, Date, Time).", "danger")
        return redirect(url_for('main.reservations'))

    if party_size < 1:
        flash("Party size must be at least 1 guest.", "danger")
        return redirect(url_for('main.reservations'))

    # Conflict Prevention Check:
    # Ensure no conflicting booking on the same table, date and time
    if table_id:
        target_table = db.session.get(Table, table_id)
        if target_table:
            conflict = Reservation.query.filter(
                Reservation.table_id == table_id,
                Reservation.reservation_date == reservation_date,
                Reservation.reservation_time == reservation_time,
                Reservation.status.in_(['Confirmed', 'Pending'])
            ).first()

            if conflict:
                flash(
                    f"Reservation Conflict! Table '{target_table.table_number}' is already booked on {reservation_date} at {reservation_time} by {conflict.guest_name}. Please choose another table or time.",
                    "danger"
                )
                return redirect(url_for('main.reservations'))

    new_res = Reservation(
        guest_name=guest_name,
        phone=phone,
        reservation_date=reservation_date,
        reservation_time=reservation_time,
        party_size=party_size,
        table_id=table_id if table_id else None,
        special_requests=special_requests,
        status=status if status in ['Pending', 'Confirmed', 'Cancelled'] else 'Confirmed'
    )
    db.session.add(new_res)
    db.session.commit()

    flash(f"Reservation for {guest_name} on {reservation_date} at {reservation_time} saved successfully!", "success")
    return redirect(url_for('main.reservations'))


@main_bp.route('/reservations/<int:reservation_id>/status', methods=['POST'])
def update_reservation_status(reservation_id):
    """Update reservation status (Pending, Confirmed, Cancelled)."""
    res = db.session.get(Reservation, reservation_id)
    if not res:
        flash("Reservation not found.", "danger")
        return redirect(url_for('main.reservations'))

    new_status = request.form.get('status')
    if new_status in ['Pending', 'Confirmed', 'Cancelled', 'Seated']:
        res.status = new_status
        # If seated, mark table as Occupied
        if new_status == 'Seated' and res.table_id:
            tbl = db.session.get(Table, res.table_id)
            if tbl:
                tbl.status = 'Occupied'
        db.session.commit()
        flash(f"Reservation for {res.guest_name} updated to '{new_status}'.", "success")
    else:
        flash("Invalid status specified.", "danger")

    return redirect(url_for('main.reservations'))


@main_bp.route('/reservations/<int:reservation_id>/delete', methods=['POST'])
def delete_reservation(reservation_id):
    """Delete a reservation booking."""
    res = db.session.get(Reservation, reservation_id)
    if not res:
        flash("Reservation not found.", "danger")
        return redirect(url_for('main.reservations'))

    name = res.guest_name
    db.session.delete(res)
    db.session.commit()
    flash(f"Reservation for {name} deleted.", "info")
    return redirect(url_for('main.reservations'))


# ============================================================================
# 6. AUDITED ANALYTICS & SETTINGS
# ============================================================================

@main_bp.route('/analytics')
def analytics():
    """Manager & Executive Restaurant Analytics Dashboard."""
    start_str = request.args.get('start_date')
    end_str = request.args.get('end_date')

    start_dt, end_dt, start_date_fmt, end_date_fmt = parse_date_range(start_str, end_str)

    # 1. Performance KPIs
    kpis = get_performance_kpis(start_dt, end_dt)

    # 2. Peak Hours & Footfall Distribution
    peak_data = get_peak_hours_analysis(start_dt, end_dt)

    # 3. Table Performance & Utilization
    table_perf = get_table_performance()

    # 4. Staff Performance & Shift Activity
    staff_perf = get_staff_performance()

    # 5. ML Demand Forecasts & Model Metrics
    model_metrics = get_model_metrics()
    today_forecast = get_day_forecast()
    weekly_forecast = get_weekly_forecast(start_dt)
    dish_forecast = get_menu_demand_forecast(today_forecast['total_orders'])

    # 6. Weekly Manager Report & Actionable Insights
    weekly_report = get_weekly_manager_report(start_dt, end_dt)

    # Category breakdown & top items from real database
    category_breakdown = (
        db.session.query(
            Category.name,
            func.sum(OrderItem.quantity * OrderItem.unit_price).label('cat_revenue'),
            func.sum(OrderItem.quantity).label('cat_qty')
        )
        .join(MenuItem, MenuItem.category_id == Category.id)
        .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)
        .group_by(Category.id, Category.name)
        .all()
    )

    top_items = (
        db.session.query(
            MenuItem.name,
            MenuItem.price,
            func.sum(OrderItem.quantity).label('units_sold'),
            func.sum(OrderItem.quantity * OrderItem.unit_price).label('item_revenue')
        )
        .join(OrderItem, MenuItem.id == OrderItem.menu_item_id)
        .group_by(MenuItem.id, MenuItem.name, MenuItem.price)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(6)
        .all()
    )

    return render_template(
        'analytics.html',
        page_title='Manager Analytics & Insights',
        active_page='analytics',
        start_date=start_date_fmt,
        end_date=end_date_fmt,
        kpis=kpis,
        peak=peak_data,
        table_perf=table_perf,
        staff_perf=staff_perf,
        model_metrics=model_metrics,
        today_forecast=today_forecast,
        weekly_forecast=weekly_forecast,
        dish_forecast=dish_forecast,
        weekly_report=weekly_report,
        category_breakdown=category_breakdown,
        top_items=top_items
    )


@main_bp.route('/analytics/export/csv')
def export_analytics_csv():
    """Download audited restaurant analytics as CSV."""
    start_str = request.args.get('start_date')
    end_str = request.args.get('end_date')

    start_dt, end_dt, start_fmt, end_fmt = parse_date_range(start_str, end_str)
    csv_content = generate_analytics_csv(start_dt, end_dt)

    filename = f"resto_analytics_report_{start_fmt}_to_{end_fmt}.csv"
    return Response(
        csv_content,
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@main_bp.route('/analytics/export/powerbi', methods=['GET', 'POST'])
def export_powerbi_route():
    """Trigger generation of clean dimensional & fact CSV datasets for Power BI Desktop."""
    from app.powerbi_exporter import export_all_powerbi_datasets
    try:
        results, output_dir = export_all_powerbi_datasets()
        count_summary = ", ".join([f"{k} ({v})" for k, v in results.items()])
        flash(f"Power BI Datasets successfully refreshed in power_bi_data/: {count_summary}", "success")
        if request.is_json:
            return jsonify({'success': True, 'datasets': results, 'directory': output_dir})
    except Exception as e:
        flash(f"Error exporting Power BI datasets: {str(e)}", "danger")
        if request.is_json:
            return jsonify({'success': False, 'error': str(e)}), 500

    return redirect(url_for('main.analytics'))


@main_bp.route('/settings')
def settings():
    """Restaurant Configuration & System Status."""
    import sys
    from importlib.metadata import version
    from flask import current_app

    dialect = db.engine.dialect.name
    engine_label = 'PostgreSQL' if 'postgres' in dialect.lower() else 'SQLite'
    db_name = db.engine.url.database or 'restaurant.db'
    is_prod = current_app.config.get('IS_PRODUCTION', False)

    system_info = {
        'python_version': sys.version.split(' ')[0],
        'flask_version': version('flask'),
        'database_engine': engine_label,
        'database_file': db_name if engine_label == 'PostgreSQL' else 'instance/restaurant.db',
        'server_mode': 'Production Cloud (WSGI)' if is_prod else 'Local Development',
        'timezone': 'UTC (Standardized)'
    }

    return render_template(
        'settings.html',
        page_title='Settings',
        active_page='settings',
        system_info=system_info
    )

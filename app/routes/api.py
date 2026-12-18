from flask import Blueprint, request, jsonify
from app.models import db, Table, MenuItem, Order, Reservation

api_bp = Blueprint('api', __name__)

@api_bp.route('/tables/<int:table_id>/status', methods=['POST'])
def update_table_status(table_id):
    """Update dining table status (Available, Occupied, Reserved)."""
    table = db.session.get(Table, table_id)
    if not table:
        return jsonify({'success': False, 'error': 'Table not found'}), 404
    data = request.get_json(silent=True) or {}
    new_status = data.get('status')
    
    if new_status in ['Available', 'Occupied', 'Reserved']:
        table.status = new_status
        db.session.commit()
        return jsonify({'success': True, 'table': table.to_dict()})
    
    return jsonify({'success': False, 'error': 'Invalid status'}), 400


@api_bp.route('/orders/<int:order_id>/status', methods=['POST'])
def update_order_status(order_id):
    """Update order kitchen status and synchronize table occupancy."""
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({'success': False, 'error': 'Order not found'}), 404
    data = request.get_json(silent=True) or {}
    new_status = data.get('status')

    valid_statuses = ['Pending', 'Preparing', 'In Kitchen', 'Cooking', 'Ready', 'Completed', 'Served', 'Paid', 'Cancelled']
    if new_status in valid_statuses:
        order.status = new_status
        db.session.commit()

        # If order completed/paid/cancelled, update table status
        if order.table_id and new_status in ['Completed', 'Paid', 'Cancelled']:
            active_orders = Order.query.filter(
                Order.table_id == order.table_id,
                Order.id != order.id,
                Order.status.in_(['Pending', 'Preparing', 'In Kitchen', 'Cooking', 'Ready'])
            ).count()
            if active_orders == 0 and order.table:
                order.table.status = 'Available'
                db.session.commit()

        return jsonify({'success': True, 'order': order.to_dict()})

    return jsonify({'success': False, 'error': 'Invalid status'}), 400


@api_bp.route('/menu/<int:item_id>/toggle', methods=['POST'])
def toggle_menu_item(item_id):
    """Toggle menu item availability."""
    item = db.session.get(MenuItem, item_id)
    if not item:
        return jsonify({'success': False, 'error': 'Item not found'}), 404
    item.is_available = not item.is_available
    db.session.commit()
    return jsonify({'success': True, 'item': item.to_dict()})


@api_bp.route('/reservations/new', methods=['POST'])
def create_reservation():
    """Create a new guest table reservation with conflict detection."""
    data = request.get_json(silent=True) or {}
    guest_name = data.get('guest_name', '').strip()
    phone = data.get('phone', '').strip()
    party_size = data.get('party_size', 2)
    reservation_date = data.get('reservation_date', '').strip()
    reservation_time = data.get('reservation_time', '').strip()
    table_id = data.get('table_id')

    if not (guest_name and phone and reservation_date and reservation_time):
        return jsonify({'success': False, 'error': 'Missing required fields'}), 400

    # Conflict check
    if table_id:
        conflict = Reservation.query.filter(
            Reservation.table_id == table_id,
            Reservation.reservation_date == reservation_date,
            Reservation.reservation_time == reservation_time,
            Reservation.status.in_(['Pending', 'Confirmed'])
        ).first()

        if conflict:
            return jsonify({
                'success': False,
                'error': f"Conflict: Table is already reserved on {reservation_date} at {reservation_time}."
            }), 409

    reservation = Reservation(
        guest_name=guest_name,
        phone=phone,
        party_size=int(party_size),
        reservation_date=reservation_date,
        reservation_time=reservation_time,
        table_id=table_id if table_id else None,
        special_requests=data.get('special_requests', ''),
        status='Confirmed'
    )
    db.session.add(reservation)
    db.session.commit()

    return jsonify({'success': True, 'reservation': reservation.to_dict()})

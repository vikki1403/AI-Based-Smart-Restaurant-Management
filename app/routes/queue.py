from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from app.models import db, Table, QueueEntry, StaffActivity
from app.ml.queue_estimator import estimate_waiting_time, get_best_available_table

queue_bp = Blueprint('queue', __name__)

@queue_bp.route('/queue')
def queue_dashboard():
    """Smart Queue & Customer Waitlist Management Console."""
    now = datetime.utcnow()

    # Active Queue entries
    queue_entries = QueueEntry.query.order_by(
        QueueEntry.status.desc(),  # Waiting / Notified first
        QueueEntry.arrival_time.asc()
    ).all()

    # Available tables strictly filtered to status='Available'
    available_tables = Table.query.filter_by(status='Available').order_by(Table.capacity.asc()).all()

    # Aggregate counts
    waiting_count = QueueEntry.query.filter_by(status='Waiting').count()
    notified_count = QueueEntry.query.filter_by(status='Notified').count()
    seated_count = QueueEntry.query.filter_by(status='Seated').count()
    cancelled_count = QueueEntry.query.filter_by(status='Cancelled').count()
    queue_length = waiting_count + notified_count

    # Calculate average actual waiting time for seated entries today
    today_start = datetime(now.year, now.month, now.day)
    seated_today = QueueEntry.query.filter(
        QueueEntry.status == 'Seated',
        QueueEntry.seated_at >= today_start
    ).all()

    if seated_today:
        avg_wait = sum(int((s.seated_at - s.arrival_time).total_seconds() / 60) for s in seated_today) / len(seated_today)
        avg_wait_minutes = round(avg_wait, 1)
    else:
        avg_wait_minutes = 12.0  # Baseline average

    # Next customer to be seated (first Waiting or Notified customer)
    next_customer = QueueEntry.query.filter(
        QueueEntry.status.in_(['Waiting', 'Notified'])
    ).order_by(QueueEntry.arrival_time.asc()).first()

    # Enhance each waiting entry with live dynamic wait estimation and table matching
    entries_data = []
    for entry in queue_entries:
        est = estimate_waiting_time(entry.party_size, exclude_entry_id=entry.id)
        elapsed_min = int((now - entry.arrival_time).total_seconds() / 60)

        # Smart recommended table (only if matching capacity and Available)
        rec_table = get_best_available_table(entry.party_size)

        entries_data.append({
            'entry': entry,
            'elapsed_min': elapsed_min,
            'live_estimate': est,
            'recommended_table': rec_table
        })

    return render_template(
        'queue.html',
        page_title='Smart Queue Management',
        active_page='queue',
        entries_data=entries_data,
        available_tables=available_tables,
        waiting_count=waiting_count,
        notified_count=notified_count,
        seated_count=seated_count,
        cancelled_count=cancelled_count,
        queue_length=queue_length,
        avg_wait_minutes=avg_wait_minutes,
        next_customer=next_customer
    )


@queue_bp.route('/queue/add', methods=['POST'])
def add_to_queue():
    """Add a walk-in customer to the waiting list with unique ticket number."""
    customer_name = request.form.get('customer_name', '').strip()
    phone = request.form.get('phone', '').strip()
    party_size = request.form.get('party_size', 2, type=int)
    notes = request.form.get('notes', '').strip()

    if not customer_name:
        flash("Customer name is required.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    if party_size < 1:
        flash("Party size must be at least 1 guest.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    # Generate sequential unique queue ticket number (e.g. Q-101, Q-102)
    last_entry = QueueEntry.query.order_by(QueueEntry.id.desc()).first()
    next_num = (last_entry.id + 101) if last_entry else 101
    queue_number = f"Q-{next_num:03d}"
    while QueueEntry.query.filter_by(queue_number=queue_number).first():
        next_num += 1
        queue_number = f"Q-{next_num:03d}"

    # Calculate initial estimated wait time
    est = estimate_waiting_time(party_size)
    estimated_wait = est['estimated_wait_minutes']

    new_entry = QueueEntry(
        queue_number=queue_number,
        customer_name=customer_name,
        phone=phone if phone else None,
        party_size=party_size,
        status='Waiting',
        estimated_wait_minutes=estimated_wait,
        notes=notes
    )
    db.session.add(new_entry)

    # Log staff activity
    act = StaffActivity(
        action_type='Queue Added',
        details=f"Customer {customer_name} added to waitlist as Ticket #{queue_number} ({party_size} guests, Est. wait: {estimated_wait}m)"
    )
    db.session.add(act)
    db.session.commit()

    flash(f"Ticket #{queue_number} issued for {customer_name} (Party of {party_size}). Estimated wait: {estimated_wait} minutes.", "success")
    return redirect(url_for('queue.queue_dashboard'))


@queue_bp.route('/queue/<int:entry_id>/notify', methods=['POST'])
def notify_customer(entry_id):
    """Mark a waiting customer as notified (ready to be seated)."""
    entry = db.session.get(QueueEntry, entry_id)
    if not entry:
        flash("Queue entry not found.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    entry.status = 'Notified'
    entry.notified_at = datetime.utcnow()

    act = StaffActivity(
        action_type='Customer Notified',
        details=f"Notification recorded for Ticket #{entry.queue_number} ({entry.customer_name}). Table ready."
    )
    db.session.add(act)
    db.session.commit()

    flash(f"Customer {entry.customer_name} (#{entry.queue_number}) marked as NOTIFIED. Ready for seating.", "info")
    return redirect(url_for('queue.queue_dashboard'))


@queue_bp.route('/queue/<int:entry_id>/seat', methods=['POST'])
def seat_customer(entry_id):
    """
    Assign table and seat customer from waitlist.
    Integrates with Computer Vision table monitoring module.
    """
    entry = db.session.get(QueueEntry, entry_id)
    if not entry:
        flash("Queue entry not found.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    table_id = request.form.get('table_id', type=int)
    if not table_id:
        flash("Please select a table to seat the customer.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    table = db.session.get(Table, table_id)
    if not table:
        flash("Selected table does not exist.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    # Strict Table Availability Check:
    # Must NOT be Occupied, Reserved, or Needs Cleaning!
    if table.status != 'Available':
        flash(f"Cannot assign Table {table.table_number}: Current status is '{table.status}'. Only 'Available' tables can be assigned.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    # Capacity check warning
    if table.capacity < entry.party_size:
        flash(f"Cannot seat {entry.party_size} guests at Table {table.table_number} (Capacity: {table.capacity}). Please choose a larger table.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    # Update Queue Entry
    entry.status = 'Seated'
    entry.seated_at = datetime.utcnow()
    entry.assigned_table_id = table.id

    # Update Table status to Occupied and start seated timer
    table.status = 'Occupied'
    table.seated_at = datetime.utcnow()
    table.vacated_at = None

    # Log Staff Activity
    act = StaffActivity(
        table_id=table.id,
        action_type='Queue Seated',
        details=f"Customer {entry.customer_name} (#{entry.queue_number}) seated at Table {table.table_number}."
    )
    db.session.add(act)
    db.session.commit()

    flash(f"Customer {entry.customer_name} (#{entry.queue_number}) seated successfully at Table {table.table_number}!", "success")
    return redirect(url_for('queue.queue_dashboard'))


@queue_bp.route('/queue/<int:entry_id>/status', methods=['POST'])
def update_queue_status(entry_id):
    """Update queue status manually (Waiting, Notified, Seated, Cancelled)."""
    entry = db.session.get(QueueEntry, entry_id)
    if not entry:
        flash("Queue entry not found.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    new_status = request.form.get('status')
    if new_status in ['Waiting', 'Notified', 'Seated', 'Cancelled']:
        entry.status = new_status
        if new_status == 'Seated' and not entry.seated_at:
            entry.seated_at = datetime.utcnow()
        elif new_status == 'Notified' and not entry.notified_at:
            entry.notified_at = datetime.utcnow()
        db.session.commit()
        flash(f"Ticket #{entry.queue_number} status updated to '{new_status}'.", "success")
    else:
        flash("Invalid status specified.", "danger")

    return redirect(url_for('queue.queue_dashboard'))


@queue_bp.route('/queue/<int:entry_id>/delete', methods=['POST'])
def delete_queue_entry(entry_id):
    """Remove customer from queue."""
    entry = db.session.get(QueueEntry, entry_id)
    if not entry:
        flash("Queue entry not found.", "danger")
        return redirect(url_for('queue.queue_dashboard'))

    num = entry.queue_number
    name = entry.customer_name
    db.session.delete(entry)
    db.session.commit()

    flash(f"Ticket #{num} ({name}) removed from waitlist.", "info")
    return redirect(url_for('queue.queue_dashboard'))


@queue_bp.route('/api/queue/estimate')
def api_queue_estimate():
    """API endpoint to get real-time wait estimation and recommended table for a given party size."""
    party_size = request.args.get('party_size', 2, type=int)
    est = estimate_waiting_time(party_size)

    rec_table_data = None
    if est.get('recommended_table'):
        t = est['recommended_table']
        rec_table_data = {
            'id': t.id,
            'table_number': t.table_number,
            'capacity': t.capacity,
            'zone': t.zone,
            'status': t.status
        }

    return jsonify({
        'party_size': party_size,
        'estimated_wait_minutes': est['estimated_wait_minutes'],
        'queue_position': est['queue_position'],
        'estimated_seating_time': est['estimated_seating_time'],
        'expected_next_table': est['expected_next_table'],
        'is_immediate': est['is_immediate'],
        'method': est['method'],
        'recommended_table': rec_table_data
    })


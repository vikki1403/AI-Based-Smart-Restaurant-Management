import os
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, Response, current_app
from werkzeug.utils import secure_filename
from app.models import db, Table, StaffMember, StaffActivity
from app.cv.monitor import vision_monitor

vision_bp = Blueprint('vision', __name__)

# Configurable alert thresholds (in seconds)
WAIT_ALERT_THRESHOLD_SECONDS = 300   # 5 minutes
CLEANING_ALERT_THRESHOLD_SECONDS = 600  # 10 minutes

@vision_bp.route('/vision')
def monitoring_dashboard():
    """Smart Table Monitoring & Computer Vision Dashboard."""
    # Ensure background monitor has app context and is running
    if not vision_monitor.running:
        vision_monitor.app = current_app._get_current_object()
        vision_monitor.start()

    tables = Table.query.order_by(Table.table_number).all()
    staff_members = StaffMember.query.order_by(StaffMember.name).all()
    recent_activities = StaffActivity.query.order_by(StaffActivity.timestamp.desc()).limit(10).all()

    # Aggregate counts
    total_tables = len(tables)
    available_tables = sum(1 for t in tables if t.status == 'Available')
    occupied_tables = sum(1 for t in tables if t.status == 'Occupied')
    cleaning_tables = sum(1 for t in tables if t.status == 'Needs Cleaning')
    reserved_tables = sum(1 for t in tables if t.status == 'Reserved')

    # Active alerts
    now = datetime.utcnow()
    service_alerts = []
    cleaning_alerts = []

    for t in tables:
        # 5-minute waiter response alert
        if t.service_status == 'Requested' and t.service_requested_at:
            elapsed = int((now - t.service_requested_at).total_seconds())
            if elapsed >= WAIT_ALERT_THRESHOLD_SECONDS:
                service_alerts.append({
                    'table_number': t.table_number,
                    'wait_seconds': elapsed,
                    'wait_minutes': round(elapsed / 60, 1)
                })

        # Cleaning delay alert
        if t.status == 'Needs Cleaning' and t.vacated_at:
            elapsed = int((now - t.vacated_at).total_seconds())
            if elapsed >= CLEANING_ALERT_THRESHOLD_SECONDS:
                cleaning_alerts.append({
                    'table_number': t.table_number,
                    'cleaning_seconds': elapsed,
                    'cleaning_minutes': round(elapsed / 60, 1)
                })

    active_service_requests = sum(1 for t in tables if t.service_status == 'Requested')

    return render_template(
        'vision_monitor.html',
        page_title='Smart Table Monitoring',
        active_page='vision',
        tables=tables,
        staff_members=staff_members,
        recent_activities=recent_activities,
        total_tables=total_tables,
        available_tables=available_tables,
        occupied_tables=occupied_tables,
        cleaning_tables=cleaning_tables,
        reserved_tables=reserved_tables,
        active_service_requests=active_service_requests,
        service_alerts=service_alerts,
        cleaning_alerts=cleaning_alerts,
        current_source=vision_monitor.source_type,
        wait_threshold=WAIT_ALERT_THRESHOLD_SECONDS,
        clean_threshold=CLEANING_ALERT_THRESHOLD_SECONDS
    )


@vision_bp.route('/vision/video_feed')
def video_feed():
    """Video streaming route yielding multipart MJPEG frames from OpenCV."""
    if not vision_monitor.running:
        vision_monitor.app = current_app._get_current_object()
        vision_monitor.start()

    return Response(
        vision_monitor.generate_mjpeg_stream(),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


@vision_bp.route('/vision/service_request/<int:table_id>', methods=['POST'])
def request_service(table_id):
    """Customer triggers Waiter Service Request for an occupied table."""
    table = db.session.get(Table, table_id)
    if not table:
        return jsonify({'success': False, 'error': 'Table not found'}), 404

    table.service_requested_at = datetime.utcnow()
    table.service_status = 'Requested'

    # Log activity
    act = StaffActivity(
        table_id=table.id,
        action_type='Service Requested',
        details=f"Customer pressed Service Call button at Table {table.table_number}"
    )
    db.session.add(act)
    db.session.commit()

    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({'success': True, 'table': table.to_dict()})
    flash(f"Service request triggered for Table {table.table_number}. 5-minute staff countdown started!", "warning")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/attend_service/<int:table_id>', methods=['POST'])
def attend_service(table_id):
    """Staff arrives at table and resolves service request."""
    table = db.session.get(Table, table_id)
    if not table:
        return jsonify({'success': False, 'error': 'Table not found'}), 404

    staff_id = request.form.get('staff_id', type=int) or (request.get_json(silent=True) or {}).get('staff_id')
    staff = db.session.get(StaffMember, staff_id) if staff_id else None

    # Calculate wait time before clearing
    wait_time = int((datetime.utcnow() - table.service_requested_at).total_seconds()) if table.service_requested_at else 0
    table.service_status = 'None'
    table.service_requested_at = None

    staff_name = staff.name if staff else "Floor Server"
    act = StaffActivity(
        staff_id=staff.id if staff else None,
        table_id=table.id,
        action_type='Service Attended',
        details=f"{staff_name} attended service request at Table {table.table_number} (Response time: {wait_time}s)"
    )
    db.session.add(act)
    db.session.commit()

    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({'success': True, 'table': table.to_dict()})
    flash(f"Service completed at Table {table.table_number} by {staff_name}. Response time: {wait_time}s.", "success")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/customer_left/<int:table_id>', methods=['POST'])
def customer_left(table_id):
    """Customer vacates table (via CV trigger or staff button) -> status becomes 'Needs Cleaning'."""
    table = db.session.get(Table, table_id)
    if not table:
        return jsonify({'success': False, 'error': 'Table not found'}), 404

    table.status = 'Needs Cleaning'
    table.vacated_at = datetime.utcnow()
    table.seated_at = None
    table.service_status = 'None'
    table.service_requested_at = None

    # Update CV simulation state if running
    vision_monitor.sim_occupied_tables[table.table_number] = False

    act = StaffActivity(
        table_id=table.id,
        action_type='Table Vacated',
        details=f"Guests departed Table {table.table_number}. Table marked for sanitation/cleaning."
    )
    db.session.add(act)
    db.session.commit()

    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({'success': True, 'table': table.to_dict()})
    flash(f"Table {table.table_number} marked as 'Needs Cleaning'. Sanitation timer started.", "info")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/mark_cleaned/<int:table_id>', methods=['POST'])
def mark_cleaned(table_id):
    """Staff confirms table has been cleaned and sanitized -> status becomes 'Available'."""
    table = db.session.get(Table, table_id)
    if not table:
        return jsonify({'success': False, 'error': 'Table not found'}), 404

    staff_id = request.form.get('staff_id', type=int) or (request.get_json(silent=True) or {}).get('staff_id')
    staff = db.session.get(StaffMember, staff_id) if staff_id else None
    staff_name = staff.name if staff else "Sanitation Staff"

    table.status = 'Available'
    table.vacated_at = None

    act = StaffActivity(
        staff_id=staff.id if staff else None,
        table_id=table.id,
        action_type='Table Cleaned',
        details=f"{staff_name} completed sanitization & reset for Table {table.table_number}."
    )
    db.session.add(act)
    db.session.commit()

    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({'success': True, 'table': table.to_dict()})
    flash(f"Table {table.table_number} cleaned by {staff_name} and returned to Available pool!", "success")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/seat_customers/<int:table_id>', methods=['POST'])
def seat_customers(table_id):
    """Customer sits down (via CV detection or host button) -> status becomes 'Occupied'."""
    table = db.session.get(Table, table_id)
    if not table:
        return jsonify({'success': False, 'error': 'Table not found'}), 404

    table.status = 'Occupied'
    table.seated_at = datetime.utcnow()
    table.vacated_at = None

    vision_monitor.sim_occupied_tables[table.table_number] = True

    act = StaffActivity(
        table_id=table.id,
        action_type='Guests Seated',
        details=f"Guests seated at Table {table.table_number}. Occupancy timer started."
    )
    db.session.add(act)
    db.session.commit()

    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({'success': True, 'table': table.to_dict()})
    flash(f"Table {table.table_number} marked as Occupied. Seated timer running.", "success")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/staff/checkin', methods=['POST'])
def staff_checkin():
    """Manual staff member check-in."""
    staff_id = request.form.get('staff_id', type=int)
    staff = db.session.get(StaffMember, staff_id)
    if not staff:
        flash("Staff member not found.", "danger")
        return redirect(url_for('vision.monitoring_dashboard'))

    staff.is_checked_in = True
    staff.last_check_in = datetime.utcnow()

    act = StaffActivity(
        staff_id=staff.id,
        action_type='Check-In',
        details=f"{staff.name} ({staff.role}) signed on duty."
    )
    db.session.add(act)
    db.session.commit()

    flash(f"{staff.name} is now checked in on duty.", "success")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/staff/checkout', methods=['POST'])
def staff_checkout():
    """Manual staff member check-out."""
    staff_id = request.form.get('staff_id', type=int)
    staff = db.session.get(StaffMember, staff_id)
    if not staff:
        flash("Staff member not found.", "danger")
        return redirect(url_for('vision.monitoring_dashboard'))

    staff.is_checked_in = False
    staff.last_check_out = datetime.utcnow()

    act = StaffActivity(
        staff_id=staff.id,
        action_type='Check-Out',
        details=f"{staff.name} ({staff.role}) signed off duty."
    )
    db.session.add(act)
    db.session.commit()

    flash(f"{staff.name} checked out successfully.", "info")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/configure_source', methods=['POST'])
def configure_source():
    """Configure video input source: webcam, uploaded video, or simulation."""
    source_type = request.form.get('source_type', 'simulation')
    video_file = request.files.get('video_file')
    video_path = None

    if source_type == 'video' and video_file and video_file.filename:
        safe_name = secure_filename(video_file.filename)
        allowed_exts = {'.mp4', '.avi', '.mov', '.mkv', '.webm'}
        _, ext = os.path.splitext(safe_name.lower())
        if not safe_name or ext not in allowed_exts:
            flash("Invalid video file format. Allowed formats: MP4, AVI, MOV, MKV, WEBM.", "danger")
            return redirect(url_for('vision.monitoring_dashboard'))
        upload_dir = os.path.join(current_app.instance_path, 'uploads')
        os.makedirs(upload_dir, exist_ok=True)
        video_path = os.path.join(upload_dir, safe_name)
        video_file.save(video_path)

    vision_monitor.set_source(source_type, video_path)
    flash(f"Computer Vision source set to: {source_type.upper()}", "success")
    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/vision/configure_roi', methods=['POST'])
def configure_roi():
    """Update ROI bounding box for a dining table."""
    table_id = request.form.get('table_id', type=int)
    table = db.session.get(Table, table_id)
    if not table:
        flash("Table not found.", "danger")
        return redirect(url_for('vision.monitoring_dashboard'))

    try:
        table.roi_x = float(request.form.get('roi_x', 0.0))
        table.roi_y = float(request.form.get('roi_y', 0.0))
        table.roi_w = float(request.form.get('roi_w', 0.3))
        table.roi_h = float(request.form.get('roi_h', 0.3))
        db.session.commit()
        flash(f"ROI coordinates saved for Table {table.table_number}.", "success")
    except ValueError:
        flash("Invalid ROI coordinate values provided.", "danger")

    return redirect(url_for('vision.monitoring_dashboard'))


@vision_bp.route('/api/vision/status')
def api_vision_status():
    """REST API endpoint returning live occupancy timers, active alerts, and table stats."""
    tables = Table.query.all()
    now = datetime.utcnow()
    tables_list = []
    service_alerts = []
    cleaning_alerts = []

    for t in tables:
        d = t.to_dict()
        tables_list.append(d)

        if d['is_service_alert']:
            service_alerts.append({
                'table_number': t.table_number,
                'wait_seconds': d['service_wait_seconds'],
                'wait_minutes': round(d['service_wait_seconds'] / 60, 1)
            })

        if d['is_cleaning_alert']:
            cleaning_alerts.append({
                'table_number': t.table_number,
                'cleaning_seconds': d['vacated_seconds'],
                'cleaning_minutes': round(d['vacated_seconds'] / 60, 1)
            })

    return jsonify({
        'tables': tables_list,
        'service_alerts': service_alerts,
        'cleaning_alerts': cleaning_alerts,
        'total_tables': len(tables),
        'available': sum(1 for t in tables if t.status == 'Available'),
        'occupied': sum(1 for t in tables if t.status == 'Occupied'),
        'needs_cleaning': sum(1 for t in tables if t.status == 'Needs Cleaning'),
        'active_requests': sum(1 for t in tables if t.service_status == 'Requested'),
        'timestamp': now.strftime('%H:%M:%S')
    })


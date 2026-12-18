from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class Table(db.Model):
    """Restaurant dining table entity with Computer Vision tracking fields."""
    __tablename__ = 'restaurant_table'

    id = db.Column(db.Integer, primary_key=True)
    table_number = db.Column(db.String(20), unique=True, nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=4)
    zone = db.Column(db.String(50), nullable=False, default='Main Dining')
    status = db.Column(db.String(30), nullable=False, default='Available')  # Available, Occupied, Reserved, Needs Cleaning
    qr_code_id = db.Column(db.String(50), nullable=True)

    # Computer Vision & Smart Monitoring Timers
    seated_at = db.Column(db.DateTime, nullable=True)
    vacated_at = db.Column(db.DateTime, nullable=True)
    service_requested_at = db.Column(db.DateTime, nullable=True)
    service_status = db.Column(db.String(30), nullable=False, default='None')  # None, Requested, Attended

    # Region of Interest (ROI) Coordinates for Computer Vision (x, y, w, h normalized 0.0 - 1.0 or pixels)
    roi_x = db.Column(db.Float, default=0.0)
    roi_y = db.Column(db.Float, default=0.0)
    roi_w = db.Column(db.Float, default=0.0)
    roi_h = db.Column(db.Float, default=0.0)

    def to_dict(self):
        now = datetime.utcnow()
        seated_seconds = int((now - self.seated_at).total_seconds()) if (self.status == 'Occupied' and self.seated_at) else 0
        vacated_seconds = int((now - self.vacated_at).total_seconds()) if (self.status == 'Needs Cleaning' and self.vacated_at) else 0
        service_wait_seconds = int((now - self.service_requested_at).total_seconds()) if (self.service_status == 'Requested' and self.service_requested_at) else 0

        return {
            'id': self.id,
            'table_number': self.table_number,
            'capacity': self.capacity,
            'zone': self.zone,
            'status': self.status,
            'service_status': self.service_status,
            'seated_seconds': seated_seconds,
            'vacated_seconds': vacated_seconds,
            'service_wait_seconds': service_wait_seconds,
            'is_service_alert': service_wait_seconds >= 300, # 5 minutes default
            'is_cleaning_alert': vacated_seconds >= 600,     # 10 minutes default
            'roi': {
                'x': self.roi_x,
                'y': self.roi_y,
                'w': self.roi_w,
                'h': self.roi_h
            }
        }


class StaffMember(db.Model):
    """Restaurant service and cleaning staff."""
    __tablename__ = 'staff_member'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(50), nullable=False, default='Server')  # Server, Head Waiter, Busser, Host
    is_checked_in = db.Column(db.Boolean, nullable=False, default=False)
    last_check_in = db.Column(db.DateTime, nullable=True)
    last_check_out = db.Column(db.DateTime, nullable=True)

    activities = db.relationship('StaffActivity', backref='staff', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'role': self.role,
            'is_checked_in': self.is_checked_in,
            'last_check_in': self.last_check_in.strftime('%H:%M • %b %d') if self.last_check_in else 'Never',
            'last_check_out': self.last_check_out.strftime('%H:%M • %b %d') if self.last_check_out else 'Never'
        }


class StaffActivity(db.Model):
    """Log of manual staff check-in, service attendance, and table cleaning."""
    __tablename__ = 'staff_activity'

    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff_member.id'), nullable=True)
    table_id = db.Column(db.Integer, db.ForeignKey('restaurant_table.id'), nullable=True)
    action_type = db.Column(db.String(50), nullable=False)  # Check-In, Check-Out, Service Response, Table Cleaning
    details = db.Column(db.String(255), nullable=True)
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    table = db.relationship('Table', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'staff_name': self.staff.name if self.staff else 'System Staff',
            'table_number': self.table.table_number if self.table else 'Floor',
            'action_type': self.action_type,
            'details': self.details,
            'time_str': self.timestamp.strftime('%H:%M:%S • %b %d')
        }


class Category(db.Model):
    """Menu category (Starters, Mains, Desserts, Cocktails, etc.)."""
    __tablename__ = 'category'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    icon = db.Column(db.String(50), nullable=False, default='bi-cup-hot')

    items = db.relationship('MenuItem', backref='category', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'icon': self.icon,
            'item_count': len(self.items)
        }


class MenuItem(db.Model):
    """Individual food or beverage offering."""
    __tablename__ = 'menu_item'

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Float, nullable=False)
    preparation_time = db.Column(db.Integer, nullable=False, default=15)
    is_available = db.Column(db.Boolean, nullable=False, default=True)
    is_chef_special = db.Column(db.Boolean, nullable=False, default=False)
    calories = db.Column(db.Integer, nullable=True)
    cost_price = db.Column(db.Float, nullable=True)  # Optional ingredient/wholesale cost
    dietary_type = db.Column(db.String(50), nullable=True, default='Standard')  # Vegetarian, Chef Special, Seafood, Prime Cut, Beverage

    def to_dict(self):
        return {
            'id': self.id,
            'category_id': self.category_id,
            'category_name': self.category.name if self.category else '',
            'name': self.name,
            'description': self.description,
            'price': self.price,
            'cost_price': self.cost_price,
            'dietary_type': self.dietary_type or 'Standard',
            'preparation_time': self.preparation_time,
            'is_available': self.is_available,
            'is_chef_special': self.is_chef_special,
            'calories': self.calories
        }


class Order(db.Model):
    """Customer dining or takeaway order."""
    __tablename__ = 'restaurant_order'

    id = db.Column(db.Integer, primary_key=True)
    order_code = db.Column(db.String(20), unique=True, nullable=False)
    table_id = db.Column(db.Integer, db.ForeignKey('restaurant_table.id'), nullable=True)
    order_type = db.Column(db.String(30), nullable=False, default='Dine-In')
    status = db.Column(db.String(30), nullable=False, default='Pending')
    customer_name = db.Column(db.String(100), nullable=False, default='Guest')
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    total_amount = db.Column(db.Float, nullable=False, default=0.0)
    notes = db.Column(db.String(255), nullable=True)

    table = db.relationship('Table', backref=db.backref('orders', lazy=True))
    items = db.relationship('OrderItem', backref='order', cascade='all, delete-orphan', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'order_code': self.order_code,
            'table_number': self.table.table_number if self.table else 'Takeaway',
            'order_type': self.order_type,
            'status': self.status,
            'customer_name': self.customer_name,
            'created_at': self.created_at.strftime('%H:%M'),
            'total_amount': self.total_amount,
            'item_count': sum(item.quantity for item in self.items)
        }


class OrderItem(db.Model):
    """Item row inside an order."""
    __tablename__ = 'order_item'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('restaurant_order.id'), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_item.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Float, nullable=False)
    notes = db.Column(db.String(255), nullable=True)

    menu_item = db.relationship('MenuItem', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'item_name': self.menu_item.name if self.menu_item else 'Item',
            'quantity': self.quantity,
            'unit_price': self.unit_price,
            'subtotal': self.quantity * self.unit_price
        }


class Reservation(db.Model):
    """Table reservation booking."""
    __tablename__ = 'reservation'

    id = db.Column(db.Integer, primary_key=True)
    guest_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    party_size = db.Column(db.Integer, nullable=False, default=2)
    reservation_date = db.Column(db.String(20), nullable=False)
    reservation_time = db.Column(db.String(20), nullable=False)
    table_id = db.Column(db.Integer, db.ForeignKey('restaurant_table.id'), nullable=True)
    status = db.Column(db.String(30), nullable=False, default='Confirmed')
    special_requests = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    table = db.relationship('Table', backref=db.backref('reservations', lazy=True))

    def to_dict(self):
        return {
            'id': self.id,
            'guest_name': self.guest_name,
            'phone': self.phone,
            'party_size': self.party_size,
            'reservation_date': self.reservation_date,
            'reservation_time': self.reservation_time,
            'table_number': self.table.table_number if self.table else 'Unassigned',
            'status': self.status
        }


class QueueEntry(db.Model):
    """Customer waitlist / smart queue entity."""
    __tablename__ = 'customer_queue'

    id = db.Column(db.Integer, primary_key=True)
    queue_number = db.Column(db.String(20), unique=True, nullable=False)
    customer_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=True)
    party_size = db.Column(db.Integer, nullable=False, default=2)
    arrival_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    status = db.Column(db.String(30), nullable=False, default='Waiting')  # Waiting, Notified, Seated, Cancelled
    estimated_wait_minutes = db.Column(db.Integer, default=15)
    assigned_table_id = db.Column(db.Integer, db.ForeignKey('restaurant_table.id'), nullable=True)
    notified_at = db.Column(db.DateTime, nullable=True)
    seated_at = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.String(255), nullable=True)

    assigned_table = db.relationship('Table', lazy=True)

    def to_dict(self):
        now = datetime.utcnow()
        elapsed_wait_min = int((now - self.arrival_time).total_seconds() / 60)
        return {
            'id': self.id,
            'queue_number': self.queue_number,
            'customer_name': self.customer_name,
            'phone': self.phone or 'Not Provided',
            'party_size': self.party_size,
            'arrival_time': self.arrival_time.strftime('%H:%M'),
            'status': self.status,
            'estimated_wait_minutes': self.estimated_wait_minutes,
            'elapsed_wait_min': elapsed_wait_min,
            'assigned_table': self.assigned_table.table_number if self.assigned_table else None,
            'notified_at': self.notified_at.strftime('%H:%M') if self.notified_at else None,
            'notes': self.notes
        }


class PricingSuggestion(db.Model):
    """Smart menu pricing suggestion requiring manager approval."""
    __tablename__ = 'pricing_suggestion'

    id = db.Column(db.Integer, primary_key=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_item.id'), nullable=False)
    current_price = db.Column(db.Float, nullable=False)
    suggested_price = db.Column(db.Float, nullable=False)
    price_change = db.Column(db.Float, nullable=False)
    change_pct = db.Column(db.Float, nullable=False)
    suggestion_type = db.Column(db.String(60), nullable=False)  # High Demand Adjustment, Promotional Incentive, Pairing Combo, Cost Margin Alignment
    reason = db.Column(db.Text, nullable=False)
    demand_trend = db.Column(db.String(50), nullable=True, default='Steady')  # High Surge, Steady, Low Demand
    status = db.Column(db.String(30), nullable=False, default='Pending')  # Pending, Approved, Rejected
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    decided_at = db.Column(db.DateTime, nullable=True)
    manager_notes = db.Column(db.String(255), nullable=True)

    menu_item = db.relationship('MenuItem', backref=db.backref('pricing_suggestions', lazy=True, cascade='all, delete-orphan'))

    def to_dict(self):
        return {
            'id': self.id,
            'item_id': self.menu_item_id,
            'item_name': self.menu_item.name if self.menu_item else 'Item',
            'category': self.menu_item.category.name if (self.menu_item and self.menu_item.category) else 'General',
            'current_price': self.current_price,
            'suggested_price': self.suggested_price,
            'price_change': self.price_change,
            'change_pct': self.change_pct,
            'suggestion_type': self.suggestion_type,
            'reason': self.reason,
            'demand_trend': self.demand_trend,
            'status': self.status,
            'cost_price': self.menu_item.cost_price if self.menu_item else None,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M'),
            'decided_at': self.decided_at.strftime('%Y-%m-%d %H:%M') if self.decided_at else None
        }


class RecommendationLog(db.Model):
    """Audit log of AI food recommendations."""
    __tablename__ = 'recommendation_log'

    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100), nullable=True)
    preference_tag = db.Column(db.String(50), nullable=True)
    recommended_item_id = db.Column(db.Integer, db.ForeignKey('menu_item.id'), nullable=False)
    recommendation_type = db.Column(db.String(50), nullable=False)  # Popularity, Frequent Pairing, Category Recommendation, Dietary Preference
    score = db.Column(db.Float, default=1.0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    menu_item = db.relationship('MenuItem', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'customer_name': self.customer_name or 'Walk-in Guest',
            'preference_tag': self.preference_tag or 'General',
            'item_name': self.menu_item.name if self.menu_item else 'Item',
            'recommendation_type': self.recommendation_type,
            'score': self.score,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M')
        }



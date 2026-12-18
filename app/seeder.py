from datetime import datetime, timedelta
from app.models import (
    db, Table, Category, MenuItem, Order, OrderItem,
    Reservation, StaffMember, StaffActivity, QueueEntry,
    PricingSuggestion, RecommendationLog
)

MENU_ITEM_ATTRIBUTES = {
    'Truffle Burrata Bruschetta': {'cost': 6.50, 'diet': 'Vegetarian'},
    'Crispy Calamari Fritti': {'cost': 5.20, 'diet': 'Seafood'},
    'Wagyu Beef Carpaccio': {'cost': 9.00, 'diet': 'Chef Special'},
    'Prime Dry-Aged Ribeye (350g)': {'cost': 22.00, 'diet': 'Prime Cut'},
    'Wild Morel & Black Truffle Tagliatelle': {'cost': 8.50, 'diet': 'Vegetarian'},
    'Pan-Seared Chilean Sea Bass': {'cost': 16.00, 'diet': 'Seafood'},
    'Sous-Vide Duck Breast': {'cost': None, 'diet': 'Chef Special'},  # Intentionally None: "Cost data not configured"
    'Tartufo & Prosciutto Di Parma': {'cost': 8.00, 'diet': 'Chef Special'},
    'Classic Margherita D.O.P.': {'cost': 4.50, 'diet': 'Vegetarian'},
    'Dark Chocolate Sphere': {'cost': 4.00, 'diet': 'Dessert'},
    'Classic Madagascar Vanilla Tiramisu': {'cost': 3.50, 'diet': 'Dessert'},
    'Smoked Amber Old Fashioned (Mocktail)': {'cost': 2.20, 'diet': 'Beverage'},
    'Sparkling Yuzu Blossom': {'cost': 1.80, 'diet': 'Beverage'},
    'Single-Origin Ethiopian Espresso': {'cost': 0.90, 'diet': 'Beverage'},
}

def seed_pricing_and_recommendations():
    """Populate initial pricing suggestions and recommendation logs."""
    # 1. Ensure Menu Items have initial cost_price and dietary_type when uninitialized
    items = MenuItem.query.all()
    for item in items:
        if item.name in MENU_ITEM_ATTRIBUTES and (not item.dietary_type or item.dietary_type == 'Standard'):
            attrs = MENU_ITEM_ATTRIBUTES[item.name]
            item.dietary_type = attrs['diet']
            if item.cost_price is None:
                item.cost_price = attrs['cost']
    db.session.commit()

    # 2. Ensure Pricing Suggestions exist
    if not PricingSuggestion.query.first():
        ribeye = MenuItem.query.filter_by(name='Prime Dry-Aged Ribeye (350g)').first()
        duck = MenuItem.query.filter_by(name='Sous-Vide Duck Breast').first()
        tiramisu = MenuItem.query.filter_by(name='Classic Madagascar Vanilla Tiramisu').first()
        calamari = MenuItem.query.filter_by(name='Crispy Calamari Fritti').first()

        sugs = []
        if ribeye:
            sugs.append(PricingSuggestion(
                menu_item=ribeye,
                current_price=ribeye.price,
                suggested_price=round(ribeye.price * 1.075 * 2) / 2,
                price_change=round((round(ribeye.price * 1.075 * 2) / 2) - ribeye.price, 2),
                change_pct=7.5,
                suggestion_type='High Demand Adjustment',
                demand_trend='Surge Demand',
                reason='High guest demand volume (Top tier of sales velocity). A modest price review of +7.5% aligns with peak demand while preserving guest satisfaction. Note: Price adjustments should be reviewed alongside guest feedback.',
                status='Pending',
                created_at=datetime.utcnow() - timedelta(hours=6)
            ))
        if duck:
            sugs.append(PricingSuggestion(
                menu_item=duck,
                current_price=duck.price,
                suggested_price=max(2.50, round(duck.price * 0.92 * 2) / 2),
                price_change=round((max(2.50, round(duck.price * 0.92 * 2) / 2)) - duck.price, 2),
                change_pct=-8.0,
                suggestion_type='Promotional Incentive',
                demand_trend='Low Velocity',
                reason='Low order volume in recent service cycles. A promotional incentive of -8.0% or pairing bundle can stimulate guest discovery and menu circulation. (Note: Ingredient cost data not configured for this item; profit-margin pricing calculation omitted).',
                status='Pending',
                created_at=datetime.utcnow() - timedelta(hours=4)
            ))
        if tiramisu:
            sugs.append(PricingSuggestion(
                menu_item=tiramisu,
                current_price=11.00,
                suggested_price=12.00,
                price_change=1.00,
                change_pct=9.1,
                suggestion_type='High Demand Adjustment',
                demand_trend='Surge Demand',
                reason='Top dessert seller across dinner shifts. +$1.00 adjustment approved by manager for weekend service.',
                status='Approved',
                created_at=datetime.utcnow() - timedelta(days=2),
                decided_at=datetime.utcnow() - timedelta(days=1),
                manager_notes='Approved for weekend dinner service.'
            ))
        if calamari:
            sugs.append(PricingSuggestion(
                menu_item=calamari,
                current_price=14.00,
                suggested_price=15.50,
                price_change=1.50,
                change_pct=10.7,
                suggestion_type='High Demand Adjustment',
                demand_trend='Moderate',
                reason='Proposed +$1.50 price review during summer patio season.',
                status='Rejected',
                created_at=datetime.utcnow() - timedelta(days=3),
                decided_at=datetime.utcnow() - timedelta(days=2),
                manager_notes='Rejected: Price sensitivity observed on starter course.'
            ))

        db.session.add_all(sugs)
        db.session.commit()

    # 3. Ensure Recommendation Logs exist
    if not RecommendationLog.query.first():
        burrata = MenuItem.query.filter_by(name='Truffle Burrata Bruschetta').first()
        old_fashioned = MenuItem.query.filter_by(name='Smoked Amber Old Fashioned (Mocktail)').first()

        logs = []
        if burrata:
            logs.append(RecommendationLog(
                customer_name='Marcus Vance',
                preference_tag='Vegetarian',
                recommended_item_id=burrata.id,
                recommendation_type='Dietary Preference',
                score=0.95,
                created_at=datetime.utcnow() - timedelta(hours=5)
            ))
        if old_fashioned:
            logs.append(RecommendationLog(
                customer_name='Table T-01 Host',
                preference_tag='Pairing Combo',
                recommended_item_id=old_fashioned.id,
                recommendation_type='Frequent Pairing',
                score=0.92,
                created_at=datetime.utcnow() - timedelta(hours=3)
            ))
        db.session.add_all(logs)
        db.session.commit()


def seed_database():
    """Populate database with initial restaurant data if empty."""
    # Ensure Staff exists
    if not StaffMember.query.first():
        staff_data = [
            ('Alex Rivera', 'Lead Server', True),
            ('Sophia Lin', 'Floor Captain', True),
            ('Marco Rossi', 'Busser & Sanitation', True),
            ('Elena Rostova', 'Host & Reservationist', False)
        ]
        staff_objs = []
        for name, role, checked_in in staff_data:
            s = StaffMember(
                name=name,
                role=role,
                is_checked_in=checked_in,
                last_check_in=datetime.utcnow() - timedelta(hours=3) if checked_in else None
            )
            db.session.add(s)
            staff_objs.append(s)
        db.session.commit()

        # Seed sample activity log
        if staff_objs:
            act1 = StaffActivity(staff=staff_objs[0], action_type='Check-In', details='Shift started at Floor Console', timestamp=datetime.utcnow() - timedelta(hours=3))
            act2 = StaffActivity(staff=staff_objs[1], action_type='Check-In', details='Shift started at Executive Lounge', timestamp=datetime.utcnow() - timedelta(hours=3))
            db.session.add_all([act1, act2])
            db.session.commit()

    # Ensure Queue entries exist
    if not QueueEntry.query.first():
        q1 = QueueEntry(
            queue_number='Q-101',
            customer_name='Arthur Pendelton',
            phone='+1 555-0311',
            party_size=2,
            arrival_time=datetime.utcnow() - timedelta(minutes=14),
            status='Waiting',
            estimated_wait_minutes=10,
            notes='Window seat preferred'
        )
        q2 = QueueEntry(
            queue_number='Q-102',
            customer_name='Dr. Evelyn Reed',
            phone='+1 555-0422',
            party_size=4,
            arrival_time=datetime.utcnow() - timedelta(minutes=18),
            status='Notified',
            notified_at=datetime.utcnow() - timedelta(minutes=2),
            estimated_wait_minutes=5,
            notes='Anniversary celebration'
        )
        q3 = QueueEntry(
            queue_number='Q-103',
            customer_name='Sterling Family',
            phone='+1 555-0533',
            party_size=6,
            arrival_time=datetime.utcnow() - timedelta(minutes=8),
            status='Waiting',
            estimated_wait_minutes=25,
            notes='High chair requested'
        )
        db.session.add_all([q1, q2, q3])
        db.session.commit()

    # Check if tables already exist
    if Table.query.first():
        tables = Table.query.all()
        roi_presets = [
            (0.08, 0.12, 0.38, 0.35),
            (0.54, 0.12, 0.38, 0.35),
            (0.08, 0.54, 0.38, 0.35),
            (0.54, 0.54, 0.38, 0.35),
        ]
        for idx, t in enumerate(tables):
            if not t.roi_w or t.roi_w == 0.0:
                preset = roi_presets[idx % len(roi_presets)]
                t.roi_x, t.roi_y, t.roi_w, t.roi_h = preset
            if t.status == 'Occupied' and not t.seated_at:
                t.seated_at = datetime.utcnow() - timedelta(minutes=18)
        db.session.commit()

        # Seed Phase 6 pricing & recommendations even if tables exist
        seed_pricing_and_recommendations()
        return

    # 1. Create Dining Tables across different restaurant zones with ROI regions
    now = datetime.utcnow()
    tables_data = [
        ('T-01', 2, 'Main Dining', 'Occupied', now - timedelta(minutes=24), None, 'None', 0.08, 0.12, 0.38, 0.35),
        ('T-02', 4, 'Main Dining', 'Available', None, None, 'None', 0.54, 0.12, 0.38, 0.35),
        ('T-03', 4, 'Main Dining', 'Occupied', now - timedelta(minutes=42), None, 'Requested', 0.08, 0.54, 0.38, 0.35),
        ('T-04', 6, 'Main Dining', 'Reserved', None, None, 'None', 0.54, 0.54, 0.38, 0.35),
        ('T-05', 2, 'Main Dining', 'Needs Cleaning', None, now - timedelta(minutes=4), 'None', 0.08, 0.12, 0.38, 0.35),
        ('P-01', 2, 'Patio Terrace', 'Occupied', now - timedelta(minutes=15), None, 'None', 0.08, 0.12, 0.38, 0.35),
        ('P-02', 4, 'Patio Terrace', 'Available', None, None, 'None', 0.54, 0.12, 0.38, 0.35),
        ('P-03', 4, 'Patio Terrace', 'Reserved', None, None, 'None', 0.08, 0.54, 0.38, 0.35),
        ('VIP-01', 8, 'VIP Lounge', 'Occupied', now - timedelta(minutes=35), None, 'None', 0.08, 0.12, 0.38, 0.35),
        ('VIP-02', 10, 'VIP Lounge', 'Available', None, None, 'None', 0.54, 0.12, 0.38, 0.35),
        ('BAR-01', 2, 'Rooftop Bar', 'Available', None, None, 'None', 0.08, 0.12, 0.38, 0.35),
        ('BAR-02', 2, 'Rooftop Bar', 'Occupied', now - timedelta(minutes=10), None, 'None', 0.54, 0.12, 0.38, 0.35),
    ]

    table_objs = {}
    for num, cap, zone, status, seated, vacated, s_status, rx, ry, rw, rh in tables_data:
        t = Table(
            table_number=num,
            capacity=cap,
            zone=zone,
            status=status,
            seated_at=seated,
            vacated_at=vacated,
            service_status=s_status,
            service_requested_at=(now - timedelta(minutes=6)) if s_status == 'Requested' else None,
            roi_x=rx,
            roi_y=ry,
            roi_w=rw,
            roi_h=rh
        )
        db.session.add(t)
        table_objs[num] = t

    db.session.flush()

    # 2. Create Menu Categories
    categories_data = [
        ('Starters & Tapas', 'Handcrafted artisanal appetizers', 'bi-egg-fried'),
        ('Signature Mains', 'Prime meats, seafood & signature pasta', 'bi-fire'),
        ('Woodfired Pizzas', 'Hand-stretched dough with premium mozzarella', 'bi-pie-chart'),
        ('Artisan Desserts', 'House-made confections and pastries', 'bi-cake2'),
        ('Craft Beverages', 'Handcrafted mocktails, wines & espresso', 'bi-cup-straw'),
    ]

    cat_objs = {}
    for name, desc, icon in categories_data:
        c = Category(name=name, description=desc, icon=icon)
        db.session.add(c)
        cat_objs[name] = c

    db.session.flush()

    # 3. Create Menu Items
    menu_items = [
        (cat_objs['Starters & Tapas'], 'Truffle Burrata Bruschetta', 'Fresh burrata, heirloom tomatoes, basil, white truffle drizzle', 16.50, 10, True, True, 420),
        (cat_objs['Starters & Tapas'], 'Crispy Calamari Fritti', 'Flash-fried squid with smoked chili aioli and charred lemon', 14.00, 12, True, False, 380),
        (cat_objs['Starters & Tapas'], 'Wagyu Beef Carpaccio', 'Thinly shaved wagyu, fried capers, parmesan crisp, mustard oil', 19.50, 8, True, True, 340),
        (cat_objs['Signature Mains'], 'Prime Dry-Aged Ribeye (350g)', '28-day aged USDA prime beef with garlic herb butter and rosemary jus', 46.00, 25, True, True, 850),
        (cat_objs['Signature Mains'], 'Wild Morel & Black Truffle Tagliatelle', 'Fresh hand-cut egg pasta with seasonal morels and parmigiano reggiano', 28.50, 18, True, True, 610),
        (cat_objs['Signature Mains'], 'Pan-Seared Chilean Sea Bass', 'Served over saffron risotto, asparagus tips and citrus beurre blanc', 39.00, 22, True, False, 520),
        (cat_objs['Signature Mains'], 'Sous-Vide Duck Breast', 'Spiced honey glaze, parsnip puree and blackberry reduction', 32.00, 20, True, False, 670),
        (cat_objs['Woodfired Pizzas'], 'Tartufo & Prosciutto Di Parma', 'Fior di latte, aged prosciutto, wild mushrooms, black truffle oil', 23.50, 15, True, True, 780),
        (cat_objs['Woodfired Pizzas'], 'Classic Margherita D.O.P.', 'San Marzano tomatoes, buffalo mozzarella, fresh basil, EVOO', 18.00, 12, True, False, 650),
        (cat_objs['Artisan Desserts'], 'Dark Chocolate Sphere', 'Valrhona 72% ganache, warm salted caramel pour, gold leaf', 14.50, 10, True, True, 490),
        (cat_objs['Artisan Desserts'], 'Classic Madagascar Vanilla Tiramisu', 'Savoiardi soaked in espresso & amaretto with mascarpone whip', 12.00, 5, True, False, 430),
        (cat_objs['Craft Beverages'], 'Smoked Amber Old Fashioned (Mocktail)', 'Smoked oak, demerara reduction, blood orange and aromatic bitters', 9.50, 5, True, True, 120),
        (cat_objs['Craft Beverages'], 'Sparkling Yuzu Blossom', 'Japanese yuzu, sparkling mineral water, elderflower, fresh mint', 8.50, 4, True, False, 95),
        (cat_objs['Craft Beverages'], 'Single-Origin Ethiopian Espresso', 'Bright berry notes, velvet crema, served with sparkling water palate cleanser', 5.00, 3, True, False, 5),
    ]

    item_objs = []
    for cat, name, desc, price, prep, avail, special, cals in menu_items:
        attrs = MENU_ITEM_ATTRIBUTES.get(name, {'cost': None, 'diet': 'Standard'})
        item = MenuItem(
            category=cat,
            name=name,
            description=desc,
            price=price,
            preparation_time=prep,
            is_available=avail,
            is_chef_special=special,
            calories=cals,
            cost_price=attrs['cost'],
            dietary_type=attrs['diet']
        )
        db.session.add(item)
        item_objs.append(item)

    db.session.flush()

    # 4. Create Initial Sample Orders
    orders_data = [
        ('ORD-101', table_objs['T-01'], 'Dine-In', 'Preparing', 'Marcus Vance', [item_objs[0], item_objs[3], item_objs[11]], 'Medium-rare on the ribeye please'),
        ('ORD-102', table_objs['T-03'], 'Dine-In', 'Preparing', 'Elena Rostova', [item_objs[4], item_objs[8], item_objs[12]], 'Extra parmesan on tagliatelle'),
        ('ORD-103', table_objs['P-01'], 'Dine-In', 'Ready', 'David Sterling', [item_objs[1], item_objs[7], item_objs[11]], 'Outdoor patio table'),
        ('ORD-104', table_objs['VIP-01'], 'VIP Lounge', 'Completed', 'Amara Patel', [item_objs[2], item_objs[3], item_objs[5], item_objs[9]], 'VIP anniversary celebration'),
        ('ORD-105', table_objs['BAR-02'], 'Dine-In', 'Pending', 'Lucas Thorne', [item_objs[0], item_objs[11], item_objs[12]], 'Quick seating before dinner'),
    ]

    for code, tbl, otype, status, cname, items, note in orders_data:
        total = sum(i.price for i in items)
        order = Order(
            order_code=code,
            table=tbl,
            order_type=otype,
            status=status,
            customer_name=cname,
            total_amount=total,
            notes=note,
            created_at=datetime.utcnow() - timedelta(minutes=15)
        )
        db.session.add(order)
        db.session.flush()

        for item in items:
            oi = OrderItem(order_id=order.id, menu_item_id=item.id, quantity=1, unit_price=item.price)
            db.session.add(oi)

    # 5. Create Sample Reservations
    today_str = datetime.utcnow().strftime('%Y-%m-%d')
    tomorrow_str = (datetime.utcnow() + timedelta(days=1)).strftime('%Y-%m-%d')

    reservations_data = [
        ('Julian & Claire Rossi', '+1 555-0142', 4, today_str, '19:30', table_objs['T-04'], 'Confirmed', 'Window seating requested'),
        ('Dr. Robert Sterling', '+1 555-0189', 2, today_str, '20:00', table_objs['P-03'], 'Confirmed', 'Quiet terrace corner table'),
        ('TechCorp VIP Dinner', '+1 555-0294', 10, tomorrow_str, '19:00', table_objs['VIP-02'], 'Confirmed', 'Chef tasting menu arranged'),
        ('Sophia Montgomery', '+1 555-0371', 2, tomorrow_str, '20:30', table_objs['T-02'], 'Confirmed', 'Birthday champagne greeting'),
    ]

    for name, ph, size, rdate, rtime, tbl, status, req in reservations_data:
        res = Reservation(
            guest_name=name,
            phone=ph,
            party_size=size,
            reservation_date=rdate,
            reservation_time=rtime,
            table=tbl,
            status=status,
            special_requests=req
        )
        db.session.add(res)

    db.session.commit()

    # Seed initial pricing suggestions and recommendation logs
    seed_pricing_and_recommendations()

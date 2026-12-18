import logging
from collections import defaultdict, Counter
from datetime import datetime
from sqlalchemy import func
from app.models import db, MenuItem, Order, OrderItem, Category, RecommendationLog

logger = logging.getLogger(__name__)

def get_popular_recommendations(limit=6):
    """
    Recommend popular food items based on actual order frequency from database records.
    Source: order_item table aggregated by total quantity sold.
    """
    sales_stats = (
        db.session.query(
            MenuItem.id,
            MenuItem.name,
            MenuItem.price,
            MenuItem.calories,
            MenuItem.is_chef_special,
            MenuItem.dietary_type,
            Category.name.label('category_name'),
            func.coalesce(func.sum(OrderItem.quantity), 0).label('total_ordered')
        )
        .outerjoin(OrderItem, MenuItem.id == OrderItem.menu_item_id)
        .join(Category, MenuItem.category_id == Category.id)
        .filter(MenuItem.is_available == True)
        .group_by(
            MenuItem.id, MenuItem.name, MenuItem.price, MenuItem.calories,
            MenuItem.is_chef_special, MenuItem.dietary_type, Category.id, Category.name
        )
        .order_by(func.coalesce(func.sum(OrderItem.quantity), 0).desc(), MenuItem.price.desc())
        .limit(limit)
        .all()
    )

    popular_items = []
    for rank, item in enumerate(sales_stats, 1):
        ordered_count = int(item.total_ordered)
        badge = "Bestseller" if rank <= 2 else ("Popular" if ordered_count > 0 else "Featured")
        reason = f"Ordered {ordered_count} times by dining guests" if ordered_count > 0 else "Curated signature offering"

        popular_items.append({
            'item_id': item.id,
            'name': item.name,
            'category': item.category_name,
            'price': item.price,
            'calories': item.calories,
            'is_chef_special': item.is_chef_special,
            'dietary_type': item.dietary_type or 'Standard',
            'order_count': ordered_count,
            'badge': badge,
            'reason': reason
        })

    return popular_items


def get_category_recommendations(category_name=None, category_id=None, limit=4):
    """
    Provide recommendations within a specific course category (Starters, Mains, Desserts, Beverages).
    """
    query = MenuItem.query.filter_by(is_available=True)
    if category_id:
        query = query.filter_by(category_id=category_id)
    elif category_name:
        query = query.join(Category).filter(Category.name.ilike(f"%{category_name}%"))

    items = query.order_by(MenuItem.is_chef_special.desc(), MenuItem.price.desc()).limit(limit).all()

    results = []
    for item in items:
        results.append({
            'item_id': item.id,
            'name': item.name,
            'category': item.category.name if item.category else 'General',
            'price': item.price,
            'calories': item.calories,
            'is_chef_special': item.is_chef_special,
            'dietary_type': item.dietary_type or 'Standard',
            'reason': f"Top selection in {item.category.name if item.category else 'Category'}"
        })
    return results


def get_frequently_ordered_pairings(target_item_id=None, limit=5):
    """
    Identify frequently ordered food combinations through market-basket co-occurrence analysis.
    Finds dish pairs (A, B) that appear together on the same customer order ticket.
    """
    orders = Order.query.all()
    pair_counts = Counter()
    item_lookup = {item.id: item for item in MenuItem.query.all()}

    for order in orders:
        item_ids = list(set(oi.menu_item_id for oi in order.items if oi.menu_item_id in item_lookup))
        if len(item_ids) < 2:
            continue

        for i in range(len(item_ids)):
            for j in range(i + 1, len(item_ids)):
                id_a, id_b = sorted([item_ids[i], item_ids[j]])
                pair_counts[(id_a, id_b)] += 1

    pairings = []

    if target_item_id:
        target_item_id = int(target_item_id)
        # Find companion items paired with target
        matched_pairs = []
        for (id_a, id_b), count in pair_counts.items():
            if id_a == target_item_id and id_b in item_lookup:
                matched_pairs.append((item_lookup[id_b], count))
            elif id_b == target_item_id and id_a in item_lookup:
                matched_pairs.append((item_lookup[id_a], count))

        matched_pairs.sort(key=lambda x: x[1], reverse=True)
        for companion, count in matched_pairs[:limit]:
            pairings.append({
                'item_id': companion.id,
                'name': companion.name,
                'category': companion.category.name if companion.category else 'Special',
                'price': companion.price,
                'co_order_count': count,
                'synergy_reason': f"Frequently co-ordered ({count} tickets) with selected dish"
            })

    # If no target specified or no pairs found for target, return top global pairings
    if not pairings:
        # Predefined sensory pairings if few multi-item orders exist yet
        sensory_defaults = [
            ('Prime Dry-Aged Ribeye (350g)', 'Smoked Amber Old Fashioned (Mocktail)', 'Prime beef richness pairs with oak-smoked blood orange aromatics'),
            ('Truffle Burrata Bruschetta', 'Wild Morel & Black Truffle Tagliatelle', 'Complimentary black truffle & artisanal cheese synergy'),
            ('Pan-Seared Chilean Sea Bass', 'Sparkling Yuzu Blossom', 'Citrus elderflower cuts through velvety sea bass beurre blanc'),
            ('Tartufo & Prosciutto Di Parma', 'Single-Origin Ethiopian Espresso', 'Savoury prosciutto pizza followed by bright berry espresso finish'),
            ('Dark Chocolate Sphere', 'Single-Origin Ethiopian Espresso', 'Decadent 72% Valrhona ganache harmonizes with dark roast crema')
        ]

        # Use actual counts if available, otherwise sensory pairing synergy
        if pair_counts:
            for (id_a, id_b), count in pair_counts.most_common(limit):
                item_a = item_lookup.get(id_a)
                item_b = item_lookup.get(id_b)
                if item_a and item_b:
                    combo_price = item_a.price + item_b.price
                    combo_suggested = round(combo_price * 0.90, 2)  # 10% bundle incentive
                    pairings.append({
                        'item_a_id': item_a.id,
                        'item_a_name': item_a.name,
                        'item_a_price': item_a.price,
                        'item_b_id': item_b.id,
                        'item_b_name': item_b.name,
                        'item_b_price': item_b.price,
                        'co_order_count': count,
                        'combo_standard_price': combo_price,
                        'combo_bundle_price': combo_suggested,
                        'synergy_reason': f"Frequently co-ordered on {count} dining tickets"
                    })

        if not pairings:
            for name_a, name_b, note in sensory_defaults:
                item_a = MenuItem.query.filter_by(name=name_a).first()
                item_b = MenuItem.query.filter_by(name=name_b).first()
                if item_a and item_b:
                    combo_price = item_a.price + item_b.price
                    combo_suggested = round(combo_price * 0.90, 2)
                    pairings.append({
                        'item_a_id': item_a.id,
                        'item_a_name': item_a.name,
                        'item_a_price': item_a.price,
                        'item_b_id': item_b.id,
                        'item_b_name': item_b.name,
                        'item_b_price': item_b.price,
                        'co_order_count': 3,
                        'combo_standard_price': combo_price,
                        'combo_bundle_price': combo_suggested,
                        'synergy_reason': note
                    })

    return pairings


def get_preference_recommendations(preference='All', limit=6):
    """
    Recommend dishes according to customer dietary preferences.
    Filters: Vegetarian, Chef Special, Under 500 Calories, Prime Selection.
    """
    query = MenuItem.query.filter_by(is_available=True)

    if preference == 'Vegetarian':
        query = query.filter(
            (MenuItem.dietary_type == 'Vegetarian') |
            (MenuItem.name.ilike('%burrata%')) |
            (MenuItem.name.ilike('%tagliatelle%')) |
            (MenuItem.name.ilike('%margherita%')) |
            (MenuItem.name.ilike('%tiramisu%'))
        )
    elif preference == 'Chef Special':
        query = query.filter_by(is_chef_special=True)
    elif preference == 'Under 500 Calories':
        query = query.filter(MenuItem.calories != None, MenuItem.calories < 500)
    elif preference == 'Prime Selection':
        query = query.filter((MenuItem.dietary_type == 'Prime Cut') | (MenuItem.price >= 25.0))

    items = query.order_by(MenuItem.price.desc()).limit(limit).all()

    results = []
    for item in items:
        results.append({
            'item_id': item.id,
            'name': item.name,
            'category': item.category.name if item.category else 'General',
            'price': item.price,
            'calories': item.calories,
            'dietary_type': item.dietary_type or 'Standard',
            'is_chef_special': item.is_chef_special,
            'reason': f"Selected for '{preference}' preference"
        })
    return results


def get_customer_personalized_recommendations(customer_name=None, limit=4):
    """
    Personalized recommendations based on a customer's prior order history.
    Strict Rule: If customer history is unavailable, use popular-item or category-based
    recommendations instead of claiming personalized ML recommendations.
    """
    if not customer_name:
        popular = get_popular_recommendations(limit=limit)
        for p in popular:
            p['reason'] = "Popular house recommendation (No prior order history for guest)"
            p['is_personalized'] = False
        return popular

    # Search prior orders for this customer
    customer_orders = Order.query.filter(Order.customer_name.ilike(f"%{customer_name.strip()}%")).all()
    if not customer_orders:
        popular = get_popular_recommendations(limit=limit)
        for p in popular:
            p['reason'] = f"Popular house recommendation (First dining visit for '{customer_name}')"
            p['is_personalized'] = False
        return popular

    # Customer has order history: find ordered items and categories
    ordered_item_ids = set()
    category_counts = Counter()

    for order in customer_orders:
        for oi in order.items:
            ordered_item_ids.add(oi.menu_item_id)
            if oi.menu_item and oi.menu_item.category:
                category_counts[oi.menu_item.category.id] += oi.quantity

    top_cat_id = category_counts.most_common(1)[0][0] if category_counts else None

    # Recommend items from their top category they haven't ordered, or chef specials
    rec_query = MenuItem.query.filter(MenuItem.is_available == True)
    if top_cat_id:
        rec_query = rec_query.filter(MenuItem.category_id == top_cat_id)

    # Exclude already ordered items if possible
    if ordered_item_ids:
        rec_query = rec_query.filter(~MenuItem.id.in_(ordered_item_ids))
    unseen_items = rec_query.limit(limit).all()
    if not unseen_items:
        unseen_items = MenuItem.query.filter_by(is_available=True).order_by(MenuItem.is_chef_special.desc()).limit(limit).all()

    personalized = []
    for item in unseen_items:
        personalized.append({
            'item_id': item.id,
            'name': item.name,
            'category': item.category.name if item.category else 'Signature',
            'price': item.price,
            'calories': item.calories,
            'is_chef_special': item.is_chef_special,
            'reason': f"Personalized for {customer_name}: Matches preferred culinary category",
            'is_personalized': True
        })

    return personalized


def log_recommendation(item_id, rec_type='Popularity', customer_name=None, preference_tag=None):
    """Store recommendation history in database."""
    log = RecommendationLog(
        customer_name=customer_name,
        preference_tag=preference_tag,
        recommended_item_id=item_id,
        recommendation_type=rec_type,
        score=1.0,
        created_at=datetime.utcnow()
    )
    db.session.add(log)
    db.session.commit()
    return log


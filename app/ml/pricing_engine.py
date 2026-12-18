import logging
from datetime import datetime
from sqlalchemy import func
from app.models import db, MenuItem, Order, OrderItem, Category, PricingSuggestion, StaffActivity
from app.ml.forecaster import get_day_forecast, get_menu_demand_forecast

logger = logging.getLogger(__name__)

def analyze_item_demand(item_id):
    """
    Analyze order frequency and sales volume for a specific food item.
    """
    total_qty = db.session.query(func.coalesce(func.sum(OrderItem.quantity), 0)).filter(OrderItem.menu_item_id == item_id).scalar() or 0
    orders_count = db.session.query(func.count(OrderItem.id)).filter(OrderItem.menu_item_id == item_id).scalar() or 0
    revenue = db.session.query(func.coalesce(func.sum(OrderItem.quantity * OrderItem.unit_price), 0.0)).filter(OrderItem.menu_item_id == item_id).scalar() or 0.0

    total_menu_orders = db.session.query(func.count(OrderItem.id)).scalar() or 1
    share_pct = round((orders_count / max(total_menu_orders, 1)) * 100, 1)

    if orders_count >= 2:
        tier = 'High Demand'
    elif orders_count == 1:
        tier = 'Steady Demand'
    else:
        tier = 'Low Demand'

    return {
        'total_qty': int(total_qty),
        'orders_count': int(orders_count),
        'revenue': round(float(revenue), 2),
        'share_pct': share_pct,
        'demand_tier': tier
    }


def get_menu_demand_breakdown():
    """
    Segment all available menu items into High Demand, Steady Demand, and Low Demand tiers.
    Combines verified historical database orders with Phase 5 ML future demand projections.
    """
    items = MenuItem.query.filter_by(is_available=True).order_by(MenuItem.category_id, MenuItem.name).all()
    today_fc = get_day_forecast()
    ml_dish_forecast = {d['name']: d['forecasted_units'] for d in get_menu_demand_forecast(today_fc['total_orders'], items)}

    high_demand = []
    steady_demand = []
    low_demand = []
    all_demand_analysis = []

    for item in items:
        demand = analyze_item_demand(item.id)
        predicted_units = ml_dish_forecast.get(item.name, 4)

        # Margin calculation if cost_price is known
        if item.cost_price and item.cost_price > 0:
            margin_pct = round(((item.price - item.cost_price) / item.price) * 100, 1)
            margin_display = f"{margin_pct}% (${item.cost_price:.2f} cost)"
        else:
            margin_pct = None
            margin_display = "Cost data not configured"

        entry = {
            'item': item,
            'demand': demand,
            'margin_pct': margin_pct,
            'margin_display': margin_display,
            'predicted_units': predicted_units
        }
        all_demand_analysis.append(entry)

        if demand['demand_tier'] == 'High Demand':
            high_demand.append(entry)
        elif demand['demand_tier'] == 'Steady Demand':
            steady_demand.append(entry)
        else:
            low_demand.append(entry)

    return {
        'high_demand': high_demand,
        'steady_demand': steady_demand,
        'low_demand': low_demand,
        'all_items': all_demand_analysis
    }


def compute_smart_pricing_suggestion(item):
    """
    Calculate a smart pricing suggestion with transparent economic reasoning.
    Adheres strictly to rules:
    - Never changes price automatically (requires manager approval).
    - Never invents cost/margins: if cost_price is missing, clearly notes that profit-based pricing cannot be calculated.
    - Does not claim guaranteed revenue increases.
    """
    demand = analyze_item_demand(item.id)
    curr_price = float(item.price)

    # 1. High Demand Item: Moderate price review
    if demand['demand_tier'] == 'High Demand':
        pct = 7.5
        suggested = round(curr_price * 1.075 * 2) / 2  # Round to nearest $0.50
        diff = round(suggested - curr_price, 2)
        stype = 'High Demand Adjustment'
        reason = (
            f"High guest demand volume ({demand['orders_count']} orders, {demand['share_pct']}% of tickets). "
            f"A modest price review of +{pct:.1f}% aligns with peak demand while preserving guest satisfaction. "
            "Note: Price adjustments should be reviewed alongside guest feedback."
        )
        trend = 'Surge Demand'

    # 2. Low Demand Item: Promotional incentive
    elif demand['demand_tier'] == 'Low Demand':
        pct = -8.0
        suggested = max(2.50, round(curr_price * 0.92 * 2) / 2)
        diff = round(suggested - curr_price, 2)
        stype = 'Promotional Incentive'
        reason = (
            f"Low order volume in recent service cycles ({demand['orders_count']} orders). "
            f"A promotional incentive of {pct:.1f}% or lunch combo bundle can stimulate discovery and menu circulation. "
            "Note: Promotional pricing does not guarantee higher revenue."
        )
        trend = 'Low Velocity'

    # 3. Steady Demand Item with known cost price
    elif item.cost_price and item.cost_price > 0:
        current_margin = ((curr_price - item.cost_price) / curr_price) * 100
        if current_margin < 60.0:
            suggested = round((item.cost_price / (1.0 - 0.65)) * 2) / 2
            diff = round(suggested - curr_price, 2)
            pct = round((diff / curr_price) * 100, 1)
            stype = 'Cost Margin Alignment'
            reason = (
                f"Configured ingredient cost is ${item.cost_price:.2f} (Current gross margin: {current_margin:.1f}%). "
                f"Adjusting price to ${suggested:.2f} restores the target 65% culinary profit margin."
            )
            trend = 'Cost Realignment'
        else:
            return None
    else:
        # Steady demand without cost info: no pricing change recommended
        return None

    # Check cost note
    if not item.cost_price:
        cost_note = "Ingredient cost data not configured; profit-margin pricing calculation omitted."
    else:
        cost_note = f"Configured ingredient cost: ${item.cost_price:.2f}"

    return {
        'menu_item_id': item.id,
        'item_name': item.name,
        'current_price': curr_price,
        'suggested_price': suggested,
        'price_change': diff,
        'change_pct': round((diff / curr_price) * 100, 1),
        'suggestion_type': stype,
        'reason': reason,
        'demand_trend': trend,
        'cost_note': cost_note
    }


def generate_all_pricing_suggestions():
    """
    Generate or refresh pending pricing suggestions for all applicable menu items.
    Does NOT change menu prices; stores proposals for manager review.
    """
    items = MenuItem.query.filter_by(is_available=True).all()
    existing_pending = {
        ps.menu_item_id: ps
        for ps in PricingSuggestion.query.filter_by(status='Pending').all()
    }
    generated = []

    with db.session.no_autoflush:
        for item in items:
            if item.id in existing_pending:
                generated.append(existing_pending[item.id])
                continue

            sug = compute_smart_pricing_suggestion(item)
            if sug:
                ps = PricingSuggestion(
                    menu_item_id=item.id,
                    current_price=sug['current_price'],
                    suggested_price=sug['suggested_price'],
                    price_change=sug['price_change'],
                    change_pct=sug['change_pct'],
                    suggestion_type=sug['suggestion_type'],
                    reason=sug['reason'],
                    demand_trend=sug['demand_trend'],
                    status='Pending',
                    created_at=datetime.utcnow()
                )
                db.session.add(ps)
                generated.append(ps)

    db.session.commit()
    return generated


def approve_pricing_suggestion(suggestion_id, manager_notes=None):
    """
    Manager approves a pricing suggestion:
    - Updates MenuItem.price to suggested_price.
    - Sets PricingSuggestion.status to 'Approved' with timestamp.
    - Logs staff activity record.
    """
    suggestion = db.session.get(PricingSuggestion, suggestion_id)
    if not suggestion:
        return False, "Suggestion not found."

    if suggestion.status != 'Pending':
        return False, f"Suggestion is already {suggestion.status}."

    item = suggestion.menu_item
    old_price = item.price
    new_price = suggestion.suggested_price

    # Apply approved price update
    item.price = new_price
    suggestion.status = 'Approved'
    suggestion.decided_at = datetime.utcnow()
    suggestion.manager_notes = manager_notes

    act = StaffActivity(
        action_type='Menu Price Approved',
        details=f"Manager approved price change for '{item.name}': ${old_price:.2f} -> ${new_price:.2f} ({suggestion.suggestion_type})"
    )
    db.session.add(act)
    db.session.commit()

    return True, f"Price for '{item.name}' updated from ${old_price:.2f} to ${new_price:.2f}."


def reject_pricing_suggestion(suggestion_id, manager_notes=None):
    """
    Manager rejects a pricing suggestion:
    - Leaves MenuItem.price UNCHANGED.
    - Sets PricingSuggestion.status to 'Rejected' with timestamp.
    """
    suggestion = db.session.get(PricingSuggestion, suggestion_id)
    if not suggestion:
        return False, "Suggestion not found."

    if suggestion.status != 'Pending':
        return False, f"Suggestion is already {suggestion.status}."

    item = suggestion.menu_item
    suggestion.status = 'Rejected'
    suggestion.decided_at = datetime.utcnow()
    suggestion.manager_notes = manager_notes

    act = StaffActivity(
        action_type='Menu Price Rejected',
        details=f"Manager rejected price change for '{item.name}' (Proposed: ${suggestion.suggested_price:.2f}, Kept: ${item.price:.2f})"
    )
    db.session.add(act)
    db.session.commit()

    return True, f"Suggestion for '{item.name}' rejected. Current price ${item.price:.2f} preserved."


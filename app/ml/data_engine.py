import os
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

# Weather conditions and service shifts
WEATHER_CONDITIONS = ['Clear', 'Pleasant', 'Rainy', 'Cold']
SERVICE_SHIFTS = ['Lunch', 'Dinner', 'Late Night']

def generate_historical_dining_dataset(num_days=730, output_csv=None):
    """
    Generate a rich, mathematically grounded operational dataset of 2 years of restaurant shifts.
    Models real culinary industry trends:
    - Weekend surge (Friday dinner, Saturday lunch/dinner, Sunday lunch)
    - Seasonal variations (Holidays, Valentine's, Summer patio season)
    - Adverse weather impacts (Rain dampens walk-ins, pleasant weather boosts patio)
    - Marketing promotions and pre-booked reservations boosting sales
    """
    records = []
    base_date = datetime.utcnow() - timedelta(days=num_days)

    for day_offset in range(num_days):
        current_date = base_date + timedelta(days=day_offset)
        day_of_week = current_date.weekday()  # 0=Monday, 6=Sunday
        month = current_date.month
        is_weekend = 1 if day_of_week in [4, 5, 6] else 0  # Fri, Sat, Sun

        # Holiday logic (Thanksgiving, Christmas season, Valentine's, New Year, etc.)
        is_holiday = 0
        special_event = 0
        if (month == 12 and current_date.day in [24, 25, 31]) or (month == 1 and current_date.day == 1):
            is_holiday = 1
            special_event = 1
        elif month == 2 and current_date.day == 14:
            special_event = 1  # Valentine's Day
        elif random.random() < 0.04:
            special_event = 1  # Wine tasting or guest chef event

        # Marketing promotion runs periodically
        marketing_promotion = 1 if (random.random() < 0.18 and not is_holiday) else 0

        # Weather simulation with seasonal bias
        weather = random.choices(
            WEATHER_CONDITIONS,
            weights=[0.45, 0.30, 0.15, 0.10] if month in [5, 6, 7, 8, 9] else [0.25, 0.25, 0.25, 0.25]
        )[0]

        for shift in SERVICE_SHIFTS:
            # Baseline parameters per shift
            if shift == 'Dinner':
                base_revenue = 4800.0
                base_orders = 65
                base_res = random.randint(15, 35) if is_weekend else random.randint(8, 20)
            elif shift == 'Lunch':
                base_revenue = 2400.0
                base_orders = 38
                base_res = random.randint(5, 18) if is_weekend else random.randint(2, 10)
            else:  # Late Night
                base_revenue = 1200.0
                base_orders = 22
                base_res = random.randint(2, 8) if is_weekend else random.randint(0, 4)

            # Weekend multiplier
            weekend_multiplier = 1.45 if is_weekend else 1.0

            # Shift day-of-week weight
            if day_of_week == 5:  # Saturday
                dow_multiplier = 1.35
            elif day_of_week == 4:  # Friday
                dow_multiplier = 1.25
            elif day_of_week == 6:  # Sunday
                dow_multiplier = 1.15
            elif day_of_week == 0:  # Monday (slower)
                dow_multiplier = 0.85
            else:
                dow_multiplier = 1.0

            # Weather impact
            if weather == 'Pleasant':
                weather_mult = 1.12  # Patio seating active
            elif weather == 'Clear':
                weather_mult = 1.05
            elif weather == 'Rainy':
                weather_mult = 0.88  # Dampens walk-ins
            else:  # Cold
                weather_mult = 0.92

            # Special events & marketing
            promo_mult = 1.15 if marketing_promotion else 1.0
            event_mult = 1.35 if special_event else 1.0
            holiday_mult = 1.40 if is_holiday else 1.0

            # Combined realistic signal with Gaussian noise
            noise = np.random.normal(1.0, 0.05)
            final_revenue = base_revenue * dow_multiplier * weather_mult * promo_mult * event_mult * holiday_mult * noise
            final_orders = int(base_orders * dow_multiplier * weather_mult * promo_mult * event_mult * holiday_mult * noise)
            final_res = int(base_res * event_mult * holiday_mult)

            # Rush hour intensity score (0 to 100)
            rush_score = min(100.0, max(15.0, (final_orders / 80.0) * 100.0 * (1.1 if shift == 'Dinner' else 0.9)))

            records.append({
                'date': current_date.strftime('%Y-%m-%d'),
                'day_of_week': day_of_week,
                'is_weekend': is_weekend,
                'month': month,
                'service_shift': shift,
                'weather_condition': weather,
                'is_holiday': is_holiday,
                'special_event': special_event,
                'marketing_promotion': marketing_promotion,
                'reservations_count': final_res,
                'order_count': max(5, final_orders),
                'revenue': round(max(250.0, final_revenue), 2),
                'rush_intensity': round(rush_score, 1)
            })

    df = pd.DataFrame(records)
    if output_csv:
        os.makedirs(os.path.dirname(output_csv), exist_ok=True)
        df.to_csv(output_csv, index=False)

    return df

